import copy
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from helpers import FakeRuntime, outcome
from typer.testing import CliRunner

import dependencywitness.experiment as experiment_module
from dependencywitness.cli import app
from dependencywitness.contracts import (
    check_historical_references,
    validate_investigation,
)
from dependencywitness.experiment import (
    ExperimentError,
    PlanError,
    build_plan,
    redact_text,
    run_plan,
    validate_commands,
    validate_limits,
    validate_plan,
)
from dependencywitness.isolation import IsolationError, _Capture

SCHEMA = Path(__file__).resolve().parents[2] / "packages/contracts/schemas/investigation-v1.json"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init")
    git(repo, "config", "user.email", "fixture@example.invalid")
    git(repo, "config", "user.name", "Fixture")
    (repo / "package.json").write_text(
        json.dumps({"name": "fixture", "version": "1.0.0", "dependencies": {"demo-dep": "^1.0.0"}}),
        encoding="utf-8",
    )
    (repo / "probe.js").write_text("console.log('fixture');\n", encoding="utf-8")
    git(repo, "add", "package.json", "probe.js")
    git(repo, "commit", "-m", "fixture")
    return repo


def limits(**overrides):
    value = {
        "cpus": 2.0,
        "memoryMb": 2048,
        "pidsLimit": 256,
        "commandTimeoutSeconds": 300,
        "workspaceMaxBytes": 128 * 1024 * 1024,
        "maxOutputBytes": 8192,
        "concurrency": 1,
        "lifecycleScripts": "disabled",
    }
    value.update(overrides)
    return value


def commands(phase: str = "test"):
    return [{"id": "probe", "phase": phase, "argv": ["npm", "test"]}]


def make_plan(tmp_path: Path, runtime: FakeRuntime, **overrides):
    repository = overrides.pop("repository", None) or make_repo(tmp_path)
    command_list = overrides.pop("commands", None) or commands()
    limit_values = overrides.pop("limits", None) or limits()
    return build_plan(
        repository, "demo-dep", "1.0.0", "2.0.0", command_list, limit_values,
        "node:22-test", runtime=runtime, **overrides,
    )


def execute(plan, runtime: FakeRuntime, approval: str | None = None, **kwargs):
    data = run_plan(
        plan, plan["planDigest"] if approval is None else approval,
        runtime=runtime, **kwargs,
    )
    validate_investigation(data, json.loads(SCHEMA.read_text(encoding="utf-8")))
    assert check_historical_references(data) == []
    return data


def test_plan_requires_verified_isolation(tmp_path):
    repository = make_repo(tmp_path)
    runtime = FakeRuntime(
        preflight_failure=IsolationError("isolation_runtime_unavailable")
    )
    with pytest.raises(IsolationError):
        build_plan(
            repository, "demo-dep", "1.0.0", "2.0.0", commands(), limits(),
            "node:22-test", runtime=runtime,
        )
    runtime = FakeRuntime(report_overrides={"uid": 0})
    with pytest.raises(IsolationError, match="non_root_user"):
        build_plan(
            repository, "demo-dep", "1.0.0", "2.0.0", commands(), limits(),
            "node:22-test", runtime=runtime,
        )


def test_plan_approval_is_specific_and_tamper_evident(tmp_path):
    runtime = FakeRuntime()
    plan = make_plan(tmp_path, runtime)
    runtime.specs.clear()
    runtime.preflight_calls = 0
    with pytest.raises(PlanError, match="Explicit approval"):
        run_plan(plan, None, runtime=runtime)
    with pytest.raises(PlanError, match="does not match"):
        run_plan(plan, "0" * 64, runtime=runtime)
    tampered = copy.deepcopy(plan)
    tampered["commands"][0]["argv"].append("--watch")
    with pytest.raises(PlanError, match="integrity"):
        run_plan(tampered, plan["planDigest"], runtime=runtime)
    tampered = copy.deepcopy(plan)
    tampered["limits"]["memoryMb"] = 4096
    with pytest.raises(PlanError, match="integrity"):
        run_plan(tampered, plan["planDigest"], runtime=runtime)
    assert runtime.specs == []
    assert runtime.preflight_calls == 0


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p.pop("commands"),
        lambda p: p.update(extra="unexpected"),
        lambda p: p.update(baselineVersion="^1.0.0"),
        lambda p: p.update(baselineVersion=p["candidateVersion"]),
        lambda p: p["commands"][0].update(argv=["npm\nmalicious"]),
        lambda p: p["commands"][0].update(phase="shell"),
        lambda p: p["limits"].update(memoryMb=999999),
        lambda p: p["limits"].update(lifecycleScripts="maybe"),
        lambda p: p["isolation"].update(imageDigest="bad"),
        lambda p: p["isolation"].update(network="bridge"),
        lambda p: p["repository"].update(revision="HEAD"),
        lambda p: p.update(planDigest="bad"),
    ],
)
def test_plan_validation_rejects_malformed_inputs(tmp_path, mutate):
    plan = make_plan(tmp_path, FakeRuntime())
    broken = copy.deepcopy(plan)
    mutate(broken)
    with pytest.raises(PlanError):
        validate_plan(broken)


