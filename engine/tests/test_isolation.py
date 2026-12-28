import tempfile
from pathlib import Path

import pytest
from helpers import FakeRuntime

from dependencywitness.isolation import (
    CliRuntime,
    IsolationError,
    find_runtime,
    preflight,
)


def test_preflight_accepts_verified_canary_and_cleans_probe(monkeypatch):
    runtime = FakeRuntime()
    created: list[Path] = []
    original = tempfile.mkdtemp

    def capture(*args, **kwargs):
        path = original(*args, **kwargs)
        created.append(Path(path))
        return path

    monkeypatch.setattr(
        "dependencywitness.isolation.tempfile.mkdtemp", lambda *a, **k: capture(*a, **k)
    )
    report = preflight(runtime, "node:test", cpus=2.0, memory_mb=2048, pids_limit=256)
    assert report.descriptor == {
        "profile": "strict-v1",
        "runtime": "docker",
        "runtimeVersion": "fake-1.0",
        "image": "node:test",
        "imageDigest": runtime.digest,
        "user": "65532:65532",
        "network": "none",
        "readOnlyRootfs": True,
        "capabilities": "none",
        "noNewPrivileges": True,
    }
    assert "timeout_enforcement" in report.checks
    assert "workspace_cleanup" in report.checks
    assert runtime.preflight_calls == 1
    assert len(runtime.specs) == 2
    assert not created[0].exists()


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"uid": 0}, "non_root_user"),
        ({"capEff": "ffffffffffffffff"}, "capabilities_dropped"),
        ({"noNewPrivs": "0"}, "no_new_privileges"),
        ({"rootWritable": True}, "read_only_rootfs"),
        ({"loopbackOnly": False}, "network_none"),
        ({"interfaces": ["lo", "eth0"]}, "network_none"),
        ({"workspaceWrite": False}, "workspace_ownership"),
        ({"tmpWritable": False}, "tmp_writable"),
        ({"envKeys": ["PATH", "AWS_SECRET_ACCESS_KEY"]}, "environment_isolation"),
        ({"dockerSocketAbsent": False}, "no_docker_socket"),
        ({"memoryMax": str(1024 * 1024)}, "memory_limit"),
        ({"memorySwapMax": "max"}, "memory_limit"),
        ({"cpuMax": "max 100000"}, "cpu_limit"),
        ({"cpuMax": "100000 100000"}, "cpu_limit"),
        ({"pidsMax": "10"}, "pids_limit"),
    ],
)
def test_preflight_rejects_unverified_requirements(overrides, expected):
    runtime = FakeRuntime(report_overrides=overrides)
    with pytest.raises(IsolationError, match=expected):
        preflight(runtime, "node:test", cpus=2.0, memory_mb=2048, pids_limit=256)


def test_preflight_rejects_runtime_and_image_errors():
    runtime = FakeRuntime(
        preflight_failure=IsolationError("isolation_runtime_unavailable")
    )
    with pytest.raises(IsolationError, match="runtime_available"):
        preflight(runtime, "node:test", cpus=2.0, memory_mb=2048, pids_limit=256)
    runtime = FakeRuntime(
        preflight_failure=IsolationError("isolation_image_unavailable")
    )
    with pytest.raises(IsolationError, match="image_digest_resolved"):
        preflight(runtime, "node:test", cpus=2.0, memory_mb=2048, pids_limit=256)
    runtime = FakeRuntime(digest="not-a-digest")
    with pytest.raises(IsolationError, match="image_digest_resolved"):
        preflight(runtime, "node:test", cpus=2.0, memory_mb=2048, pids_limit=256)


def test_preflight_rejects_cleanup_and_timeout_failures():
    with pytest.raises(IsolationError, match="container_cleanup"):
        preflight(
            FakeRuntime(canary_cleanup="cleanup_failed"),
            "node:test", cpus=2.0, memory_mb=2048, pids_limit=256,
        )
    with pytest.raises(IsolationError, match="timeout_enforcement"):
        preflight(
            FakeRuntime(timeout_status="exited"),
            "node:test", cpus=2.0, memory_mb=2048, pids_limit=256,
        )
    with pytest.raises(IsolationError, match="container_cleanup"):
        preflight(
            FakeRuntime(timeout_cleanup="cleanup_failed"),
            "node:test", cpus=2.0, memory_mb=2048, pids_limit=256,
        )


def test_preflight_cleans_probe_when_canary_fails(monkeypatch):
    runtime = FakeRuntime(report_overrides={"uid": 0})
    created: list[Path] = []
    original = tempfile.mkdtemp

    def capture(*args, **kwargs):
        path = original(*args, **kwargs)
        created.append(Path(path))
        return path

    monkeypatch.setattr(
        "dependencywitness.isolation.tempfile.mkdtemp", lambda *a, **k: capture(*a, **k)
    )
    with pytest.raises(IsolationError):
        preflight(runtime, "node:test", cpus=2.0, memory_mb=2048, pids_limit=256)
    assert created and not created[0].exists()


def test_missing_runtime_refuses(monkeypatch):
    monkeypatch.setattr("dependencywitness.isolation.shutil.which", lambda name: None)
    with pytest.raises(IsolationError, match="runtime_unavailable"):
        find_runtime("auto")
    with pytest.raises(IsolationError, match="runtime_unsupported"):
        find_runtime("unsupported")
    with pytest.raises(IsolationError, match="runtime_unsupported"):
        CliRuntime("other", "other")


def test_cli_runtime_mount_flag_omits_invalid_rw_field(tmp_path):
    from dependencywitness.isolation import ContainerSpec, fixed_environment

    runtime = CliRuntime("docker", "docker")
    args = runtime._arguments(
        ContainerSpec(
            name="dw-mount-check",
            image="node:22-alpine",
            image_digest="sha256:" + "a" * 64,
            argv=("node", "-e", "0"),
            workspace=tmp_path,
            env=fixed_environment("disabled"),
            cpus=1.0,
            memory_mb=512,
            pids_limit=128,
            timeout_seconds=10,
            max_output_bytes=1024,
        )
    )
    mount_arg = args[args.index("--mount") + 1]
    assert mount_arg == f"type=bind,source={tmp_path},target=/workspace"
    assert ",rw" not in mount_arg
