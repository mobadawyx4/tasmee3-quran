#!/usr/bin/env python3
"""Aggregate local real-user Tasmee3 evaluation exports (no voice audio).

Usage:
    python3 scripts/aggregate_user_eval.py <dir_with_exports>

Expected files inside <dir_with_exports> (recursively):
  - *false-alarms*.json : exported from in-app «دي مش غلطة» button
  - *session_summary*.json (optional): per-tester JSON with:
        {
          "tester_id": "t01",
          "total_words_read": 115,
          "deliberate_mistakes_total": 2,
          "deliberate_mistakes_caught": 2
        }
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any


def aggregate(root: Path) -> dict[str, Any]:
    false_alarm_files = sorted(root.rglob("*false-alarms*.json"))
    summary_files = sorted(root.rglob("*session_summary*.json"))

    total_false_reds = 0
    word_counter: Counter[str] = Counter()
    for fp in false_alarm_files:
        data = json.loads(fp.read_text(encoding="utf-8"))
        reports = data.get("reports", data if isinstance(data, list) else [])
        for r in reports:
            total_false_reds += 1
            exp = str(r.get("expected_word") or r.get("expected") or "").strip()
            if exp:
                word_counter[exp] += 1

    total_words = 0
    delib_total = 0
    delib_caught = 0
    testers = 0
    for sf in summary_files:
        s = json.loads(sf.read_text(encoding="utf-8"))
        items = s if isinstance(s, list) else [s]
        for item in items:
            testers += 1
            total_words += int(item.get("total_words_read", 0))
            delib_total += int(item.get("deliberate_mistakes_total", 0))
            delib_caught += int(item.get("deliberate_mistakes_caught", 0))

    false_red_per_100 = (total_false_reds * 100.0 / total_words) if total_words > 0 else None
    recall_pct = (delib_caught * 100.0 / delib_total) if delib_total > 0 else None

    return {
        "testers": testers,
        "false_alarm_files": len(false_alarm_files),
        "total_words_read": total_words,
        "total_false_reds": total_false_reds,
        "false_red_per_100_words": round(false_red_per_100, 2) if false_red_per_100 is not None else None,
        "deliberate_mistakes_total": delib_total,
        "deliberate_mistakes_caught": delib_caught,
        "deliberate_mistake_recall_pct": round(recall_pct, 1) if recall_pct is not None else None,
        "top_false_alarm_words": word_counter.most_common(10),
    }


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/aggregate_user_eval.py <dir_with_exports>")
        return 1
    root = Path(sys.argv[1])
    if not root.exists():
        print(f"Directory not found: {root}")
        return 1
    result = aggregate(root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