def test_command_and_limit_validation():
    with pytest.raises(PlanError):
        validate_commands([])
    with pytest.raises(PlanError):
        validate_commands([{"id": "x", "phase": "test", "argv": ["node", "a\x00b"]}])
    with pytest.raises(PlanError):
        validate_commands([
            {"id": "x", "phase": "test", "argv": ["true"]},
            {"id": "x", "phase": "build", "argv": ["true"]},
        ])
    with pytest.raises(PlanError):
        validate_commands([{"id": "x", "phase": "test", "argv": ["true"], "shell": True}])
    with pytest.raises(PlanError):
        validate_limits({"cpus": 2})
    with pytest.raises(PlanError):
        validate_limits(limits(cpus=99))
    with pytest.raises(PlanError):
        validate_limits(limits(concurrency=2))


def test_successful_experiment_uses_separate_cleaned_workspaces(tmp_path):
    runtime = FakeRuntime([outcome(), outcome(), outcome(), outcome()])
    repository = make_repo(tmp_path)
    plan = make_plan(
        tmp_path, runtime, repository=repository,
        commands=[
            {"id": "build", "phase": "build", "argv": ["npm", "run", "build"]},
            {"id": "probe", "phase": "test", "argv": ["npm", "test"]},
        ],
    )
    original = (repository / "package.json").read_bytes()
    data = execute(plan, runtime)
    experiment = data["experiments"][0]
    assert data["findings"][0]["status"] == "verified_compatible"
    assert experiment["baseline"]["status"] == "passed"
    assert experiment["modified"]["status"] == "passed"
    assert experiment["baseline"]["dependencyVersion"] == "1.0.0"
    assert experiment["modified"]["dependencyVersion"] == "2.0.0"
    assert experiment["baseline"]["outcome"] == "passed"
    assert experiment["modified"]["outcome"] == "passed"
    assert experiment["baseline"]["cleanup"] == {
        "workspace": "verified_absent", "container": "verified_absent", "failures": [],
    }
    assert experiment["modified"]["cleanup"]["workspace"] == "verified_absent"
    specs = runtime.experiment_specs
    assert len(specs) == 4
    baseline_workspaces = {spec.workspace for spec in specs[:2]}
    candidate_workspaces = {spec.workspace for spec in specs[2:]}
    assert len(baseline_workspaces) == len(candidate_workspaces) == 1
    assert baseline_workspaces != candidate_workspaces
    baseline_spec, candidate_spec = specs[0], specs[2]
    assert baseline_spec.workspace.parent == candidate_spec.workspace.parent
    assert repository not in baseline_spec.workspace.parents
    assert not baseline_spec.workspace.exists()
    assert not candidate_spec.workspace.exists()
    assert baseline_spec.env == candidate_spec.env
    assert baseline_spec.env["npm_config_ignore_scripts"] == "true"
    assert baseline_spec.argv == ("npm", "run", "build")
    assert baseline_spec.cpus == candidate_spec.cpus == 2.0
    assert baseline_spec.memory_mb == candidate_spec.memory_mb == 2048
    assert baseline_spec.pids_limit == candidate_spec.pids_limit == 256
    assert baseline_spec.timeout_seconds == candidate_spec.timeout_seconds == 300
    assert baseline_spec.image_digest == candidate_spec.image_digest == runtime.digest
    assert baseline_spec.user == candidate_spec.user == "65532:65532"
    assert (repository / "package.json").read_bytes() == original
    assert git(repository, "status", "--porcelain") == ""
    serialized = json.dumps(data)
    assert str(repository) not in serialized
    assert str(baseline_spec.workspace) not in serialized
    for role in ("baseline", "modified"):
        for result in experiment[role]["commandResults"]:
            assert result["status"] == "exited"
            assert result["exitCode"] == 0
            assert result["containerCleanup"] == "verified_absent"


