from pydantic import BaseModel
from google.genai import types

from config import client, MODEL


class JobPost(BaseModel):
    title: str
    company: str
    location: str
    employment_type: str          # full-time, internship, contract, etc.
    required_skills: list[str]    # must-have
    preferred_skills: list[str]   # nice-to-have
    responsibilities: list[str]
    min_experience_years: int     # 0 if not stated
    education_requirement: str
    keywords: list[str]           # important terms an ATS would look for


def load_job_text(path: str) -> str:
    """Read the job post from a text file."""
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read().strip()


def parse_job(text: str) -> JobPost:
    """Ask Gemini to turn a raw job post into a JobPost object."""
    prompt = (
        "Extract the information from this job post into the given structure. "
        "Put must-have skills in required_skills and nice-to-have skills in "
        "preferred_skills. Use only what is written in the post. "
        "If something is missing, use an empty string, empty list, or 0. "
        "Do not invent anything.\n\n"
        f"JOB POST:\n{text}"
    )
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=JobPost,
            temperature=0,
        ),
    )
    return response.parsed