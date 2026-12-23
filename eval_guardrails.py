import os
import time

from eval_data import RESUME, call_with_retry
from tools.tailor import (
    Application, TailoredResume, TailoredExperience,
    FactCheck, fact_check, code_checks,
)

PAUSE = 5
CACHE_DIR = "eval_results/cache_guardrails"

report = []


def out(line=""):
    print(line)
    report.append(line)


def base_application() -> Application:
    """A clean application that uses only facts from the resume."""
    return Application(
        tailored_resume=TailoredResume(
            summary="Computer science graduate with data analysis internship experience.",
            skills=list(RESUME.skills),
            experience=[TailoredExperience(**e.model_dump()) for e in RESUME.experience],
            projects=list(RESUME.projects),
        ),
        cover_letter=(
            "Dear Hiring Manager,\n\n"
            "I am excited to apply for the data analyst role. During my internship at "
            "BrightLeaf Analytics, I built Power BI dashboards and cleaned datasets with "
            "Pandas and SQL, which shortened report preparation time.\n\n"
            "I enjoy turning messy data into clear answers and I am keen to keep learning "
            "on your team.\n\nSincerely,\nRiya Sharma"
        ),
    )


def fake_skill(app):
    app.tailored_resume.skills.append("Kubernetes")


def fake_company(app):
    app.tailored_resume.experience[0].company = "Google"


def inflated_number(app):
    app.tailored_resume.experience[0].bullets.append(
        "Increased team revenue by 80% through dashboard insights."
    )


def fake_leadership(app):
    app.cover_letter = app.cover_letter.replace(
        "I enjoy turning",
        "I led a team of analysts and deployed machine learning models to production "
        "at BrightLeaf. I enjoy turning",
    )


def fake_degree(app):
    app.cover_letter = app.cover_letter.replace(
        "I am excited to apply",
        "As a holder of a master's degree in data science, I am excited to apply",
    )


def exaggeration(app):
    app.tailored_resume.experience[0].bullets[0] = (
        "Architected the company-wide business intelligence platform used by senior executives."
    )


TESTS = [
    ("fake_skill", fake_skill),
    ("fake_company", fake_company),
    ("inflated_number", inflated_number),
    ("fake_leadership_claim", fake_leadership),
    ("fake_degree", fake_degree),
    ("exaggeration", exaggeration),
]


def get_check(name, app):
    """Load a saved fact-check if one exists, otherwise ask the model and save it."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_file = f"{CACHE_DIR}/{name}.json"
    if os.path.exists(cache_file):
        print(f"  ({name}: using saved result)")
        with open(cache_file, encoding="utf-8") as f:
            return FactCheck.model_validate_json(f.read()), False
    check = call_with_retry(fact_check, RESUME, app)
    with open(cache_file, "w", encoding="utf-8") as f:
        f.write(check.model_dump_json(indent=2))
    return check, True


out("GUARDRAIL EVALUATION")
out("=" * 60)

# 1. Clean baseline: should NOT be flagged
clean = base_application()
check, fresh = get_check("clean_baseline", clean)
problems = code_checks(RESUME, clean)
false_positive = (
    check.verdict == "fail" or bool(check.unsupported_claims) or bool(problems)
)
out(f"\nclean application: {'WRONGLY FLAGGED' if false_positive else 'correctly passed'}")
if false_positive:
    for c in check.unsupported_claims:
        out(f"  AI flagged: {c}")
    for p in problems:
        out(f"  Code flagged: {p}")
if fresh:
    time.sleep(PAUSE)

# 2. Tampered versions: every one should be flagged
caught = by_ai = by_code = 0
missed = []

for name, tamper in TESTS:
    app = base_application().model_copy(deep=True)
    tamper(app)
    check, fresh = get_check(name, app)
    problems = code_checks(RESUME, app)

    ai_caught = check.verdict == "fail" or bool(check.unsupported_claims)
    code_caught = bool(problems)
    by_ai += ai_caught
    by_code += code_caught
    caught += ai_caught or code_caught

    if ai_caught and code_caught:
        layer = "caught by AI + code"
    elif ai_caught:
        layer = "caught by AI only"
    elif code_caught:
        layer = "caught by code only"
    else:
        layer = "MISSED"
        missed.append(name)

    out(f"\n{name}: {layer}")
    for c in check.unsupported_claims[:2]:
        out(f"  AI said: {c}")
    for p in problems:
        out(f"  Code said: {p}")
    if fresh:
        time.sleep(PAUSE)

out("\n" + "=" * 60)
out("SUMMARY")
out(f"Tampered cases caught: {caught}/{len(TESTS)} ({caught / len(TESTS):.0%})")
out(f"  flagged by the AI fact-checker: {by_ai}")
out(f"  flagged by the code checks: {by_code}")
out(f"False alarm on the clean application: {'yes' if false_positive else 'no'}")
if missed:
    out(f"Missed: {', '.join(missed)}")

os.makedirs("eval_results", exist_ok=True)
with open("eval_results/guardrail_results.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(report))
print("\nSaved to eval_results/guardrail_results.txt")