def test_failed_baseline_stops_candidate_and_is_inconclusive(tmp_path):
    runtime = FakeRuntime([outcome("exited", 1, stderr=b"fixture failure")])
    plan = make_plan(tmp_path, runtime)
    data = execute(plan, runtime)
    experiment, finding = data["experiments"][0], data["findings"][0]
    assert experiment["baseline"]["status"] == "failed"
    assert experiment["baseline"]["outcome"] == "failed"
    assert experiment["modified"]["status"] == "not_run"
    assert experiment["modified"]["outcome"] == "unavailable"
    assert experiment["modified"]["commandResults"] == []
    assert finding["status"] == "inconclusive"
    assert finding["status"] not in ("verified_incompatible", "tests_failed")
    assert len(runtime.experiment_specs) == 1
    assert any("Baseline experiment failed" in item for item in finding["limitations"])
    assert experiment["baseline"]["cleanup"]["workspace"] == "verified_absent"
    assert experiment["modified"]["cleanup"]["workspace"] == "verified_absent"


@pytest.mark.parametrize(
    ("phase", "expected"),
    [
        ("install", "installation_failed"),
        ("build", "build_failed"),
        ("test", "tests_failed"),
        ("compatibility", "verified_incompatible"),
    ],
)
def test_candidate_failure_classification(tmp_path, phase, expected):
    runtime = FakeRuntime([outcome(), outcome("exited", 2, stderr=b"candidate failed")])
    plan = make_plan(tmp_path, runtime, commands=commands(phase))
    data = execute(plan, runtime)
    experiment, finding = data["experiments"][0], data["findings"][0]
    assert experiment["baseline"]["status"] == "passed"
    assert experiment["modified"]["status"] == "failed"
    assert experiment["modified"]["outcome"] == "failed"
    assert experiment["modified"]["commandResults"][0]["exitCode"] == 2
    assert finding["status"] == expected
    assert finding["method"] == "local_experiment"
    assert finding["experimentId"] == experiment["id"]
    assert experiment["baseline"]["evidenceId"] in finding["evidenceIds"]
    assert experiment["modified"]["evidenceId"] in finding["evidenceIds"]
    assert len(runtime.experiment_specs) == 2


@pytest.mark.parametrize(
    ("outcomes", "baseline_status", "modified_status"),
    [
        ([outcome(), outcome("timed_out", None)], "passed", "timed_out"),
        ([outcome("cancelled", None)], "cancelled", "not_run"),
        ([outcome(), outcome("cancelled", None)], "passed", "cancelled"),
        ([outcome("infrastructure_failed", None)], "infrastructure_failed", "not_run"),
    ],
)
def test_timeout_cancellation_and_infrastructure_are_inconclusive(
    tmp_path, outcomes, baseline_status, modified_status
):
    runtime = FakeRuntime(outcomes)
    plan = make_plan(tmp_path, runtime)
    data = execute(plan, runtime)
    experiment, finding = data["experiments"][0], data["findings"][0]
    assert experiment["baseline"]["status"] == baseline_status
    assert experiment["modified"]["status"] == modified_status
    assert finding["status"] == "inconclusive"
    assert experiment["baseline"]["cleanup"]["workspace"] in ("verified_absent", "not_created")
    assert experiment["modified"]["cleanup"]["workspace"] in ("verified_absent", "not_created")
    for spec in runtime.experiment_specs:
        assert not spec.workspace.exists()
    if modified_status == "timed_out":
        result = experiment["modified"]["commandResults"][-1]
        assert result["timedOut"] is True
        assert result["exitCode"] is None
    if modified_status == "cancelled":
        result = experiment["modified"]["commandResults"][-1]
        assert result["cancelled"] is True


