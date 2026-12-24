"""Summarize observed five-invoice runs. The repository ships with no observations."""
import csv
import json
import sys
from pathlib import Path
from statistics import median


def summarize(path: Path):
    participants = set()
    manual, assisted, baseline_score, tool_score = [], [], [], []
    with path.open(newline="", encoding="utf-8-sig") as file:
        for i, row in enumerate(csv.DictReader(file), start=2):
            pid = row["participant"].strip()
            if not pid or pid in participants or not row["role"].strip() or not row["observation"].strip():
                raise ValueError(f"Row {i} needs a unique participant, role and observation")
            if row["manual_packet"] not in ("A", "B") or row["first_method"] not in ("manual", "assisted"):
                raise ValueError(f"Row {i} needs a packet and task order")
            a, b = int(row["manual_seconds"]), int(row["assisted_seconds"])
            x, y = int(row["manual_correct"]), int(row["assisted_correct"])
            if min(a, b) <= 0 or min(x, y) < 0 or max(x, y) > 5:
                raise ValueError(f"Invalid time or score in row {i}")
            participants.add(pid)
            manual.append(a)
            assisted.append(b)
            baseline_score.append(x)
            tool_score.append(y)
    if not participants:
        return None
    return dict(participants=len(participants), invoices_per_method_per_person=5,
                median_manual_minutes=round(median(manual) / 60, 2),
                median_assisted_minutes=round(median(assisted) / 60, 2),
                manual_correct=sum(baseline_score), assisted_correct=sum(tool_score),
                decisions_per_method=len(participants) * 5)


if __name__ == "__main__":
    file = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_suffix(".csv")
    results = summarize(file)
    print(json.dumps(results, indent=2) if results else "No observations recorded. Timing is unmeasured.")
