import os

from google.genai import types

from config import client, MODEL
from tools.resume import Resume, extract_text, parse_resume
from tools.job import JobPost, load_job_text, parse_job
from tools.match import analyze_match, compute_score
from tools.tailor import generate_application, fact_check, code_checks, render_resume_md
from tools import tracker
import workspace

MAX_STEPS = 12

SYSTEM = """You are a job application assistant agent. You help the user evaluate and apply to jobs by using tools.

Rules:
- Always use the tools. Never guess scores, skills, or tracker contents yourself.
- A typical workflow is: load_resume, load_job, analyze_match, then (only if the user wants it) tailor_application, then save_to_tracker.
- Only call tailor_application if the user asked for a tailored resume, a cover letter, or to prepare or save an application.
- save_to_tracker and update_application_status ask the human for approval. If the user declines, accept it and do not retry.
- If a tool returns an error, explain it simply. Try a fix at most once.
- Never claim the candidate has skills that the analysis lists as missing.
- Keep the final answer short: score, key strengths, main gaps, and anything you saved.
"""

TOOL_DECLARATIONS = [
    {
        "name": "load_resume",
        "description": "Read and parse the user's resume PDF. Must be done before analyze_match.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the resume PDF. Default: data/resume.pdf"}
            },
        },
    },
    {
        "name": "load_job",
        "description": "Read and parse a job post from a text file. Must be done before analyze_match.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the job text file. Default: data/job.txt"}
            },
        },
    },
    {
        "name": "analyze_match",
        "description": "Compare the loaded resume with the loaded job. Returns a score out of 100, matched and missing skills, and strengths.",
    },
    {
        "name": "tailor_application",
        "description": "Create a tailored resume and cover letter for the loaded job and run safety checks against made-up claims. Requires analyze_match first.",
    },
    {
        "name": "save_to_tracker",
        "description": "Save the current job application to the tracker database. Asks the human for approval first. Requires tailor_application first.",
        "parameters": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "description": "One of: saved, applied, interview, offer, rejected, withdrawn. Default: saved"},
                "notes": {"type": "string", "description": "Optional notes"},
            },
        },
    },
    {
        "name": "list_applications",
        "description": "List applications already in the tracker, with a count per status.",
        "parameters": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "description": "Optional filter by status"}
            },
        },
    },
    {
        "name": "update_application_status",
        "description": "Change the status of a saved application. Asks the human for approval first.",
        "parameters": {
            "type": "object",
            "properties": {
                "app_id": {"type": "integer", "description": "The application id"},
                "status": {"type": "string", "description": "New status"},
                "notes": {"type": "string", "description": "Optional notes"},
            },
            "required": ["app_id", "status"],
        },
    },
]


def terminal_approve(message: str) -> bool:
    """Ask the human in the terminal. The UI will replace this later."""
    print("\n" + "=" * 60)
    print("APPROVAL NEEDED")
    print(message)
    return input("Approve? (y/n): ").strip().lower() == "y"


def _cache_is_fresh(cache_path: str, source_path: str) -> bool:
    return (
        os.path.exists(cache_path)
        and os.path.exists(source_path)
        and os.path.getmtime(cache_path) >= os.path.getmtime(source_path)
    )