def test_container_cleanup_failure_is_recorded_and_inconclusive(tmp_path):
    runtime = FakeRuntime([
        outcome(),
        outcome(container_cleanup="cleanup_failed", cleanup_failures=("container_remove_failed",)),
    ])
    plan = make_plan(tmp_path, runtime)
    data = execute(plan, runtime)
    experiment, finding = data["experiments"][0], data["findings"][0]
    assert experiment["modified"]["status"] == "passed"
    assert experiment["modified"]["cleanup"]["container"] == "cleanup_failed"
    assert "container_remove_failed" in experiment["modified"]["cleanup"]["failures"]
    assert finding["status"] == "inconclusive"
    assert any("cleanup could not be verified" in item.lower() for item in finding["limitations"])


def test_workspace_cleanup_failure_is_recorded_and_inconclusive(tmp_path, monkeypatch):
    runtime = FakeRuntime([outcome(), outcome()])
    plan = make_plan(tmp_path, runtime)
    original_rmtree = shutil.rmtree
    created: list[Path] = []
    original_mkdtemp = experiment_module.tempfile.mkdtemp

    def capture_mkdtemp(*args, **kwargs):
        path = Path(original_mkdtemp(*args, **kwargs))
        if path.name.startswith("dependencywitness-experiment-"):
            created.append(path)
        return str(path)

    def failing_rmtree(path, *args, **kwargs):
        if Path(path).name.startswith("dependencywitness-experiment-"):
            raise OSError("simulated cleanup failure")
        return original_rmtree(path, *args, **kwargs)

    monkeypatch.setattr(experiment_module.tempfile, "mkdtemp", capture_mkdtemp)
    monkeypatch.setattr(experiment_module.shutil, "rmtree", failing_rmtree)
    data = execute(plan, runtime)
    monkeypatch.setattr(experiment_module.shutil, "rmtree", original_rmtree)
    try:
        experiment, finding = data["experiments"][0], data["findings"][0]
        assert experiment["baseline"]["cleanup"]["workspace"] == "cleanup_failed"
        assert experiment["modified"]["cleanup"]["workspace"] == "cleanup_failed"
        assert "workspace_remove_failed" in experiment["baseline"]["cleanup"]["failures"]
        assert finding["status"] == "inconclusive"
        assert any("cleanup could not be verified" in item.lower() for item in finding["limitations"])
    finally:
        for path in created:
            if path.exists():
                original_rmtree(path, ignore_errors=True)


def test_partial_initialization_failure_cleans_resources(tmp_path, monkeypatch):
    runtime = FakeRuntime([outcome(), outcome()])
    plan = make_plan(tmp_path, runtime)
    original_extract = experiment_module._extract_archive
    calls = {"count": 0}
    created: list[Path] = []
    original_mkdtemp = experiment_module.tempfile.mkdtemp

    def capture_mkdtemp(*args, **kwargs):
        path = Path(original_mkdtemp(*args, **kwargs))
        if path.name.startswith("dependencywitness-experiment-"):
            created.append(path)
        return str(path)

    def failing_extract(archive, workspace, max_bytes):
        calls["count"] += 1
        if calls["count"] == 2:
            raise ExperimentError("Simulated extraction failure.")
        return original_extract(archive, workspace, max_bytes)

    monkeypatch.setattr(experiment_module.tempfile, "mkdtemp", capture_mkdtemp)
    monkeypatch.setattr(experiment_module, "_extract_archive", failing_extract)
    data = execute(plan, runtime)
    experiment, finding = data["experiments"][0], data["findings"][0]
    assert experiment["baseline"]["status"] == "infrastructure_failed"
    assert experiment["modified"]["status"] == "not_run"
    assert experiment["baseline"]["commandResults"] == []
    assert experiment["modified"]["commandResults"] == []
    assert experiment["baseline"]["cleanup"]["workspace"] == "verified_absent"
    assert experiment["modified"]["cleanup"]["workspace"] == "verified_absent"
    assert finding["status"] == "inconclusive"
    assert created and not created[0].exists()
    assert runtime.experiment_specs == []
    assert any("Workspace initialization failed" in item for item in finding["limitations"])


