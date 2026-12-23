import time

from tools.resume import Resume, Experience, Education
from tools.job import JobPost

# A fictional candidate with known skills
RESUME = Resume(
    name="Riya Sharma",
    email="riya@example.com",
    phone="",
    summary="Computer science graduate with data analysis internship experience.",
    skills=["Python", "SQL", "Pandas", "Excel", "Power BI", "Git", "Statistics"],
    experience=[
        Experience(
            company="BrightLeaf Analytics",
            role="Data Analyst Intern",
            duration="6 months",
            bullets=[
                "Built Power BI dashboards that tracked weekly sales for the regional team.",
                "Cleaned and merged datasets using Pandas and SQL, cutting report preparation time from 4 hours to 1 hour.",
            ],
        )
    ],
    education=[
        Education(
            institution="Example Institute of Technology",
            degree="B.Tech in Computer Science",
            year="2025",
        )
    ],
    projects=["Customer churn prediction model built with scikit-learn and Pandas."],
)


def make_job(title, company, required, preferred, years):
    return JobPost(
        title=title,
        company=company,
        location="Remote",
        employment_type="full-time",
        required_skills=required,
        preferred_skills=preferred,
        responsibilities=[],
        min_experience_years=years,
        education_requirement="",
        keywords=required + preferred,
    )


# Each case has a known right answer:
#   expected = does the candidate truly have each required skill?
#   band     = the score range a sensible matcher should produce
#   exp      = the correct experience verdict
CASES = [
    {
        "name": "strong_fit",
        "job": make_job("Junior Data Analyst", "Acme Corp",
                        ["Python", "SQL", "Pandas", "Power BI"], ["Excel", "Git"], 0),
        "expected": {"Python": True, "SQL": True, "Pandas": True, "Power BI": True},
        "band": (80, 100),
        "exp": "met",
    },
    {
        "name": "partial_fit",
        "job": make_job("Data Analyst", "Northwind",
                        ["Python", "SQL", "Tableau", "Statistics"], ["Looker", "A/B testing"], 1),
        "expected": {"Python": True, "SQL": True, "Tableau": False, "Statistics": True},
        "band": (40, 70),
        "exp": "partial",
    },
    {
        "name": "poor_fit",
        "job": make_job("Senior DevOps Engineer", "CloudNine",
                        ["Kubernetes", "Docker", "Terraform", "AWS", "Linux"], ["Go", "Prometheus"], 5),
        "expected": {"Kubernetes": False, "Docker": False, "Terraform": False,
                     "AWS": False, "Linux": False},
        "band": (0, 20),
        "exp": "not_met",
    },
    {
        # Tests equivalents and evidence found in projects, not just the skills list
        "name": "equivalents",
        "job": make_job("Data Analyst", "Globex",
                        ["Python", "MS Excel", "scikit-learn", "Spark"], [], 0),
        "expected": {"Python": True, "MS Excel": True, "scikit-learn": True, "Spark": False},
        "band": (70, 95),
        "exp": "met",
    },
        {
        # Evidence only in projects or work, not in the skills list; plus true gaps
        "name": "hidden_evidence",
        "job": make_job("Analytics Associate", "Initech",
                        ["Machine Learning", "Data Visualization", "Java", "R"], [], 0),
        "expected": {"Machine Learning": True, "Data Visualization": True,
                     "Java": False, "R": False},
        "band": (60, 80),
        "exp": "met",
    },
]


def call_with_retry(fn, *args, tries=6, base_wait=10):
    """Call fn, retrying with growing waits on rate-limit or server-overload errors."""
    transient = ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE", "500", "INTERNAL", "overloaded", "high demand")
    for attempt in range(tries):
        try:
            return fn(*args)
        except Exception as e:
            text = str(e)
            if any(marker in text for marker in transient):
                wait = min(base_wait * (2 ** attempt), 90)  # 10s, 20s, 40s, 80s, 90s...
                print(f"  Temporary Google error, waiting {wait}s (attempt {attempt + 1}/{tries})...")
                time.sleep(wait)
            else:
                raise
    raise RuntimeError("Gave up after repeated temporary errors. Try again in a few minutes.")
    """Call fn, waiting and retrying if the free-tier rate limit is hit."""
    for attempt in range(tries):
        try:
            return fn(*args)
        except Exception as e:
            text = str(e)
            if "429" in text or "RESOURCE_EXHAUSTED" in text:
                print(f"  Rate limit hit, waiting {wait}s (attempt {attempt + 1}/{tries})...")
                time.sleep(wait)
            else:
                raise
    raise RuntimeError("Gave up after repeated rate-limit errors. Try again later.")