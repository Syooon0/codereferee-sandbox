"""Compare paired Judges on the recorded observations and summarize false passes.

Run with an AI Core checkout at BASE plus the published recovery-bound patch.
Pass the downloaded Actions artifact directory and a directory for the result JSON.
"""

import ast
import copy
import hashlib
import json
import math
import subprocess
import sys
from collections import Counter
from pathlib import Path

from app.agents import nodes
from app.config import get_settings
from app.models import AgentState, JobStatus, RepositoryPreflightReport
from app.sandbox.docker_runner import _sandbox_result_from_response
from app.workflow import repository_validation as workflow

BASE = "6acc098f485c948b6badad18c75229cc9ff8e9d6"
BOUND = "_expected_recovery_bound"


def split_judge(source):
    tree = ast.parse(source)
    bound = next(item for item in tree.body if getattr(item, "name", None) == BOUND)
    tree.body.remove(bound)
    return ast.dump(tree), bound


def paired_judges():
    ai_core = Path(nodes.__file__).resolve().parents[2]
    old_source = subprocess.check_output(
        ["git", "-C", str(ai_core), "show", f"{BASE}:ai-core/app/agents/nodes.py"], text=True
    )
    new_source = Path(nodes.__file__).read_text()
    old_rest, old_bound = split_judge(old_source)
    new_rest, _ = split_judge(new_source)
    if old_rest != new_rest:
        raise ValueError("The recovery bound must be the only Judge code difference")
    namespace = dict(vars(nodes))
    module = ast.Module(body=[old_bound], type_ignores=[])
    exec(compile(module, f"{BASE}:nodes.py", "exec"), namespace)
    hashes = {
        "before": hashlib.sha256(old_source.encode()).hexdigest(),
        "after": hashlib.sha256(new_source.encode()).hexdigest(),
    }
    return {"before": namespace[BOUND], "after": nodes._expected_recovery_bound}, hashes


def judge(sample, observed, bound):
    preflight = RepositoryPreflightReport(
        repository_url=sample["request"]["repositoryUrl"], cloneable=True, executable=True,
        resolved_commit_sha=sample["request"]["commitSha"],
    )
    state = AgentState(
        job_id=sample["request"]["requestId"],
        repository_url=preflight.repository_url,
        status=JobStatus.running,
        chaos_mode="litmus_pod_delete",
        preflight_report=preflight,
        execution_result=_sandbox_result_from_response(json.dumps(observed), 0),
    )
    state.metrics = workflow._metrics_from_execution(state)
    state.sre_metrics = workflow._sre_metrics_from_execution(state)
    original = nodes._expected_recovery_bound
    try:
        nodes._expected_recovery_bound = bound
        problem = workflow._infra_error_reason(state)
        verdict = {"status": "Error", "reason_category": problem} if problem else nodes._fallback_judge(state)
    finally:
        nodes._expected_recovery_bound = original
    return {
        "verdict": verdict["status"],
        "category": verdict.get("reason_category"),
        "bound_seconds": bound(observed["chaos_observation"]),
    }


def assess(sample, judges):
    row = {key: sample[key] for key in ("stack", "delay_seconds", "repeat", "request")}
    observed = sample.get("http_evidence_only", {})
    observation = observed.get("chaos_observation", {})
    recovery = observation.get("recovery_seconds")
    row.update(observation_status=observed.get("observationStatus"), recovery_seconds=recovery,
               response_sha256=sample.get("response_sha256"), failed_step=sample.get("failed_step"),
               infrastructure_error=observed.get("infraError") or sample.get("http_error") or sample.get("transport_error"))
    if observed.get("observationStatus") != "observed":
        return row | {"outcome": "execution_or_observation_error"}
    if (
        observed.get("commitSha") != sample["request"]["commitSha"]
        or observation.get("type") != "pod_delete"
        or observation.get("kill_method") != "litmus_pod_delete"
        or not observation.get("recovered")
        or not (observation.get("target_pod_uid") and observation.get("replacement_pod_uid"))
        or observation["target_pod_uid"] == observation["replacement_pod_uid"]
        or not isinstance(recovery, (int, float))
        or not math.isfinite(recovery)
        or recovery < 0
        or not isinstance(observation.get("target_configuration"), dict)
    ):
        return row | {"outcome": "insufficient_recovery_evidence"}
    bound = judges["after"](observation)
    if bound is None:
        return row | {"outcome": "missing_recovery_bound"}
    legacy = copy.deepcopy(observed)
    legacy_observation = legacy["chaos_observation"]
    legacy_observation["workload"] = legacy_observation.pop("target_configuration")
    return row | {
        "outcome": "exceeded_bound" if recovery > bound else "within_bound",
        "bound_seconds": bound,
        "original": {version: judge(sample, observed, function) for version, function in judges.items()},
        "legacy": {version: judge(sample, legacy, function) for version, function in judges.items()},
    }


def summarize(rows):
    defects = [r for r in rows if r["outcome"] == "exceeded_bound"]
    return {
        "planned": 18,
        "recorded": len(rows),
        "outcomes": dict(Counter(r["outcome"] for r in rows)),
        "false_pass_denominator": len(defects),
        "false_pass_count": {
            mode: {
                version: sum(r[mode][version]["verdict"] == "Pass" for r in defects)
                for version in ("before", "after")
            }
            for mode in ("original", "legacy")
        },
    }


if __name__ == "__main__":
    source = Path(sys.argv[1])
    judges, hashes = paired_judges()
    rows = [
        assess(json.loads(path.read_text()), judges)
        for path in sorted(source.glob("recovery-*/run-*.json"))
    ]
    identifiers = [(row["stack"], row["delay_seconds"], row["repeat"]) for row in rows]
    if not rows or len(identifiers) != len(set(identifiers)):
        raise SystemExit("No experiment rows or duplicate matrix samples")
    output = {
        "base_judge_commit": BASE,
        "judge_source_hashes": hashes,
        "startup_allowance_seconds": get_settings().chaos_recovery_startup_allowance_seconds,
        "schema_transform": "Rename chaos_observation.target_configuration to workload",
        "summary": summarize(rows),
        "cases": rows,
    }
    Path(sys.argv[2]).write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output["summary"], indent=2))