class JobAgent:
    def __init__(self, approve=terminal_approve, log=print):
        self.approve = approve
        self.log = log
        self.history = []
        self.state = {
            "resume": None,
            "job": None,
            "analysis": None,
            "score": None,
            "application": None,
            "safety_ok": False,
            "safety_notes": [],
        }
        self.registry = {
            "load_resume": self.tool_load_resume,
            "load_job": self.tool_load_job,
            "analyze_match": self.tool_analyze_match,
            "tailor_application": self.tool_tailor_application,
            "save_to_tracker": self.tool_save_to_tracker,
            "list_applications": self.tool_list_applications,
            "update_application_status": self.tool_update_application_status,
        }

    # ---------- tools ----------

    def tool_load_resume(self, path: str = "") -> dict:
        # Ignore any path the model supplies: it may only read this visitor's own upload
        path = workspace.p("resume.pdf")
        cache = workspace.p("resume.json")
        if _cache_is_fresh(cache, path):
            resume = Resume.model_validate_json(open(cache, encoding="utf-8").read())
        else:
            text = extract_text(path)
            if not text:
                return {"error": "No text found in the PDF. It may be a scanned image."}
            resume = parse_resume(text)
            open(cache, "w", encoding="utf-8").write(resume.model_dump_json(indent=2))
        self.state["resume"] = resume
        return {
            "name": resume.name,
            "skills_count": len(resume.skills),
            "jobs_count": len(resume.experience),
        }

    def tool_load_job(self, path: str = "") -> dict:
        # Ignore any path the model supplies: it may only read this visitor's own job text
        path = workspace.p("job.txt")
        cache = workspace.p("job.json")
        if _cache_is_fresh(cache, path):
            job = JobPost.model_validate_json(open(cache, encoding="utf-8").read())
        else:
            text = load_job_text(path)
            if not text:
                return {"error": "The job file is empty."}
            job = parse_job(text)
            open(cache, "w", encoding="utf-8").write(job.model_dump_json(indent=2))
        self.state["job"] = job
        return {
            "title": job.title,
            "company": job.company,
            "required_skills": job.required_skills,
        }

    def tool_analyze_match(self) -> dict:
        s = self.state
        if s["resume"] is None or s["job"] is None:
            return {"error": "Load the resume and the job first."}
        analysis = analyze_match(s["resume"], s["job"])
        score = compute_score(analysis)
        s["analysis"] = analysis
        s["score"] = score
        s["application"] = None  # old tailored output no longer applies
        return {
            "score": score,
            "matched_required": [m.skill for m in analysis.matched_required],
            "missing_required": analysis.missing_required,
            "missing_preferred": analysis.missing_preferred,
            "experience_fit": analysis.experience_fit,
            "strengths": analysis.strengths,
            "gap_advice": analysis.gap_advice,
        }

    def tool_tailor_application(self) -> dict:
        s = self.state
        if s["analysis"] is None:
            return {"error": "Run analyze_match first."}
        application = generate_application(s["resume"], s["job"], s["analysis"])
        check = fact_check(s["resume"], application)
        problems = code_checks(s["resume"], application)

        resume_md = render_resume_md(s["resume"], application.tailored_resume)
        open(workspace.p("tailored_resume.md"), "w", encoding="utf-8").write(resume_md)
        open(workspace.p("cover_letter.md"), "w", encoding="utf-8").write(application.cover_letter)

        s["application"] = application
        s["resume_md"] = resume_md
        s["safety_notes"] = list(check.unsupported_claims) + problems
        s["safety_ok"] = check.verdict == "pass" and not problems
        return {
            "safety_passed": s["safety_ok"],
            "safety_issues": s["safety_notes"],
            "files_saved": ["tailored_resume.md", "cover_letter.md"],
        }

    def tool_save_to_tracker(self, status: str = "saved", notes: str = "") -> dict:
        s = self.state
        if s["application"] is None:
            return {"error": "Nothing to save yet. Run tailor_application first."}
        if status not in tracker.STATUSES:
            return {"error": f"Status must be one of {tracker.STATUSES}"}

        job = s["job"]
        message = (
            f"Save '{job.title}' at {job.company} "
            f"(match score {s['score']['total']}/100) with status '{status}'?"
        )
        dup = tracker.find_duplicate(job.company, job.title)
        if dup:
            message += f"\nWARNING: already saved as #{dup['id']} (status: {dup['status']})."
        if not s["safety_ok"]:
            message += "\nWARNING: safety checks flagged issues:\n  - " + "\n  - ".join(s["safety_notes"])

        if not self.approve(message):
            return {"saved": False, "reason": "The user declined. Do not retry."}

        app_id = tracker.add_application(
            company=job.company,
            title=job.title,
            score=s["score"]["total"],
            resume_text=s["resume_md"],
            cover_letter=s["application"].cover_letter,
            location=job.location,
            status=status,
            notes=notes,
        )
        return {"saved": True, "id": app_id}

    def tool_list_applications(self, status: str = "") -> dict:
        rows = tracker.list_applications(status or None)
        return {
            "applications": [
                {"id": r["id"], "company": r["company"], "title": r["title"],
                 "score": r["score"], "status": r["status"]}
                for r in rows
            ],
            "counts": tracker.summary(),
        }

    def tool_update_application_status(self, app_id: int, status: str, notes: str = "") -> dict:
        app_id = int(app_id)
        if status not in tracker.STATUSES:
            return {"error": f"Status must be one of {tracker.STATUSES}"}
        app = tracker.get_application(app_id)
        if app is None:
            return {"error": f"No application with id {app_id}."}

        message = (
            f"Change #{app_id} ({app['title']} at {app['company']}) "
            f"from '{app['status']}' to '{status}'?"
        )
        if not self.approve(message):
            return {"updated": False, "reason": "The user declined. Do not retry."}

        tracker.update_status(app_id, status, notes or None)
        return {"updated": True, "id": app_id, "status": status}

    # ---------- the agent loop ----------

    def run_tool(self, name: str, args: dict) -> dict:
        fn = self.registry.get(name)
        if fn is None:
            return {"error": f"Unknown tool: {name}"}
        try:
            return fn(**args)
        except Exception as e:  # send the error back to the model instead of crashing
            return {"error": f"{type(e).__name__}: {e}"}

    def run(self, user_message: str) -> str:
        contents = list(self.history)
        contents.append(
            types.Content(role="user", parts=[types.Part.from_text(text=user_message)])
        )
        config = types.GenerateContentConfig(
            system_instruction=SYSTEM,
            tools=[types.Tool(function_declarations=TOOL_DECLARATIONS)],
            temperature=0,
        )

        for step in range(1, MAX_STEPS + 1):
            response = client.models.generate_content(
                model=MODEL, contents=contents, config=config
            )
            if not response.candidates or not response.candidates[0].content:
                return "The model returned an empty response. Please try again."

            content = response.candidates[0].content
            contents.append(content)  # keep the model's turn exactly as returned

            calls = [p.function_call for p in (content.parts or []) if p.function_call]
            if not calls:
                self.history = contents
                return response.text or ""

            result_parts = []
            for call in calls:
                args = dict(call.args or {})
                self.log(f"  [step {step}] tool: {call.name}({args})")
                result = self.run_tool(call.name, args)
                result_parts.append(
                    types.Part.from_function_response(
                        name=call.name, response={"result": result}
                    )
                )
            contents.append(types.Content(role="user", parts=result_parts))

        return f"Stopped after {MAX_STEPS} steps to protect your quota. Try a simpler request."


if __name__ == "__main__":
    agent = JobAgent()
    print("Job Application Agent. Type 'quit' to exit.")
    while True:
        message = input("\nYou: ").strip()
        if message.lower() in ("quit", "exit"):
            break
        if not message:
            continue
        try:
            print("\nAgent:", agent.run(message))
        except Exception as e:
            print(f"\nSomething went wrong: {type(e).__name__}: {e}")