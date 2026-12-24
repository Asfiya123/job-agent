# Job Application Agent

Why I built this" under the title makes it personal. For example: "I built this for my own job search, because tailoring a resume for every application is slow and it is easy to accidentally exaggerate.

An AI agent that compares your resume with a job post, scores the match, rewrites your resume and cover letter for the role without inventing facts, and tracks your applications. Nothing is saved without your approval.

Built with Python, Google Gemini, Streamlit, Pydantic, and SQLite.

## Demo

![Match analysis](docs/analyze.png)
![Tailored application and safety check](docs/tailor.png)
![Application tracker](docs/tracker.png)
![Evaluation results](docs/eval.png)

## How it works

```
Resume PDF + job post
        |
        v
Parsers (Gemini returns structured JSON, validated by Pydantic)
        |
        v
Matcher: AI judges which skills match, code computes the score
        |
        v
Tailor: rewrites resume and cover letter from real facts only
        |
        v
Safety: AI fact-check + code checks for invented claims
        |
        v
Human approval --> SQLite tracker
```

An agent loop lets Gemini choose which tool to call (load, analyze, tailor, save, list, update). The Streamlit app offers a button-driven interface and a chat page.

## Design decisions

- **The AI judges skills, code computes the score.** A fixed formula (60 points for required skills, 20 for preferred, 20 for experience) keeps scores consistent and explainable.
- **Two safety layers.** Code catches structured edits (new skills, employers, numbers). An AI fact-checker catches invented claims written as ordinary sentences.
- **Human in the loop.** Saving or changing the tracker needs explicit approval, enforced in code. Flagged applications need an extra confirmation.
- **Limits.** The agent loop stops after 12 steps, tool errors are returned to the model instead of crashing, and there is no delete tool.

## Evaluation

Tested with a fictional candidate and hand-written cases (see `eval_data.py`).

**Matcher** (5 job cases, 21 required-skill judgments):

| Measure | Result |
|---|---|
| Skill classification accuracy | 21/21 |
| Precision / recall of "matched" | 100% / 100% |
| Experience verdicts correct | 5/5 |
| Scores inside sensible range | 5/5 |
| Ranking strong > partial > poor | Correct |
| Same job, 3 runs | 55, 55, 55 |

**Guardrails** (6 injected fabrications: fake skill, fake employer, inflated metric, invented leadership, invented degree, exaggerated scope):

| Measure | Result |
|---|---|
| Fabrications caught | 6/6 |
| Caught by the AI fact-checker | 6 |
| Caught by the code checks | 3 (the structured edits) |
| False alarm on the clean application | None |

The test sets are small and the fabrications are blatant, so these numbers show the approach works. They do not prove it is perfect. Re-run with `python eval_matcher.py` and `python eval_guardrails.py` (delete the `eval_results/cache*` folders for a fresh run).

The `eval_*` scripts use a fictional candidate and deliberately false claims as fixed test cases. They are not used by the app.

## Known limitations

- Resume parsing quality depends on the PDF. Scanned images are not supported.
- Jobs that list no preferred skills receive the full 20 preferred points, which inflates their scores.
- The AI fact-checker can miss subtle exaggerations. Always read the output before sending it.
- Scores are guidance, not a prediction of hiring decisions.
- Single-user, local app: it stores one resume and one database in `data/`. It is not safe to host publicly as is.
- The free Gemini tier has rate limits and occasional overload errors.

## Run it yourself

1. Install Python 3.10 or newer.
2. Get a free API key at https://aistudio.google.com
3. Set up the project:

```
git clone https://github.com/Asfiya123/job-agent.git
cd job-agent
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On Mac or Linux, activate with `source venv/bin/activate` instead.

4. Create a file named `.env` containing:

```
GEMINI_API_KEY=your_key_here
```

5. Start the app:

```
streamlit run app.py
```

6. Try it with `sample_data/sample_resume.pdf` and the text in `sample_data/sample_job.txt`.

If you see a "model not found" error, update `MODEL` in `config.py`. Google retires model names often.