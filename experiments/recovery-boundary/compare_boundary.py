"""Replay boundary trials on both Judges against the fixed fixture's 22-second oracle."""

import json
import sys
from collections import Counter
from pathlib import Path

from compare import assess, paired_judges
from run_boundary import FIXTURES

EXPECTED_BOUND = 22.0
WINDOW_SECONDS = 5.0


def classify(path, judges):
    sample = json.loads(path.read_text())
    row = assess(sample, judges)
    row["evidence"] = f"{path.parent.name}/{path.name}"
    expected_commit = FIXTURES[row["stack"]]["target"][2]
    if row["request"]["commitSha"] != expected_commit:
        raise ValueError(f"Unexpected fixture commit in {path}")
    if "bound_seconds" not in row:
        row["boundary_group"] = "unscorable"
        return row
    observation = sample["http_evidence_only"]["chaos_observation"]
    configuration = observation["target_configuration"]
    probe = configuration["readiness_probe"]
    if (configuration.get("termination_grace_period_seconds"), probe.get("period_seconds"),
        probe.get("success_threshold")) != (10, 2, 1):
        raise ValueError(f"Unexpected workload policy in {path}")
    if any((probe.get("initial_delay_seconds"), configuration.get("min_ready_seconds"))):
        raise ValueError(f"Unexpected readiness delay in {path}")
    if row["bound_seconds"] != EXPECTED_BOUND:
        raise ValueError(f"Judge bound disagrees with the documented fixture policy in {path}")
    delta = round(row["recovery_seconds"] - EXPECTED_BOUND, 2)
    row["distance_from_bound_seconds"] = delta
    row["expected_verdict"] = "Fail" if delta > 0 else "Pass"
    row["boundary_group"] = (
        ("above" if delta > 0 else "at_or_below") if abs(delta) <= WINDOW_SECONDS else "outside_window"
    )
    return row


def summarize(rows):
    below = [row for row in rows if row["boundary_group"] == "at_or_below"]
    above = [row for row in rows if row["boundary_group"] == "above"]
    return {
        "recorded": len(rows),
        "boundary_groups": dict(Counter(row["boundary_group"] for row in rows)),
        "false_pass_denominator": len(above),
        "false_fail_denominator": len(below),
        "versions": {
            mode: {
                version: {
                    "false_pass": sum(row[mode][version]["verdict"] == "Pass" for row in above),
                    "false_fail": sum(row[mode][version]["verdict"] == "Fail" for row in below),
                    "error": sum(row[mode][version]["verdict"] == "Error" for row in below + above),
                }
                for version in ("before", "after")
            }
            for mode in ("original", "legacy")
        },
    }


if __name__ == "__main__":
    source, out = map(Path, sys.argv[1:])
    judges, hashes = paired_judges()
    rows = [classify(path, judges) for path in sorted(source.glob("boundary-*/run-*.json"))]
    ids = {(row["stack"], row["delay_seconds"], row["repeat"]) for row in rows}
    expected = {(stack, delay, repeat) for stack in FIXTURES for delay in (18, 24) for repeat in (1, 2, 3)}
    if len(rows) != len(ids) or ids != expected:
        raise SystemExit(f"Unexpected or missing matrix samples: expected {sorted(expected)}, observed {sorted(ids)}")
    summary = summarize(rows)
    document = {
        "fixture_bound_seconds": EXPECTED_BOUND,
        "window_seconds": WINDOW_SECONDS,
        "judge_source_hashes": hashes,
        "summary": summary,
        "cases": rows,
    }
    out.write_text(json.dumps(document, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
