from pypdf import PdfReader
from pydantic import BaseModel
from google.genai import types

from config import client, MODEL


class Experience(BaseModel):
    company: str
    role: str
    duration: str
    bullets: list[str]


class Education(BaseModel):
    institution: str
    degree: str
    year: str


class Resume(BaseModel):
    name: str
    email: str
    phone: str
    summary: str
    skills: list[str]
    experience: list[Experience]
    education: list[Education]
    projects: list[str]


def extract_text(pdf_path: str) -> str:
    """Read all pages of a PDF and return the text."""
    reader = PdfReader(pdf_path)
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages).strip()


def parse_resume(text: str) -> Resume:
    """Ask Gemini to turn raw resume text into a Resume object."""
    prompt = (
        "Extract the information from this resume into the given structure. "
        "Use only what is written in the resume. "
        "If something is missing, use an empty string or empty list. "
        "Do not invent anything.\n\n"
        f"RESUME:\n{text}"
    )
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=Resume,
            temperature=0,
        ),
    )
    return response.parsed