def test_unexpected_runtime_exception_fails_closed(tmp_path):
    def explode(_spec):
        raise RuntimeError("simulated driver crash")

    runtime = FakeRuntime([explode])
    plan = make_plan(tmp_path, runtime)
    data = execute(plan, runtime)
    experiment, finding = data["experiments"][0], data["findings"][0]
    assert experiment["baseline"]["status"] == "infrastructure_failed"
    assert experiment["baseline"]["outcome"] == "unavailable"
    assert experiment["baseline"]["cleanup"]["container"] == "cleanup_failed"
    assert "container_presence_unverified" in experiment["baseline"]["cleanup"]["failures"]
    assert experiment["modified"]["status"] == "not_run"
    assert finding["status"] == "inconclusive"


def test_output_is_bounded_redacted_and_host_environment_is_not_forwarded(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("DW_TEST_HOST_SECRET", "host-secret-value-12345")
    secrets_to_hide = [
        "https://alice:supersecret@example.invalid/path",
        "npm_ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ012345",
        "-----BEGIN PRIVATE KEY-----\nMIIBBBBBBBBBBBB\n-----END PRIVATE KEY-----",
        "token=sekretvalue",
        "Bearer abcdefghijklmnop",
    ]
    captured_paths: list[str] = []

    def noisy(spec):
        captured_paths.append(str(spec.workspace))
        payload = (
            " ".join(secrets_to_hide) + " " + str(spec.workspace) + " " + "x" * 2048
        ).encode()
        return outcome(stdout=payload, stdout_truncated=True)

    runtime = FakeRuntime([noisy, outcome()])
    plan = make_plan(tmp_path, runtime, limits=limits(maxOutputBytes=1024))
    data = execute(plan, runtime)
    serialized = json.dumps(data)
    for fragment in (
        "alice",
        "npm_ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ012345",
        "MIIBBBBBBBBBBBB",
        "-----BEGIN PRIVATE KEY-----",
    ):
        assert fragment not in serialized
    assert "supersecret" not in serialized
    assert "sekretvalue" not in serialized
    assert "host-secret-value-12345" not in serialized
    assert str(tmp_path) not in serialized
    assert captured_paths and captured_paths[0] not in serialized
    assert "[REDACTED]" in serialized
    assert "[LOCAL_PATH]" in serialized
    result = data["experiments"][0]["baseline"]["commandResults"][0]
    assert result["stdoutTruncated"] is True
    assert result["stdout"].endswith("[output truncated]")
    for spec in runtime.experiment_specs:
        assert "DW_TEST_HOST_SECRET" not in spec.env
        assert "host-secret-value-12345" not in " ".join(spec.env.values())


def test_capture_and_output_helpers_bound_data():
    capture = _Capture(16)
    capture.feed(b"a" * 100)
    data, truncated = capture.result()
    assert data == b"a" * 16
    assert truncated is True
    assert redact_text("password=hunter2") == "password=[REDACTED]"
    text, flag = experiment_module._safe_output(b"y" * 100000, True, ())
    assert flag is True
    assert text.endswith("[output truncated]")
    assert len(text) < 100000


def test_artifact_reference_and_classification_validation(tmp_path):
    runtime = FakeRuntime([outcome(), outcome()])
    plan = make_plan(tmp_path, runtime)
    data = execute(plan, runtime)
    broken = copy.deepcopy(data)
    broken["experiments"][0]["baseline"]["evidenceId"] = "missing"
    assert "Unknown experiment evidence: missing" in check_historical_references(broken)
    broken = copy.deepcopy(data)
    broken["findings"][0]["experimentId"] = "missing"
    assert "Invalid verified experiment: " + broken["findings"][0]["id"] in check_historical_references(broken)
    broken = copy.deepcopy(data)
    broken["findings"][0]["status"] = "verified_incompatible"
    assert "Invalid verified experiment: " + broken["findings"][0]["id"] in check_historical_references(broken)
    broken = copy.deepcopy(data)
    broken["experiments"][0]["baseline"]["status"] = "failed"
    errors = check_historical_references(broken)
    assert any("Invalid experiment run status" in item for item in errors)
    broken = copy.deepcopy(data)
    broken["experiments"][0]["baseline"]["commandResults"][0]["exitCode"] = 7
    assert any("Invalid experiment command results" in item for item in check_historical_references(broken))
    broken = copy.deepcopy(data)
    del broken["experiments"][0]["limits"]
    assert any("Incomplete experiment record" in item for item in check_historical_references(broken))
    broken = copy.deepcopy(data)
    broken["experiments"][0]["baseline"]["outcome"] = "passed"
    broken["experiments"][0]["baseline"]["status"] = "timed_out"
    assert any("Invalid experiment run status" in item for item in check_historical_references(broken))


def test_cli_plan_run_and_refusals(tmp_path, monkeypatch):
    runtime = FakeRuntime([outcome(), outcome()])
    monkeypatch.setattr(experiment_module, "find_runtime", lambda preferred="auto": runtime)
    repository = make_repo(tmp_path)
    commands_file = tmp_path / "commands.json"
    commands_file.write_text(json.dumps(commands()), encoding="utf-8")
    plan_file = tmp_path / "plan.json"
    runner = CliRunner()
    plan_args = [
        "experiment", "plan", str(repository), "demo-dep",
        "--baseline-version", "1.0.0", "--candidate-version", "2.0.0",
        "--commands", str(commands_file), "--image", "node:22-test",
        "--output", str(plan_file),
    ]
    result = runner.invoke(app, plan_args)
    assert result.exit_code == 0, result.output
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    assert plan["planDigest"] in result.output
    output = tmp_path / "experiment.json"
    run_args = [
        "experiment", "run", str(plan_file), "--output", str(output),
        "--schema", str(SCHEMA), "--approve", plan["planDigest"],
    ]
    result = runner.invoke(app, run_args)
    assert result.exit_code == 0, result.output
    assert "verified_compatible" in result.output
    data = json.loads(output.read_text(encoding="utf-8"))
    validate_investigation(data, json.loads(SCHEMA.read_text(encoding="utf-8")))
    assert check_historical_references(data) == []
    original = output.read_bytes()
    assert runner.invoke(app, run_args).exit_code == 1
    assert output.read_bytes() == original
    missing_approval = tmp_path / "no-approval.json"
    result = runner.invoke(app, [
        "experiment", "run", str(plan_file), "--output", str(missing_approval),
        "--schema", str(SCHEMA),
    ])
    assert result.exit_code == 1
    assert not missing_approval.exists()
    tampered = copy.deepcopy(plan)
    tampered["limits"]["memoryMb"] = 4096
    plan_file.write_text(json.dumps(tampered), encoding="utf-8")
    tampered_output = tmp_path / "tampered.json"
    result = runner.invoke(app, [
        "experiment", "run", str(plan_file), "--output", str(tampered_output),
        "--schema", str(SCHEMA), "--approve", plan["planDigest"],
    ])
    assert result.exit_code == 1
    assert not tampered_output.exists()
    existing_plan = tmp_path / "existing-plan.json"
    existing_plan.write_text("{}", encoding="utf-8")
    assert runner.invoke(app, [*plan_args, "--output", str(existing_plan)]).exit_code != 0


def test_cli_plan_refuses_when_runtime_missing(tmp_path, monkeypatch):
    def missing(preferred="auto"):
        raise IsolationError("isolation_runtime_unavailable")

    monkeypatch.setattr(experiment_module, "find_runtime", missing)
    repository = make_repo(tmp_path)
    commands_file = tmp_path / "commands.json"
    commands_file.write_text(json.dumps(commands()), encoding="utf-8")
    output = tmp_path / "plan.json"
    result = CliRunner().invoke(app, [
        "experiment", "plan", str(repository), "demo-dep",
        "--baseline-version", "1.0.0", "--candidate-version", "2.0.0",
        "--commands", str(commands_file), "--image", "node:22-test",
        "--output", str(output),
    ])
    assert result.exit_code == 1
    assert "runtime_unavailable" in result.output
    assert not output.exists()


def test_status_reports_experiment_gate():
    result = CliRunner().invoke(app, ["status"])
    assert result.exit_code == 0
    assert "Local Git history analysis available" in result.stdout
    assert "verified container isolation preflight" in result.stdout
