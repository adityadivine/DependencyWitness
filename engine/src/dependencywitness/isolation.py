"""Fail-closed container isolation preflight and docker/podman CLI adapter.

The preflight runs a canary container with the exact isolation and resource
flags used for experiments. Existence of a container executable is never
treated as sufficient. Every requirement is verified by observing the canary.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

PROFILE = "strict-v1"
USER = "65532:65532"
IMAGE_DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
CONTAINER_NAME = re.compile(r"[a-z0-9][a-z0-9_.-]{0,62}")
SUPPORTED_RUNTIMES = ("docker", "podman")
CHECKS = (
    "runtime_available",
    "image_digest_resolved",
    "non_root_user",
    "capabilities_dropped",
    "no_new_privileges",
    "read_only_rootfs",
    "network_none",
    "workspace_ownership",
    "environment_isolation",
    "no_docker_socket",
    "memory_limit",
    "cpu_limit",
    "pids_limit",
    "timeout_enforcement",
    "container_cleanup",
    "workspace_cleanup",
)


class IsolationError(RuntimeError):
    """A safe error whose message is a machine-readable code, never a host path."""


@dataclass(frozen=True)
class Limits:
    cpus: float
    memory_mb: int
    pids_limit: int
    command_timeout_seconds: int
    workspace_max_bytes: int
    max_output_bytes: int
    concurrency: int = 1
    lifecycle_scripts: str = "disabled"


@dataclass(frozen=True)
class ContainerSpec:
    name: str
    image: str
    image_digest: str
    argv: tuple[str, ...]
    workspace: Path
    env: Mapping[str, str]
    cpus: float
    memory_mb: int
    pids_limit: int
    timeout_seconds: float
    max_output_bytes: int
    user: str = USER
    cancel_event: threading.Event | None = None


@dataclass(frozen=True)
class ContainerOutcome:
    status: str
    exit_code: int | None
    stdout: bytes
    stderr: bytes
    stdout_truncated: bool
    stderr_truncated: bool
    container_cleanup: str
    cleanup_failures: tuple[str, ...] = ()


@dataclass(frozen=True)
class PreflightResult:
    descriptor: dict
    checks: tuple[str, ...]


class ContainerRuntime(Protocol):
    name: str

    def version(self) -> str: ...

    def image_digest(self, image: str) -> str: ...

    def run(self, spec: ContainerSpec) -> ContainerOutcome: ...


def fixed_environment(lifecycle_scripts: str = "disabled") -> dict[str, str]:
    env = {
        "CI": "true",
        "NO_COLOR": "1",
        "HOME": "/tmp",
        "TMPDIR": "/tmp",
        "npm_config_cache": "/tmp/npm-cache",
        "npm_config_audit": "false",
        "npm_config_fund": "false",
        "npm_config_update_notifier": "false",
    }
    if lifecycle_scripts == "disabled":
        env["npm_config_ignore_scripts"] = "true"
    return env


class _Capture:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.data = bytearray()
        self.truncated = False
        self._lock = threading.Lock()

    def feed(self, chunk: bytes) -> None:
        with self._lock:
            room = self.limit - len(self.data)
            if room > 0:
                self.data.extend(chunk[:room])
            if len(chunk) > max(room, 0):
                self.truncated = True

    def drain(self, stream) -> None:
        try:
            while True:
                chunk = stream.read(8192)
                if not chunk:
                    break
                self.feed(chunk)
        except (OSError, ValueError):
            return
        finally:
            try:
                stream.close()
            except OSError:
                pass

    def result(self) -> tuple[bytes, bool]:
        with self._lock:
            return bytes(self.data), self.truncated


class CliRuntime:
    """Docker-compatible CLI runtime. All isolation flags are passed explicitly."""

    def __init__(self, name: str, executable: str) -> None:
        if name not in SUPPORTED_RUNTIMES:
            raise IsolationError("isolation_runtime_unsupported")
        self.name = name
        self.executable = executable

    def _control(self, args: list[str], timeout: float = 20) -> subprocess.CompletedProcess[str]:
        try:
            return subprocess.run(
                [self.executable, *args],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise IsolationError("isolation_runtime_unavailable") from exc

    def version(self) -> str:
        for args in (
            ["version", "--format", "{{.Server.Version}}"],
            ["version", "--format", "{{.Version}}"],
        ):
            result = self._control(args, timeout=20)
            value = result.stdout.strip().splitlines()
            if result.returncode == 0 and value:
                version = value[0].strip()
                if 1 <= len(version) <= 200:
                    return version
        raise IsolationError("isolation_runtime_unavailable")

    def image_digest(self, image: str) -> str:
        result = self._control(
            ["image", "inspect", "--format", "{{.Id}}", image], timeout=20
        )
        digest = result.stdout.strip()
        if result.returncode != 0 or not IMAGE_DIGEST.fullmatch(digest):
            raise IsolationError("isolation_image_unavailable")
        return digest

    def _container_state(self, name: str) -> str:
        try:
            result = subprocess.run(
                [self.executable, "container", "inspect", "--format", "{{.Id}}", name],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return "unknown"
        if result.returncode == 0:
            return "present"
        message = (result.stdout + " " + result.stderr).lower()
        if "no such" in message or "not found" in message:
            return "absent"
        return "unknown"

    def _ensure_absent(self, name: str) -> tuple[str, tuple[str, ...]]:
        for _ in range(6):
            state = self._container_state(name)
            if state == "absent":
                return "verified_absent", ()
            if state == "unknown":
                return "cleanup_failed", ("container_presence_unverified",)
            try:
                subprocess.run(
                    [self.executable, "rm", "-f", name],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=20,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
            time.sleep(0.1)
        return "cleanup_failed", ("container_remove_failed",)

    def _arguments(self, spec: ContainerSpec) -> list[str]:
        args = [
            self.executable,
            "run",
            "--rm",
            "--pull=never",
            "--name",
            spec.name,
            "--user",
            spec.user,
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            "--network=none",
            f"--cpus={spec.cpus:g}",
            f"--memory={spec.memory_mb}m",
            f"--memory-swap={spec.memory_mb}m",
            f"--pids-limit={spec.pids_limit}",
            "--ulimit=nofile=1024:1024",
            "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
            "--mount",
            f"type=bind,source={spec.workspace},target=/workspace,rw",
            "--workdir",
            "/workspace",
        ]
        for key, value in sorted(spec.env.items()):
            args.extend(["--env", f"{key}={value}"])
        args.extend(["--entrypoint", spec.argv[0], spec.image_digest, *spec.argv[1:]])
        return args

    def run(self, spec: ContainerSpec) -> ContainerOutcome:
        if not CONTAINER_NAME.fullmatch(spec.name):
            return ContainerOutcome(
                "infrastructure_failed", None, b"", b"", False, False, "not_created"
            )
        stdout = _Capture(spec.max_output_bytes)
        stderr = _Capture(spec.max_output_bytes)
        try:
            process = subprocess.Popen(
                self._arguments(spec),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=os.environ.copy(),
            )
        except OSError:
            return ContainerOutcome(
                "infrastructure_failed", None, b"", b"", False, False, "not_created"
            )
        threads = [
            threading.Thread(target=stdout.drain, args=(process.stdout,), daemon=True),
            threading.Thread(target=stderr.drain, args=(process.stderr,), daemon=True),
        ]
        for thread in threads:
            thread.start()
        status = "exited"
        deadline = time.monotonic() + spec.timeout_seconds
        while process.poll() is None:
            if spec.cancel_event is not None and spec.cancel_event.is_set():
                status = "cancelled"
                break
            if time.monotonic() >= deadline:
                status = "timed_out"
                break
            time.sleep(0.05)
        exit_code: int | None = None
        if status == "exited":
            exit_code = process.wait()
        else:
            cleanup, failures = self._ensure_absent(spec.name)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            for thread in threads:
                thread.join(timeout=5)
            out, out_truncated = stdout.result()
            err, err_truncated = stderr.result()
            return ContainerOutcome(
                status, None, out, err, out_truncated, err_truncated, cleanup, failures
            )
        for thread in threads:
            thread.join(timeout=5)
        cleanup, failures = self._ensure_absent(spec.name)
        out, out_truncated = stdout.result()
        err, err_truncated = stderr.result()
        effective = "exited"
        if exit_code in (125, 126, 127):
            effective = "infrastructure_failed"
        return ContainerOutcome(
            effective,
            exit_code,
            out,
            err,
            out_truncated,
            err_truncated,
            cleanup,
            failures,
        )


def find_runtime(preferred: str = "auto") -> CliRuntime:
    candidates = list(SUPPORTED_RUNTIMES) if preferred == "auto" else [preferred]
    if preferred not in (*SUPPORTED_RUNTIMES, "auto"):
        raise IsolationError("isolation_runtime_unsupported")
    for name in candidates:
        executable = shutil.which(name)
        if executable is None:
            continue
        runtime = CliRuntime(name, executable)
        try:
            runtime.version()
        except IsolationError:
            continue
        return runtime
    raise IsolationError("isolation_runtime_unavailable")


_CANARY_SCRIPT = r"""
const fs = require('fs');
const os = require('os');
const out = {};
const read = (p) => { try { return fs.readFileSync(p, 'utf8').trim(); } catch { return null; } };
out.probe = 'dependencywitness-preflight-v1';
out.uid = typeof process.getuid === 'function' ? process.getuid() : null;
out.capEff = (read('/proc/self/status') || '').match(/^CapEff:\s*([0-9a-f]+)/mi)?.[1] ?? null;
out.noNewPrivs = (read('/proc/self/status') || '').match(/^NoNewPrivs:\s*(\d+)/mi)?.[1] ?? null;
try { fs.writeFileSync('/.dw-root-probe', 'x'); out.rootWritable = true; } catch (e) { out.rootWritable = false; out.rootWriteCode = e && e.code ? e.code : 'unknown'; }
let tmpWritable = false;
try { const p = '/tmp/.dw-tmp-probe'; fs.writeFileSync(p, 'x'); fs.unlinkSync(p); tmpWritable = true; } catch {}
out.tmpWritable = tmpWritable;
let workspaceWrite = false;
try {
  fs.writeFileSync('/workspace/.dw-preflight-token', __TOKEN__);
  workspaceWrite = fs.readFileSync('/workspace/.dw-preflight-token', 'utf8') === __TOKEN__;
} catch (e) { out.workspaceError = e && e.code ? e.code : 'unknown'; }
out.workspaceWrite = workspaceWrite;
const interfaces = Object.keys(os.networkInterfaces());
out.interfaces = interfaces;
out.loopbackOnly = interfaces.length === 1 && interfaces[0] === 'lo';
out.dockerSocketAbsent = !fs.existsSync('/var/run/docker.sock') && !fs.existsSync('/run/docker.sock') && !fs.existsSync('/run/podman/podman.sock');
out.envKeys = Object.keys(process.env).sort();
out.memoryMax = read('/sys/fs/cgroup/memory.max') ?? read('/sys/fs/cgroup/memory/memory.limit_in_bytes');
out.memorySwapMax = read('/sys/fs/cgroup/memory.swap.max') ?? read('/sys/fs/cgroup/memory/memory.memsw.limit_in_bytes');
out.cpuMax = read('/sys/fs/cgroup/cpu.max') ?? [read('/sys/fs/cgroup/cpu/cpu.cfs_quota_us'), read('/sys/fs/cgroup/cpu/cpu.cfs_period_us')].join(' ');
out.pidsMax = read('/sys/fs/cgroup/pids.max') ?? read('/sys/fs/cgroup/pids/pids.max');
process.stdout.write(JSON.stringify(out) + '\n');
"""

_FORBIDDEN_ENV = (
    "token",
    "secret",
    "password",
    "passwd",
    "credential",
    "private",
    "apikey",
    "api_key",
    "auth",
    "cookie",
    "session",
    "proxy",
    "ssh",
    "aws",
    "docker",
    "github",
)


def _positive_int(value: object) -> int | None:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,20}", value):
        return int(value)
    return None


def _fail(check: str) -> IsolationError:
    return IsolationError(f"isolation_preflight_failed: {check}")


def preflight(
    runtime: ContainerRuntime,
    image: str,
    *,
    cpus: float,
    memory_mb: int,
    pids_limit: int,
    canary_timeout_seconds: int = 45,
    timeout_probe_seconds: int = 2,
) -> PreflightResult:
    """Verify isolation by running canaries; raise IsolationError on any doubt."""
    try:
        version = runtime.version()
    except IsolationError:
        raise _fail("runtime_available") from None
    if not isinstance(version, str) or not 1 <= len(version) <= 200:
        raise _fail("runtime_available")
    try:
        digest = runtime.image_digest(image)
    except IsolationError:
        raise _fail("image_digest_resolved") from None
    if not isinstance(digest, str) or not IMAGE_DIGEST.fullmatch(digest):
        raise _fail("image_digest_resolved")
    checks: list[str] = ["runtime_available", "image_digest_resolved"]
    probe_root = Path(tempfile.mkdtemp(prefix="dependencywitness-preflight-"))
    token = secrets.token_hex(16)
    script = _CANARY_SCRIPT.replace("__TOKEN__", json.dumps(token))
    env = fixed_environment("disabled")
    cleaned = False
    try:
        try:
            os.chmod(probe_root, 0o777)
        except OSError:
            pass
        name = "dw-preflight-" + secrets.token_hex(8)
        outcome = runtime.run(
            ContainerSpec(
                name=name,
                image=image,
                image_digest=digest,
                argv=("node", "-e", script),
                workspace=probe_root,
                env=env,
                cpus=cpus,
                memory_mb=memory_mb,
                pids_limit=pids_limit,
                timeout_seconds=canary_timeout_seconds,
                max_output_bytes=65536,
            )
        )
        if outcome.status != "exited" or outcome.exit_code != 0:
            raise _fail("runtime_available")
        if outcome.container_cleanup != "verified_absent":
            raise _fail("container_cleanup")
        try:
            report = json.loads(outcome.stdout.decode("utf-8", "replace").strip().splitlines()[-1])
        except (ValueError, IndexError):
            raise _fail("canary_report") from None
        if not isinstance(report, dict) or report.get("probe") != "dependencywitness-preflight-v1":
            raise _fail("canary_report")
        if report.get("uid") != 65532:
            raise _fail("non_root_user")
        checks.append("non_root_user")
        if report.get("capEff") is None or int(str(report["capEff"]), 16) != 0:
            raise _fail("capabilities_dropped")
        checks.append("capabilities_dropped")
        if str(report.get("noNewPrivs")) != "1":
            raise _fail("no_new_privileges")
        checks.append("no_new_privileges")
        if report.get("rootWritable") is not False:
            raise _fail("read_only_rootfs")
        checks.append("read_only_rootfs")
        if report.get("loopbackOnly") is not True or report.get("interfaces") != ["lo"]:
            raise _fail("network_none")
        checks.append("network_none")
        marker = probe_root / ".dw-preflight-token"
        try:
            written = marker.read_text(encoding="utf-8") if marker.is_file() else ""
        except OSError:
            written = ""
        if report.get("workspaceWrite") is not True or written != token:
            raise _fail("workspace_ownership")
        checks.append("workspace_ownership")
        if report.get("tmpWritable") is not True:
            raise _fail("tmp_writable")
        keys = report.get("envKeys")
        if not isinstance(keys, list) or len(keys) > 40:
            raise _fail("environment_isolation")
        for key in keys:
            if not isinstance(key, str) or any(word in key.lower() for word in _FORBIDDEN_ENV):
                raise _fail("environment_isolation")
        checks.append("environment_isolation")
        if report.get("dockerSocketAbsent") is not True:
            raise _fail("no_docker_socket")
        checks.append("no_docker_socket")
        memory = _positive_int(report.get("memoryMax"))
        if memory is None or abs(memory - memory_mb * 1024 * 1024) > 1024 * 1024:
            raise _fail("memory_limit")
        swap_raw = report.get("memorySwapMax")
        if swap_raw is not None:
            swap = _positive_int(swap_raw)
            if swap is None or swap > memory:
                raise _fail("memory_limit")
        checks.append("memory_limit")
        cpu_parts = str(report.get("cpuMax") or "").split()
        if len(cpu_parts) != 2:
            raise _fail("cpu_limit")
        quota = _positive_int(cpu_parts[0])
        period = _positive_int(cpu_parts[1])
        if quota is None or period is None or abs(quota / period - cpus) > 0.05:
            raise _fail("cpu_limit")
        checks.append("cpu_limit")
        pids = _positive_int(report.get("pidsMax"))
        if pids is None or pids != pids_limit:
            raise _fail("pids_limit")
        checks.append("pids_limit")
        timeout_outcome = runtime.run(
            ContainerSpec(
                name="dw-preflight-" + secrets.token_hex(8),
                image=image,
                image_digest=digest,
                argv=("node", "-e", "setInterval(() => {}, 1000);"),
                workspace=probe_root,
                env=env,
                cpus=cpus,
                memory_mb=memory_mb,
                pids_limit=pids_limit,
                timeout_seconds=timeout_probe_seconds,
                max_output_bytes=1024,
            )
        )
        if timeout_outcome.status != "timed_out":
            raise _fail("timeout_enforcement")
        if timeout_outcome.container_cleanup != "verified_absent":
            raise _fail("container_cleanup")
        checks.append("timeout_enforcement")
        checks.append("container_cleanup")
    finally:
        try:
            if probe_root.exists():
                shutil.rmtree(probe_root)
            cleaned = not probe_root.exists()
        except OSError:
            cleaned = False
    if not cleaned:
        raise _fail("workspace_cleanup")
    checks.append("workspace_cleanup")
    descriptor = {
        "profile": PROFILE,
        "runtime": runtime.name,
        "runtimeVersion": version,
        "image": image,
        "imageDigest": digest,
        "user": USER,
        "network": "none",
        "readOnlyRootfs": True,
        "capabilities": "none",
        "noNewPrivileges": True,
    }
    return PreflightResult(descriptor=descriptor, checks=tuple(checks))
