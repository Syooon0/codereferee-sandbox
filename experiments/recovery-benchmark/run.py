"""Submit three pinned Pod-delete requests against a temporary kind sandbox."""

import hashlib
import json
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

REPOSITORIES = {
    "quickbyte": ("phdcoco/QuickByte_Demo", "main", "d1c5c5edd86791bcec3ccbf93abde42d6778c3c3"),
    "fastapi": (
        "CodeReferee-Team/codereferee-chaos-demo", "healthy-fastapi",
        "0cff43ba266821400a2b55f46e8857db768acc02",
    ),
    "express": (
        "render-examples/express-hello-world", "main",
        "039c34770852fb07cef7f9f0f8534c5de408b207",
    ),
}
BASE_URL = "http://127.0.0.1:8100"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True)


def make_patch(repo, stack, delay):
    if stack == "quickbyte":
        dockerfile = repo / "Dockerfile"
        original = dockerfile.read_text()
        upstream_entrypoint = 'ENTRYPOINT ["java", "-jar", "/app/app.jar"]'
        if original.count(upstream_entrypoint) != 1:
            raise ValueError("QuickByte entrypoint did not match the pinned source")
        startup = f"sleep {delay}; exec java -jar /app/app.jar"
        dockerfile.write_text(original.replace(upstream_entrypoint, "ENTRYPOINT " + json.dumps(
            ["/bin/sh", "-c", startup]
        )))
    else:
        if stack == "fastapi":
            base = "FROM python:3.11-slim\nWORKDIR /app\nCOPY requirements.txt .\nRUN pip install --no-cache-dir -r requirements.txt\nCOPY app.py ."
            command = ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
            port, endpoint = 8000, "/health"
        else:
            package_path = repo / "package.json"
            package = json.loads(package_path.read_text())
            package["packageManager"] = "npm@10.9.2"
            package_path.write_text(json.dumps(package, indent=2) + "\n")
            base = "FROM node:22-bookworm-slim\nWORKDIR /app\nCOPY package.json yarn.lock ./\nRUN npm install --omit=dev\nCOPY app.js ."
            command = ["node", "app.js"]
            port, endpoint = 3001, "/"
        startup = f"sleep {delay}; exec {shlex.join(command)}"
        (repo / "Dockerfile").write_text(
            base + f"\nEXPOSE {port}\nENTRYPOINT " + json.dumps(["/bin/sh", "-c", startup]) + "\n"
        )
        config = repo / ".codereferee" / "validation.yaml"
        config.parent.mkdir(exist_ok=True)
        config.write_text(
            f"version: 1\nservice:\n  dockerfile: Dockerfile\n  buildContext: .\n"
            f"  port: {port}\n  healthPath: {endpoint}\n  replicas: 1\n"
        )
    git(repo, "add", "--intent-to-add", "--", "Dockerfile")
    if stack != "quickbyte":
        git(repo, "add", "--intent-to-add", "--", ".codereferee/validation.yaml")
    return git(repo, "diff", "--", "Dockerfile", ".codereferee/validation.yaml", "package.json")


def wait_for_health():
    for _ in range(40):
        try:
            with urlopen(BASE_URL + "/health", timeout=2) as response:
                if json.load(response).get("status") == "ok":
                    return
        except (OSError, ValueError):
            time.sleep(1)
    raise RuntimeError("Sandbox health check failed")


def evidence_from_response(raw):
    result = json.loads(raw)
    observation = result.get("chaos_observation", result.get("chaosObservation", {}))
    source = result.get("source") or {}
    return {
        "response_sha256": hashlib.sha256(raw).hexdigest(),
        "http_evidence_only": {
            key: result[key] for key in (
                "commitSha", "schemaVersion", "observationStatus", "exitCode", "timedOut",
                "durationMillis", "infraError", "chaosMode", "probeTransport", "serviceCheckAttempted",
            ) if key in result
        } | {
            "chaos_observation": {
                key: observation[key] for key in (
                    "type", "kill_method", "recovered", "started_at", "recovered_at", "recovery_seconds",
                    "recovery_measurement", "target_configuration", "workload", "target_pod_uid",
                    "replacement_pod_uid", "abort_condition", "experiment_duration_seconds",
                ) if key in observation
            } if isinstance(observation, dict) else {},
            "baseline": result.get("baseline", {}),
            "metrics": result.get("metrics", {}),
            "source": {
                key: source[key] for key in (
                    "real_execution_observed", "http_observation_available",
                    "chaos_injected", "aborted", "execution_cleanup",
                ) if key in source
            },
        },
        "failed_step": (result.get("sandboxReport") or {}).get("failed_step", result.get("stoppedAt")),
    }


def run_trials(stack, delay, target, fixture_patch, prefix):
    owner_repo, branch, commit = target
    url = f"https://github.com/{owner_repo}.git"
    evidence = Path("evidence")
    evidence.mkdir(exist_ok=True)
    wait_for_health()
    with tempfile.TemporaryDirectory() as directory:
        repo = Path(directory)
        git(repo, "init", "-q")
        git(repo, "fetch", "-q", "--depth", "1", url, commit)
        git(repo, "checkout", "-q", "--detach", commit)
        patch = fixture_patch(repo, stack, delay)
        (evidence / "fixture.patch").write_text(patch)
    for repeat in range(1, 4):
        request = {
            "repositoryUrl": url,
            "branch": branch,
            "commitSha": commit,
            "requestId": f"{prefix}-{stack}-{delay}s-{repeat}",
            "chaosMode": "litmus_pod_delete",
            "deploymentProfile": "quickbyte-demo" if stack == "quickbyte" else None,
            "patchDiff": patch,
            "deadlineSeconds": 950,
        }
        row = {"stack": stack, "delay_seconds": delay, "repeat": repeat, "request": request}
        try:
            with urlopen(Request(
                BASE_URL + "/repositories/validate",
                data=json.dumps(request).encode(),
                headers={"Content-Type": "application/json"},
            ), timeout=990) as response:
                row.update(evidence_from_response(response.read()))
        except HTTPError as error:
            row["http_error"] = error.code
        except (URLError, TimeoutError, ValueError) as error:
            row["transport_error"] = type(error).__name__
        (evidence / f"run-{repeat}.json").write_text(json.dumps(row, indent=2) + "\n")
        observed = row.get("http_evidence_only", {})
        print(repeat, observed.get("observationStatus"), observed.get("infraError"),
              row.get("failed_step"), observed.get("chaos_observation", {}).get("recovery_seconds"), flush=True)


if __name__ == "__main__":
    stack, delay = sys.argv[1:]
    run_trials(stack, int(delay), REPOSITORIES[stack], make_patch, "benchmark")
