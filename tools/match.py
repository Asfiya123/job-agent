from pydantic import BaseModel
from google.genai import types

from config import client, MODEL
from tools.resume import Resume
from tools.job import JobPost


class SkillMatch(BaseModel):
    skill: str
    evidence: str   # where the resume shows this skill


class MatchAnalysis(BaseModel):
    matched_required: list[SkillMatch]
    missing_required: list[str]
    matched_preferred: list[SkillMatch]
    missing_preferred: list[str]
    experience_fit: str       # "met", "partial" or "not_met"
    experience_note: str
    strengths: list[str]
    gap_advice: list[str]


def analyze_match(resume: Resume, job: JobPost) -> MatchAnalysis:
    """Ask Gemini to judge which job requirements the resume satisfies."""
    prompt = (
        "You are a careful recruiter. Compare the RESUME to the JOB.\n\n"
        "Rules:\n"
        "- Every skill in the job's required_skills must appear in exactly one "
        "of matched_required or missing_required. Do the same for "
        "preferred_skills.\n"
        "- Count a skill as matched only if the resume shows real evidence "
        "(a listed skill, project, or work experience). Treat obvious "
        "equivalents as matches (for example JS and JavaScript). Quote the "
        "evidence briefly.\n"
        "- experience_fit is 'met' if the resume satisfies "
        "min_experience_years, 'partial' if it is close or partly relevant, "
        "otherwise 'not_met'.\n"
        "- strengths: the 2-4 strongest reasons this candidate fits.\n"
        "- gap_advice: honest, practical steps to close the gaps. "
        "Never suggest claiming skills the candidate does not have.\n"
        "- Use only facts from the resume. Do not invent anything.\n\n"
        f"RESUME:\n{resume.model_dump_json(indent=2)}\n\n"
        f"JOB:\n{job.model_dump_json(indent=2)}"
    )
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=MatchAnalysis,
            temperature=0,
        ),
    )
    return response.parsed


def compute_score(analysis: MatchAnalysis) -> dict:
    """Turn the analysis into a score using a fixed formula."""
    req_total = len(analysis.matched_required) + len(analysis.missing_required)
    pref_total = len(analysis.matched_preferred) + len(analysis.missing_preferred)

    req_cov = len(analysis.matched_required) / req_total if req_total else 1.0
    pref_cov = len(analysis.matched_preferred) / pref_total if pref_total else 1.0
    exp_cov = {"met": 1.0, "partial": 0.5}.get(analysis.experience_fit, 0.0)

    required_pts = round(req_cov * 60)
    preferred_pts = round(pref_cov * 20)
    experience_pts = round(exp_cov * 20)

    return {
        "total": required_pts + preferred_pts + experience_pts,
        "required": required_pts,
        "preferred": preferred_pts,
        "experience": experience_pts,
    }


def simple_overlap(resume: Resume, job: JobPost) -> float:
    """Plain word matching, used as a sanity check against the AI result."""
    have = {s.lower().strip() for s in resume.skills}
    need = {s.lower().strip() for s in job.required_skills}
    if not need:
        return 1.0
    return len(have & need) / len(need)