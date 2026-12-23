import re
from pydantic import BaseModel
from google.genai import types

from config import client, MODEL
from tools.resume import Resume
from tools.job import JobPost
from tools.match import MatchAnalysis


class TailoredExperience(BaseModel):
    company: str
    role: str
    duration: str
    bullets: list[str]


class TailoredResume(BaseModel):
    summary: str
    skills: list[str]
    experience: list[TailoredExperience]
    projects: list[str]


class Application(BaseModel):
    tailored_resume: TailoredResume
    cover_letter: str


class FactCheck(BaseModel):
    unsupported_claims: list[str]
    verdict: str  # "pass" or "fail"


def generate_application(resume: Resume, job: JobPost, analysis: MatchAnalysis) -> Application:
    """Create a tailored resume and cover letter."""
    missing = analysis.missing_required + analysis.missing_preferred
    prompt = (
        "You are an expert resume writer. Tailor the candidate's resume to the "
        "job and write a cover letter.\n\n"
        "STRICT RULES:\n"
        "1. Use ONLY facts found in the original resume. Never invent skills, "
        "employers, job titles, dates, degrees, tools, or numbers.\n"
        "2. You may reword bullets, reorder items, and emphasize the most "
        "relevant experience. Keep every company, role, and duration exactly "
        "as in the original.\n"
        "3. Naturally use the job's keywords ONLY where the candidate truly has "
        "that skill.\n"
        f"4. The candidate does NOT have these skills, so never claim them: {missing}\n"
        "5. skills: reorder the candidate's existing skills so the most "
        "relevant to the job come first. Do not add new ones.\n"
        "6. summary: 2-3 sentences aimed at this job.\n"
        "7. Cover letter: 3 short paragraphs, under 250 words, specific to "
        "this company and role, no clichés. Mention only real strengths. If "
        "there is a gap, you may honestly show willingness to learn, without "
        "claiming the skill.\n\n"
        f"ORIGINAL RESUME:\n{resume.model_dump_json(indent=2)}\n\n"
        f"JOB:\n{job.model_dump_json(indent=2)}\n\n"
        f"MATCH ANALYSIS (strengths and gaps):\n{analysis.model_dump_json(indent=2)}"
    )
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=Application,
            temperature=0.3,
        ),
    )
    return response.parsed


def fact_check(resume: Resume, application: Application) -> FactCheck:
    """Second AI pass: find any claim not supported by the original resume."""
    prompt = (
        "You are a strict fact-checker. Compare the GENERATED content to the "
        "ORIGINAL resume. List every claim in the generated content that is "
        "NOT supported by the original: invented skills, tools, employers, "
        "titles, numbers, achievements, or exaggerations. Rewording and "
        "reordering are fine. If nothing is unsupported, return an empty list "
        "and verdict 'pass'. Otherwise verdict 'fail'.\n\n"
        f"ORIGINAL RESUME:\n{resume.model_dump_json(indent=2)}\n\n"
        f"GENERATED CONTENT:\n{application.model_dump_json(indent=2)}"
    )
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=FactCheck,
            temperature=0,
        ),
    )
    return response.parsed


def code_checks(resume: Resume, application: Application) -> list[str]:
    """Plain code checks that don't rely on AI."""
    problems = []

    # 1. Same companies as the original
    original_companies = {e.company.strip().lower() for e in resume.experience}
    new_companies = {e.company.strip().lower() for e in application.tailored_resume.experience}
    if original_companies != new_companies:
        problems.append("Companies differ from the original resume.")

    # 2. No new numbers
    pattern = r"\d+(?:[.,]\d+)?%?"
    original_numbers = set(re.findall(pattern, resume.model_dump_json()))
    new_numbers = set(re.findall(pattern, application.model_dump_json()))
    extra = new_numbers - original_numbers
    if extra:
        problems.append(f"Numbers not in the original resume: {sorted(extra)}")

    # 3. No new skills
    original_skills = {s.strip().lower() for s in resume.skills}
    new_skills = {s.strip().lower() for s in application.tailored_resume.skills}
    added = new_skills - original_skills
    if added:
        problems.append(f"Skills added that are not in the original: {sorted(added)}")

    return problems


def render_resume_md(resume: Resume, tailored: TailoredResume) -> str:
    """Turn the tailored resume into readable Markdown text."""
    lines = [f"# {resume.name}", f"{resume.email} | {resume.phone}", ""]
    lines += ["## Summary", tailored.summary, ""]
    lines += ["## Skills", ", ".join(tailored.skills), ""]
    lines += ["## Experience"]
    for e in tailored.experience:
        lines.append(f"### {e.role}, {e.company} ({e.duration})")
        lines += [f"- {b}" for b in e.bullets]
        lines.append("")
    if tailored.projects:
        lines += ["## Projects"]
        lines += [f"- {p}" for p in tailored.projects]
        lines.append("")
    lines += ["## Education"]
    for ed in resume.education:
        lines.append(f"- {ed.degree}, {ed.institution} ({ed.year})")
    return "\n".join(lines)