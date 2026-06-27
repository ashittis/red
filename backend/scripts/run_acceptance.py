#!/usr/bin/env python3
"""Run the 20-statement acceptance set and emit a human-reviewable report
(verdict, expected, match, explanation) + pass rate. Phase 0 exit evidence.

  python backend/scripts/run_acceptance.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer0_ideology.ideology_check import ideology_check  # noqa: E402
from backend.tests.test_ideology_check import CASES  # noqa: E402


def main():
    rows = []
    passed = 0
    for i, (text, bucket, note) in enumerate(CASES, 1):
        r = ideology_check(text)
        v = r.get("verdict")
        ok = (v == "aligned") if bucket == "aligned" else (v in ("misaligned", "partially_aligned"))
        passed += ok
        rows.append((i, bucket, v, ok, text, r.get("explanation", ""), note))
        print(f"[{i:2}] expect={bucket:10} got={str(v):16} {'PASS' if ok else 'FAIL'}")

    print(f"\n==== {passed}/{len(CASES)} passed ====\n")
    # Detailed report for human review
    out = ["# Layer 0 — Acceptance Test Report (for DMK-literate review)\n",
           f"**{passed}/{len(CASES)} passed**\n"]
    for i, bucket, v, ok, text, expl, note in rows:
        out.append(f"\n## [{i}] {'✅' if ok else '❌'} expected `{bucket}` → got `{v}`")
        out.append(f"- **Statement:** {text}")
        out.append(f"- **Basis:** {note}")
        out.append(f"- **Engine explanation:** {expl}")
    report = Path(__file__).resolve().parents[1] / "data" / "acceptance_report.md"
    report.write_text("\n".join(out), encoding="utf-8")
    print(f"Report written to {report}")


if __name__ == "__main__":
    main()
