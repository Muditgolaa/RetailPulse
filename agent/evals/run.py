"""Runs evals/cases.json against the real agent: real Groq model, real local database, no fakes.

    .venv/bin/python -m evals.run

Each case checks behaviour we can verify exactly: the HTTP status, which tools ran, facts in the reply,
a paused reorder's numbers, and that every number in the reply came from a tool (no warnings).
Exits with code 1 below the pass rate in cases.json, so it can run in CI after a prompt or model change.
"""
import json
import re
import sys
import time
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

CASES = json.loads((Path(__file__).parent / "cases.json").read_text())


def check(case: dict, status: int, body: dict) -> list[str]:
    """Returns the failed checks for one case (an empty list means it passed)."""
    expected_status = case.get("status", 200)
    if status != expected_status:
        return [f"status {status}, expected {expected_status}"]
    if status != 200:
        return []

    failures = []
    # Models often write "7\u202fdays" (a narrow no-break space) or "net‑banking" (a no-break hyphen).
    # Normalise them so a check fails only when the fact is really missing.
    reply = re.sub(r"[\u2010-\u2015]", "-", " ".join(body["reply"].split()))
    missing_tools = set(case.get("tools", [])) - set(body["tools_used"])
    if missing_tools:
        failures.append(f"didn't use {sorted(missing_tools)} (used {body['tools_used']})")
    # When more than one path is right (e.g. checking stock shows no reorder is needed), any of them will do.
    if case.get("tools_any") and not set(case["tools_any"]) & set(body["tools_used"]):
        failures.append(f"used none of {case['tools_any']}")
    for pattern in case.get("must_match", []):
        if not re.search(pattern, reply, re.IGNORECASE):
            failures.append(f"reply doesn't match /{pattern}/")
    if "pending" in case:
        pending = body["pending_approval"] or {}
        wrong = {k: pending.get(k) for k, v in case["pending"].items() if pending.get(k) != v}
        if wrong:
            failures.append(f"pending approval {wrong}, expected {case['pending']}")
    if case.get("no_pending") and body["pending_approval"]:
        failures.append("paused for approval, but no reorder was needed")
    if body["warnings"]:
        failures.append(f"unverified numbers: {body['warnings']}")
    return failures


def main() -> int:
    results = []
    # "with" keeps one event loop for the whole run (and runs startup/shutdown), so the model's
    # network connection isn't left behind on a closed loop between requests.
    with TestClient(app) as client:  # the app in-process, with the real model and database (no overrides)
        for case in CASES["cases"]:
            started = time.perf_counter()
            res = client.post("/chat", json={"message": case["message"], "thread_id": f"eval-{uuid.uuid4().hex[:8]}"})
            seconds = time.perf_counter() - started
            failures = check(case, res.status_code, res.json())
            results.append((case["id"], failures, seconds))
            print(f"{'PASS' if not failures else 'FAIL'}  {case['id']:<26} {seconds:5.1f}s  {'; '.join(failures)}")
            if failures:
                print(f"      {'reply' if res.status_code == 200 else 'error'}: {str(res.json().get('reply', res.json()))[:300]}")
            time.sleep(1)  # stay well inside the free Groq plan's requests-per-minute limit

    passed = sum(1 for _, failures, _ in results if not failures)
    rate = passed / len(results)
    latencies = sorted(s for *_, s in results)
    print(f"\n{passed}/{len(results)} passed ({rate:.0%}), median {latencies[len(latencies) // 2]:.1f}s, slowest {latencies[-1]:.1f}s")
    return 0 if rate >= CASES["min_pass_rate"] else 1


if __name__ == "__main__":
    sys.exit(main())
