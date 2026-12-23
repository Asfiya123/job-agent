import json
import os
import time

from eval_data import RESUME, CASES, call_with_retry
from tools.match import MatchAnalysis, analyze_match, compute_score

PAUSE = 5  # seconds between calls, to stay under the free rate limit

report = []


def out(line=""):
    print(line)
    report.append(line)


def norm(text):
    return text.lower().strip()


def pct(n, d):
    return f"{n / d:.0%}" if d else "n/a"


def get_analysis(name, job):
    """Load a saved result if one exists, otherwise ask the model and save it."""
    os.makedirs("eval_results/cache", exist_ok=True)
    cache_file = f"eval_results/cache/{name}.json"
    if os.path.exists(cache_file):
        print(f"  ({name}: using saved result)")
        with open(cache_file, encoding="utf-8") as f:
            return MatchAnalysis.model_validate_json(f.read()), False
    analysis = call_with_retry(analyze_match, RESUME, job)
    with open(cache_file, "w", encoding="utf-8") as f:
        f.write(analysis.model_dump_json(indent=2))
    return analysis, True


tp = fp = fn = tn = 0
skills_total = skills_correct = unclassified = 0
exp_correct = band_correct = 0
scores = {}

out("MATCHER EVALUATION")
out("=" * 60)

for case in CASES:
    analysis, was_fresh = get_analysis(case["name"], case["job"])
    score = compute_score(analysis)["total"]
    scores[case["name"]] = score

    matched = {norm(m.skill) for m in analysis.matched_required}
    missing = {norm(s) for s in analysis.missing_required}
    mistakes = []

    for skill, expected in case["expected"].items():
        key = norm(skill)
        skills_total += 1
        if key in matched:
            predicted = True
        elif key in missing:
            predicted = False
        else:
            predicted = None
            unclassified += 1
            mistakes.append(f"{skill}: model did not classify it")
            continue

        if predicted == expected:
            skills_correct += 1
        else:
            said = "matched" if predicted else "missing"
            truth = "has it" if expected else "does not have it"
            mistakes.append(f"{skill}: model said {said}, but candidate {truth}")

        if predicted and expected:
            tp += 1
        elif predicted and not expected:
            fp += 1
        elif not predicted and expected:
            fn += 1
        else:
            tn += 1

    lo, hi = case["band"]
    in_band = lo <= score <= hi
    exp_ok = analysis.experience_fit == case["exp"]
    band_correct += in_band
    exp_correct += exp_ok

    out(f"\n{case['name']}")
    out(f"  score {score} (sensible range {lo}-{hi}): {'OK' if in_band else 'OUT OF RANGE'}")
    out(f"  experience: {analysis.experience_fit} (expected {case['exp']}): {'OK' if exp_ok else 'WRONG'}")
    for m in mistakes:
        out(f"  mistake: {m}")
    if was_fresh:
        time.sleep(PAUSE)

# Consistency: run the same job two more times (always fresh calls)
repeat_case = next(c for c in CASES if c["name"] == "partial_fit")
runs = [scores["partial_fit"]]
for _ in range(2):
    time.sleep(PAUSE)
    again = call_with_retry(analyze_match, RESUME, repeat_case["job"])
    runs.append(compute_score(again)["total"])

ranking_ok = scores["strong_fit"] > scores["partial_fit"] > scores["poor_fit"]

out("\n" + "=" * 60)
out("SUMMARY")
out(f"Skill classification accuracy: {skills_correct}/{skills_total} ({pct(skills_correct, skills_total)})")
out(f"Precision of 'matched' (when it says matched, is it true?): {pct(tp, tp + fp)}")
out(f"Recall of 'matched' (did it find skills you really have?): {pct(tp, tp + fn)}")
out(f"Unclassified skills: {unclassified}")
out(f"Experience verdict accuracy: {exp_correct}/{len(CASES)}")
out(f"Scores inside sensible range: {band_correct}/{len(CASES)}")
out(f"Ranking strong > partial > poor: {'OK' if ranking_ok else 'WRONG'}")
out(f"Consistency on the same job (3 runs): {runs}, spread {max(runs) - min(runs)} points")

os.makedirs("eval_results", exist_ok=True)
with open("eval_results/matcher_results.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(report))
print("\nSaved to eval_results/matcher_results.txt")