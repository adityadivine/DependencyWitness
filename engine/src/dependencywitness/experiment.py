"""Plan-approved isolated baseline/candidate runtime experiments."""
from __future__ import annotations

import copy
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

from dependencywitness.contracts import classify_experiment
from dependencywitness.history import CATEGORIES
from dependencywitness.isolation import (
    PROFILE,
    USER,
    ContainerOutcome,
    ContainerRuntime,
    ContainerSpec,
    IsolationError,
    find_runtime,
    fixed_environment,
    preflight,
)

PLAN_VERSION = "1.0.0"
PLAN_KIND = "dependencywitness.experiment-plan"
MAX_PLAN_BYTES = 1024 * 1024
MAX_COMMANDS_BYTES = 256 * 1024
MAX_COMMANDS = 8
MAX_ARGV = 32
MAX_ARG_LENGTH = 512
MAX_ARTIFACT_BYTES = 2 * 1024 * 1024
MAX_ARCHIVE_FILES = 20000
PHASES = ("install", "build", "test", "compatibility")
LIFECYCLE = ("disabled", "enabled")
SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)
PACKAGE_NAME = re.compile(r"^(?:@[a-z0-9][a-z0-9._~-]*/)?[a-z0-9][a-z0-9._~-]*$")
MANIFEST_PATH = re.compile(r"[A-Za-z0-9_./@-]{1,512}")
REVISION = re.compile(r"[a-f0-9]{40}")
SHA256 = re.compile(r"[a-f0-9]{64}")
COMMAND_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
ISOLATION_KEYS = {
    "profile", "runtime", "runtimeVersion", "image", "imageDigest",
    "user", "network", "readOnlyRootfs", "capabilities", "noNewPrivileges",
}
LIMIT_KEYS = {
    "cpus", "memoryMb", "pidsLimit", "commandTimeoutSeconds", "workspaceMaxBytes",
    "maxOutputBytes", "concurrency", "lifecycleScripts",
}
PLAN_KEYS = {
    "planVersion", "kind", "createdAt", "repository", "package", "declaredIn",
    "baselineVersion", "candidateVersion", "commands", "limits", "isolation",
    "planDigest",
}
REPOSITORY_KEYS = {
    "path", "revision", "manifestPath", "manifestSha256", "committedAt",
}


class ExperimentError(RuntimeError):
    """Safe failure; messages never contain host paths or credentials."""


class PlanError(ExperimentError):
    pass


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _valid_timestamp(value: object) -> bool:
    if not isinstance(value, str) or not 1 <= len(value) <= 64:
        return False
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return False
    return parsed.tzinfo is not None


def validate_manifest_path(manifest: str) -> None:
    path = PurePosixPath(manifest)
    if (path.is_absolute() or ".." in path.parts or str(path) != manifest
            or not MANIFEST_PATH.fullmatch(manifest)
            or manifest.startswith("-") or manifest == "."):
        raise ExperimentError("Invalid relative manifest path.")


def validate_commands(raw: object) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_COMMANDS:
        raise PlanError("Between 1 and 8 commands are required.")
    commands: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict) or set(item) != {"id", "phase", "argv"}:
            raise PlanError("Each command must contain exactly id, phase and argv.")
        command_id, phase, argv = item["id"], item["phase"], item["argv"]
        if not isinstance(command_id, str) or not COMMAND_ID.fullmatch(command_id):
            raise PlanError("Invalid command identifier.")
        if command_id in seen:
            raise PlanError("Duplicate command identifier.")
        seen.add(command_id)
        if phase not in PHASES:
            raise PlanError("Unsupported command phase.")
        if not isinstance(argv, list) or not 1 <= len(argv) <= MAX_ARGV:
            raise PlanError("Each command needs between 1 and 32 argv entries.")
        total = 0
        clean_argv: list[str] = []
        for argument in argv:
            if (not isinstance(argument, str) or not 1 <= len(argument) <= MAX_ARG_LENGTH):
                raise PlanError("Invalid command argument length.")
            if any(ord(char) < 0x20 or ord(char) == 0x7F for char in argument):
                raise PlanError("Command arguments cannot contain control characters.")
            total += len(argument)
            clean_argv.append(argument)
        if total > 4096:
            raise PlanError("Command arguments exceed the total length limit.")
        commands.append({"id": command_id, "phase": phase, "argv": clean_argv})
    return commands


def validate_limits(raw: object) -> dict[str, Any]:
    if not isinstance(raw, dict) or set(raw) != LIMIT_KEYS:
        raise PlanError("Limits must contain exactly the documented fields.")
    cpus = raw["cpus"]
    if (isinstance(cpus, bool) or not isinstance(cpus, (int, float))
            or not 0.25 <= cpus <= 8):
        raise PlanError("CPU limit must be between 0.25 and 8.")
    ranges = {
        "memoryMb": (128, 8192),
        "pidsLimit": (16, 1024),
        "commandTimeoutSeconds": (1, 300),
        "workspaceMaxBytes": (1024 * 1024, 512 * 1024 * 1024),
        "maxOutputBytes": (1024, 65536),
    }
    clean: dict[str, Any] = {"cpus": float(cpus)}
    for key, (low, high) in ranges.items():
        value = raw[key]
        if not _is_int(value) or not low <= value <= high:
            raise PlanError(f"Invalid limit for {key}.")
        clean[key] = value
    if raw["concurrency"] != 1 or isinstance(raw["concurrency"], bool):
        raise PlanError("Only one concurrent experiment run is supported.")
    clean["concurrency"] = 1
    if raw["lifecycleScripts"] not in LIFECYCLE:
        raise PlanError("Invalid lifecycle script setting.")
    clean["lifecycleScripts"] = raw["lifecycleScripts"]
    return clean


def validate_isolation(raw: object) -> dict[str, Any]:
    if not isinstance(raw, dict) or set(raw) != ISOLATION_KEYS:
        raise PlanError("Isolation configuration is invalid.")
    if (raw["profile"] != PROFILE or raw["runtime"] not in ("docker", "podman")
            or not isinstance(raw["runtimeVersion"], str)
            or not 1 <= len(raw["runtimeVersion"]) <= 200
            or not isinstance(raw["image"], str) or not 1 <= len(raw["image"]) <= 512
            or not isinstance(raw["imageDigest"], str)
            or not re.fullmatch(r"sha256:[a-f0-9]{64}", raw["imageDigest"])
            or raw["user"] != USER or raw["network"] != "none"
            or raw["readOnlyRootfs"] is not True or raw["capabilities"] != "none"
            or raw["noNewPrivileges"] is not True):
        raise PlanError("Isolation configuration is invalid.")
    return copy.deepcopy(raw)


def validate_plan(plan: Any) -> dict[str, Any]:
    if not isinstance(plan, dict) or set(plan) != PLAN_KEYS:
        raise PlanError("Experiment plan fields are invalid.")
    if plan["planVersion"] != PLAN_VERSION or plan["kind"] != PLAN_KIND:
        raise PlanError("Unsupported experiment plan version.")
    if not _valid_timestamp(plan["createdAt"]):
        raise PlanError("Invalid plan timestamp.")
    repository = plan["repository"]
    if not isinstance(repository, dict) or set(repository) != REPOSITORY_KEYS:
        raise PlanError("Invalid repository record in plan.")
    if (not isinstance(repository["path"], str) or not 1 <= len(repository["path"]) <= 4096
            or not isinstance(repository["revision"], str)
            or not REVISION.fullmatch(repository["revision"])
            or not isinstance(repository["manifestPath"], str)
            or not isinstance(repository["manifestSha256"], str)
            or not SHA256.fullmatch(repository["manifestSha256"])
            or not _valid_timestamp(repository["committedAt"])):
        raise PlanError("Invalid repository record in plan.")
    validate_manifest_path(repository["manifestPath"])
    package = plan["package"]
    if (not isinstance(package, dict) or set(package) != {"ecosystem", "name"}
            or package["ecosystem"] != "npm"
            or not isinstance(package["name"], str)
            or not 1 <= len(package["name"]) <= 214
            or not PACKAGE_NAME.fullmatch(package["name"])):
        raise PlanError("Invalid npm package name.")
    for version_key in ("baselineVersion", "candidateVersion"):
        version = plan[version_key]
        if (not isinstance(version, str) or len(version) > 256
                or not SEMVER.fullmatch(version)):
            raise PlanError("Versions must be explicit semantic versions, not ranges.")
    if plan["baselineVersion"] == plan["candidateVersion"]:
        raise PlanError("Baseline and candidate versions must differ.")
    if (not isinstance(plan["declaredIn"], list) or not plan["declaredIn"]
            or any(item not in CATEGORIES for item in plan["declaredIn"])):
        raise PlanError("Invalid declared dependency categories.")
    validate_commands(plan["commands"])
    validate_limits(plan["limits"])
    validate_isolation(plan["isolation"])
    if (not isinstance(plan["planDigest"], str)
            or not SHA256.fullmatch(plan["planDigest"])):
        raise PlanError("Invalid plan digest.")
    return copy.deepcopy(plan)


def plan_digest(plan: dict[str, Any]) -> str:
    content = {key: value for key, value in plan.items() if key != "planDigest"}
    return sha256_hex(canonical(content))


def _git_environment() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_NO_LAZY_FETCH="1",
        GIT_OPTIONAL_LOCKS="0",
    )
    return env


def _git(repository: Path, *args: str, timeout: float = 20) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            [
                "git", "--no-pager", "--literal-pathspecs",
                "-c", "protocol.allow=never", "-c", "protocol.file.allow=never",
                "-c", "core.fsmonitor=false", "-C", str(repository), *args,
            ],
            env=_git_environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ExperimentError("Git unavailable or command timed out.") from exc


def resolve_revision(repository: Path, revision: str = "HEAD") -> tuple[str, str]:
    root = repository.resolve()
    if not root.is_dir():
        raise ExperimentError("Repository directory does not exist.")
    if _git(root, "rev-parse", "--is-bare-repository").stdout != b"false\n":
        raise ExperimentError("A non-bare repository is required.")
    if _git(root, "rev-parse", "--show-prefix").stdout != b"\n":
        raise ExperimentError("Select the repository root, not a subdirectory.")
    if revision != "HEAD" and not REVISION.fullmatch(revision):
        raise ExperimentError("Revision must be HEAD or a full 40-character commit SHA.")
    result = _git(root, "rev-parse", "--verify", f"{revision}^{{commit}}")
    sha = result.stdout.decode("ascii", "replace").strip()
    if result.returncode != 0 or not REVISION.fullmatch(sha):
        raise ExperimentError("Revision is not a valid SHA-1 commit.")
    if revision != "HEAD" and sha != revision:
        raise ExperimentError("Revision did not resolve to the requested commit.")
    committed = _git(root, "show", "-s", "--no-show-signature", "--format=%cI", sha)
    committed_at = committed.stdout.decode("ascii", "replace").strip()
    if committed.returncode != 0 or not _valid_timestamp(committed_at):
        raise ExperimentError("Could not read commit timestamp.")
    return sha, committed_at


def _read_manifest_blob(repository: Path, revision: str, manifest: str) -> tuple[bytes, dict[str, Any]]:
    validate_manifest_path(manifest)
    spec = f"{revision}:{manifest}"
    kind = _git(repository, "cat-file", "-t", spec)
    if kind.returncode != 0 or kind.stdout != b"blob\n":
        raise ExperimentError("Manifest unavailable or not a blob at the selected revision.")
    size_result = _git(repository, "cat-file", "-s", spec)
    if size_result.returncode != 0:
        raise ExperimentError("Could not read manifest size.")
    try:
        size = int(size_result.stdout.decode("ascii").strip())
    except ValueError as exc:
        raise ExperimentError("Could not read manifest size.") from exc
    if not 0 <= size <= 1024 * 1024:
        raise ExperimentError("Manifest is empty or exceeds 1 MiB.")
    raw = _git(repository, "cat-file", "blob", spec)
    if raw.returncode != 0 or len(raw.stdout) > 1024 * 1024:
        raise ExperimentError("Could not read manifest blob.")
    try:
        data = json.loads(raw.stdout)
    except (ValueError, RecursionError) as exc:
        raise ExperimentError("Manifest is not valid JSON.") from exc
    if not isinstance(data, dict):
        raise ExperimentError("Manifest must be a JSON object.")
    return raw.stdout, data


def _declared_categories(data: dict[str, Any], package: str) -> list[str]:
    categories: list[str] = []
    for category in CATEGORIES:
        values = data.get(category, {})
        if not isinstance(values, dict):
            raise ExperimentError("Manifest dependency section is not an object.")
        if package in values:
            categories.append(category)
    return categories


def _patched_manifest(data: dict[str, Any], package: str, version: str) -> bytes:
    updated = copy.deepcopy(data)
    for category in _declared_categories(updated, package):
        updated[category][package] = version
    return (json.dumps(updated, ensure_ascii=True, indent=2) + "\n").encode("utf-8")


def load_plan(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as stream:
            payload = stream.read(MAX_PLAN_BYTES + 1)
    except OSError as exc:
        raise PlanError("Experiment plan could not be read.") from exc
    if len(payload) > MAX_PLAN_BYTES:
        raise PlanError("Experiment plan exceeds 1 MiB.")
    try:
        return json.loads(payload)
    except (ValueError, RecursionError) as exc:
        raise PlanError("Experiment plan is not valid JSON.") from exc


def write_plan(path: Path, plan: dict[str, Any]) -> None:
    encoded = (json.dumps(plan, ensure_ascii=True, indent=2) + "\n").encode("utf-8")
    if len(encoded) > MAX_PLAN_BYTES:
        raise PlanError("Experiment plan exceeds 1 MiB.")
    with path.open("xb") as stream:
        stream.write(encoded)


def verify_approval(plan: Any, approval: str | None) -> tuple[dict[str, Any], str]:
    validated = validate_plan(plan)
    digest = plan_digest(validated)
    if not hmac.compare_digest(validated["planDigest"], digest):
        raise PlanError("Plan integrity check failed; create and approve a new plan.")
    if not isinstance(approval, str) or not approval:
        raise PlanError("Explicit approval required: pass --approve with the exact plan digest.")
    if not hmac.compare_digest(approval, digest):
        raise PlanError("Approval does not match this plan; review changes and approve again.")
    return validated, digest


def build_plan(
    repository: Path,
    package: str,
    baseline_version: str,
    candidate_version: str,
    commands: object,
    limits: dict[str, Any],
    image: str,
    *,
    manifest: str = "package.json",
    revision: str = "HEAD",
    runtime: ContainerRuntime | None = None,
    runtime_choice: str = "auto",
    now: Callable[[], str] = now_iso,
) -> dict[str, Any]:
    if (not isinstance(package, str) or not 1 <= len(package) <= 214
            or not PACKAGE_NAME.fullmatch(package)):
        raise PlanError("Invalid npm package name.")
    for version in (baseline_version, candidate_version):
        if not isinstance(version, str) or len(version) > 256 or not SEMVER.fullmatch(version):
            raise PlanError("Versions must be explicit semantic versions, not ranges.")
    if baseline_version == candidate_version:
        raise PlanError("Baseline and candidate versions must differ.")
    if (not isinstance(image, str) or not 1 <= len(image) <= 512
            or image.startswith("-")
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:@-]*", image)):
        raise PlanError("Invalid container image reference.")
    clean_commands = validate_commands(commands)
    clean_limits = validate_limits(limits)
    validate_manifest_path(manifest)
    root = repository.resolve()
    revision_sha, committed_at = resolve_revision(root, revision)
    raw, data = _read_manifest_blob(root, revision_sha, manifest)
    categories = _declared_categories(data, package)
    if not categories:
        raise ExperimentError("Package is not declared in the selected manifest.")
    selected_runtime = runtime if runtime is not None else find_runtime(runtime_choice)
    report = preflight(
        selected_runtime,
        image,
        cpus=clean_limits["cpus"],
        memory_mb=clean_limits["memoryMb"],
        pids_limit=clean_limits["pidsLimit"],
    )
    plan: dict[str, Any] = {
        "planVersion": PLAN_VERSION,
        "kind": PLAN_KIND,
        "createdAt": now(),
        "repository": {
            "path": str(root),
            "revision": revision_sha,
            "manifestPath": manifest,
            "manifestSha256": sha256_hex(raw),
            "committedAt": committed_at,
        },
        "package": {"ecosystem": "npm", "name": package},
        "declaredIn": categories,
        "baselineVersion": baseline_version,
        "candidateVersion": candidate_version,
        "commands": clean_commands,
        "limits": clean_limits,
        "isolation": report.descriptor,
    }
    plan["planDigest"] = plan_digest(plan)
    validate_plan(plan)
    return plan


@contextmanager
def _single_run_lock() -> Iterator[None]:
    user = getattr(os, "getuid", lambda: 0)()
    path = Path(tempfile.gettempdir()) / f"dependencywitness-experiment-{user}.lock"
    try:
        stream = path.open("a+b")
    except OSError as exc:
        raise ExperimentError("Could not acquire the experiment run lock.") from exc
    try:
        if os.name == "nt":
            import msvcrt

            stream.seek(0, os.SEEK_END)
            if stream.tell() == 0:
                stream.write(b"0")
                stream.flush()
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise ExperimentError("Another experiment is already running.") from exc
        else:
            import fcntl

            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise ExperimentError("Another experiment is already running.") from exc
        try:
            yield
        finally:
            if os.name == "nt":
                import msvcrt

                try:
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            else:
                import fcntl

                try:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass
    finally:
        stream.close()


def _archive(repository: Path, revision: str, max_bytes: int) -> bytes:
    try:
        process = subprocess.Popen(
            [
                "git", "--no-pager", "-c", "protocol.allow=never",
                "-c", "protocol.file.allow=never", "-c", "core.fsmonitor=false",
                "-C", str(repository), "archive", "--format=tar", revision,
            ],
            env=_git_environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except OSError as exc:
        raise ExperimentError("Could not archive the pinned revision.") from exc
    data = bytearray()
    deadline = time.monotonic() + 60
    try:
        assert process.stdout is not None
        while True:
            chunk = process.stdout.read(65536)
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > max_bytes:
                process.kill()
                process.wait(timeout=5)
                raise ExperimentError("Repository snapshot exceeds workspace size limit.")
            if time.monotonic() > deadline:
                process.kill()
                process.wait(timeout=5)
                raise ExperimentError("Repository snapshot archive timed out.")
        if process.wait(timeout=5) != 0:
            raise ExperimentError("Could not archive the pinned revision.")
    except (OSError, subprocess.TimeoutExpired) as exc:
        try:
            process.kill()
        except OSError:
            pass
        raise ExperimentError("Could not archive the pinned revision.") from exc
    finally:
        if process.poll() is None:
            process.kill()
    return bytes(data)


def _extract_archive(archive: bytes, workspace: Path, max_bytes: int) -> bool:
    extracted_bytes = 0
    count = 0
    has_submodules = False
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
            members = tar.getmembers()
            if len(members) > MAX_ARCHIVE_FILES:
                raise ExperimentError("Repository snapshot has too many entries.")
            for member in members:
                name = member.name
                if not name or "\x00" in name or "\\" in name or name.startswith("/"):
                    raise ExperimentError("Repository snapshot contains an unsafe path.")
                pure = PurePosixPath(name)
                if pure.is_absolute() or ".." in pure.parts:
                    raise ExperimentError("Repository snapshot contains an unsafe path.")
                if any(part in ("", ".") for part in pure.parts):
                    if str(pure) == ".":
                        continue
                    raise ExperimentError("Repository snapshot contains an unsafe path.")
                if member.issym() or member.islnk() or member.isdev() or member.isfifo():
                    raise ExperimentError("Repository snapshot contains unsupported special entries.")
                if not (member.isfile() or member.isdir()):
                    raise ExperimentError("Repository snapshot contains unsupported entries.")
                destination = workspace.joinpath(*pure.parts)
                if workspace.resolve() not in destination.resolve().parents:
                    raise ExperimentError("Repository snapshot contains an unsafe path.")
                count += 1
                if count > MAX_ARCHIVE_FILES:
                    raise ExperimentError("Repository snapshot has too many entries.")
                if member.isdir():
                    destination.mkdir(parents=True, exist_ok=True)
                    os.chmod(destination, 0o777)
                    continue
                extracted_bytes += member.size
                if member.size < 0 or extracted_bytes > max_bytes:
                    raise ExperimentError("Repository snapshot exceeds workspace size limit.")
                destination.parent.mkdir(parents=True, exist_ok=True)
                source = tar.extractfile(member)
                if source is None:
                    raise ExperimentError("Repository snapshot entry could not be read.")
                with source, destination.open("wb") as output:
                    remaining = member.size
                    while remaining > 0:
                        chunk = source.read(min(65536, remaining))
                        if not chunk:
                            break
                        output.write(chunk)
                        remaining -= len(chunk)
                executable = bool(member.mode & 0o111)
                os.chmod(destination, 0o777 if executable else 0o666)
                if pure.name == ".gitmodules" and pure.parent == PurePosixPath("."):
                    has_submodules = True
    except (tarfile.TarError, OSError, ValueError, RecursionError) as exc:
        raise ExperimentError("Repository snapshot could not be extracted safely.") from exc
    return has_submodules


def _patch_workspace_manifest(
    workspace: Path, manifest: str, package: str, version: str
) -> str:
    target = workspace.joinpath(*PurePosixPath(manifest).parts)
    try:
        raw = target.read_bytes()
        data = json.loads(raw)
    except (OSError, ValueError, RecursionError) as exc:
        raise ExperimentError("Workspace manifest could not be read.") from exc
    if not isinstance(data, dict):
        raise ExperimentError("Workspace manifest must be a JSON object.")
    _declared_categories(data, package)
    patched = _patched_manifest(data, package, version)
    try:
        target.write_bytes(patched)
        os.chmod(target, 0o666)
    except OSError as exc:
        raise ExperimentError("Workspace manifest could not be written.") from exc
    return sha256_hex(patched)


_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?"
            r"(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|$)",
            re.DOTALL,
        ),
        "[REDACTED PRIVATE KEY]",
    ),
    (re.compile(r"\b([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s@]+)@"), r"\1[REDACTED]@"),
    (
        re.compile(
            r"\b(?:gh[pousr]_[A-Za-z0-9]{10,}|github_pat_[A-Za-z0-9_]{10,}|"
            r"npm_[A-Za-z0-9]{10,}|(?:AKIA|ASIA)[0-9A-Z]{16})\b"
        ),
        "[REDACTED]",
    ),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}"), "Bearer [REDACTED]"),
    (
        re.compile(
            r"(?i)\b(password|passwd|token|secret|api[_-]?key|authorization|"
            r"access[_-]?key)\b(\s*[:=]\s*)([\"']?)[^\s\"',;]{1,512}"
        ),
        r"\1\2\3[REDACTED]",
    ),
)


def redact_text(text: str, host_paths: tuple[str, ...] = ()) -> str:
    for path in host_paths:
        if path and len(path) > 1:
            text = text.replace(path, "[LOCAL_PATH]")
            alternate = path.replace("\\", "/")
            if alternate != path:
                text = text.replace(alternate, "[LOCAL_PATH]")
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def _safe_output(
    data: bytes, truncated: bool, host_paths: tuple[str, ...]
) -> tuple[str, bool]:
    text = redact_text(data.decode("utf-8", "replace"), host_paths)
    if truncated:
        if len(text) > 128:
            text = text[:-128]
        text += "\n[output truncated]"
    return text, truncated


def _tree_size_exceeds(path: Path, limit: int) -> bool:
    total = 0
    try:
        stack = [path]
        while stack:
            current = stack.pop()
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                            if total > limit:
                                return True
                    except OSError:
                        continue
    except OSError:
        return False
    return total > limit


def _watch_workspace(
    workspace: Path,
    limit: int,
    user_event: threading.Event | None,
    combined: threading.Event,
    state: dict[str, bool],
    stop: threading.Event,
) -> None:
    while not stop.is_set() and not combined.is_set():
        if user_event is not None and user_event.is_set():
            combined.set()
            return
        if _tree_size_exceeds(workspace, limit):
            state["storage_exceeded"] = True
            combined.set()
            return
        if combined.wait(0.1):
            return


@dataclass
class _RoleExecution:
    status: str
    started_at: str
    completed_at: str
    command_results: list[dict[str, Any]]
    container_failures: set[str]
    extra_limitations: list[str]


def _execute_role(
    role: str,
    workspace: Path,
    plan: dict[str, Any],
    descriptor: dict[str, Any],
    runtime: ContainerRuntime,
    cancel_event: threading.Event | None,
    host_paths: tuple[str, ...],
    run_token: str,
) -> _RoleExecution:
    limits = plan["limits"]
    started_at = now_iso()
    results: list[dict[str, Any]] = []
    failures: set[str] = set()
    extra: list[str] = []
    status = "passed"
    combined = threading.Event()
    stop = threading.Event()
    state = {"storage_exceeded": False}
    watcher = threading.Thread(
        target=_watch_workspace,
        args=(
            workspace, limits["workspaceMaxBytes"], cancel_event, combined, state, stop,
        ),
        daemon=True,
    )
    watcher.start()
    role_code = "b" if role == "baseline" else "c"
    env = fixed_environment(limits["lifecycleScripts"])
    try:
        for index, command in enumerate(plan["commands"]):
            if combined.is_set():
                if state["storage_exceeded"]:
                    status = "infrastructure_failed"
                    extra.append("Workspace exceeded the configured storage limit; execution stopped.")
                else:
                    status = "cancelled"
                break
            command_started = now_iso()
            clock = time.monotonic()
            spec = ContainerSpec(
                name=f"dw-{run_token}-{role_code}-{index}",
                image=descriptor["image"],
                image_digest=descriptor["imageDigest"],
                argv=tuple(command["argv"]),
                workspace=workspace,
                env=env,
                cpus=limits["cpus"],
                memory_mb=limits["memoryMb"],
                pids_limit=limits["pidsLimit"],
                timeout_seconds=float(limits["commandTimeoutSeconds"]),
                max_output_bytes=limits["maxOutputBytes"],
                cancel_event=combined,
            )
            try:
                outcome = runtime.run(spec)
            except Exception:  # noqa: BLE001 - unexpected output handler failure is contained
                outcome = ContainerOutcome(
                    "infrastructure_failed", None, b"", b"", False, False,
                    "cleanup_failed", ("container_presence_unverified",),
                )
            command_completed = now_iso()
            duration_ms = min(3600000, max(0, int((time.monotonic() - clock) * 1000)))
            result_status = outcome.status
            if state["storage_exceeded"] and outcome.status == "cancelled":
                result_status = "infrastructure_failed"
            stdout, stdout_truncated = _safe_output(
                outcome.stdout, outcome.stdout_truncated, host_paths
            )
            stderr, stderr_truncated = _safe_output(
                outcome.stderr, outcome.stderr_truncated, host_paths
            )
            results.append({
                "id": command["id"],
                "phase": command["phase"],
                "argv": list(command["argv"]),
                "status": result_status,
                "exitCode": outcome.exit_code,
                "timedOut": result_status == "timed_out",
                "cancelled": result_status == "cancelled",
                "startedAt": command_started,
                "completedAt": command_completed,
                "durationMs": duration_ms,
                "stdout": stdout,
                "stderr": stderr,
                "stdoutTruncated": stdout_truncated,
                "stderrTruncated": stderr_truncated,
                "containerCleanup": outcome.container_cleanup,
            })
            if outcome.container_cleanup == "cleanup_failed":
                failures.update(outcome.cleanup_failures or ("container_remove_failed",))
            if result_status == "exited":
                if outcome.exit_code == 0:
                    continue
                status = "failed"
                break
            if result_status == "timed_out":
                status = "timed_out"
                break
            if result_status == "cancelled":
                status = "cancelled"
                break
            status = "infrastructure_failed"
            if state["storage_exceeded"]:
                extra.append("Workspace exceeded the configured storage limit; execution stopped.")
            break
        if state["storage_exceeded"] and status != "infrastructure_failed":
            status = "infrastructure_failed"
            extra.append("Workspace exceeded the configured storage limit; execution stopped.")
    finally:
        stop.set()
        watcher.join(timeout=2)
    return _RoleExecution(
        status=status,
        started_at=started_at,
        completed_at=now_iso(),
        command_results=results,
        container_failures=failures,
        extra_limitations=list(dict.fromkeys(extra)),
    )


def _outcome_for(status: str) -> str:
    if status == "passed":
        return "passed"
    if status == "failed":
        return "failed"
    return "unavailable"


_STATUS_LIMITATIONS = {
    "environment_unavailable": (
        "Execution environment did not pass isolation preflight; no compatibility conclusion is possible."
    ),
    "verified_compatible": (
        "Baseline and candidate passed all approved commands in the tested isolated environment."
    ),
    "verified_incompatible": (
        "Baseline passed and the approved compatibility command failed for the candidate dependency."
    ),
    "installation_failed": (
        "Baseline passed and candidate dependency installation failed."
    ),
    "build_failed": "Baseline passed and the candidate build failed.",
    "tests_failed": "Baseline passed and the candidate test command failed.",
}


def _limitations_for(
    status: str,
    plan: dict[str, Any],
    baseline_status: str,
    modified_status: str,
    preflight_error: str | None,
    extra: list[str],
    has_submodules: bool,
) -> list[str]:
    items = [
        "Results apply only to the tested revision, environment, dependency versions and approved commands.",
        "No universal compatibility claim is made beyond this bounded experiment.",
        "Container network policy is none; registry access and network-dependent commands are unavailable.",
    ]
    if plan["limits"]["lifecycleScripts"] == "disabled":
        items.append("Lifecycle scripts were disabled through npm configuration for experiment commands.")
    else:
        items.append("Lifecycle scripts were enabled by the approved plan.")
    if has_submodules:
        items.append("Submodule contents are not materialized in experiment workspaces.")
    base = [
        "Baseline experiment failed; candidate incompatibility cannot be concluded.",
        "Baseline command timed out; result is inconclusive.",
        "Baseline experiment was cancelled; result is inconclusive.",
        "Baseline infrastructure failure; result is inconclusive.",
        "Baseline was not executed; result is inconclusive.",
    ]
    if baseline_status == "failed":
        items.append(base[0])
    elif baseline_status == "timed_out":
        items.append(base[1])
    elif baseline_status == "cancelled":
        items.append(base[2])
    elif baseline_status == "infrastructure_failed":
        items.append(base[3])
    elif baseline_status in ("not_run", "isolation_failed"):
        items.append(base[4])
    if modified_status == "timed_out":
        items.append("Candidate command timed out; result is inconclusive.")
    elif modified_status == "cancelled":
        items.append("Candidate experiment was cancelled; result is inconclusive.")
    elif modified_status == "infrastructure_failed":
        items.append("Candidate infrastructure failure; result is inconclusive.")
    elif modified_status in ("not_run", "isolation_failed"):
        items.append("Candidate was not executed; result is inconclusive.")
    if preflight_error:
        items.append("Isolation preflight refused execution: " + preflight_error + ".")
    if status in _STATUS_LIMITATIONS:
        items.append(_STATUS_LIMITATIONS[status])
    elif status not in ("environment_unavailable",):
        items.append("Insufficient evidence for a compatibility conclusion.")
    items.extend(extra)
    items.append("Captured command output is bounded and credential-like values are redacted.")
    return list(dict.fromkeys(items))


_COMPATIBLE_DECLARATION = re.compile(r"[0-9xXvV.*~^<>=| +\t-]+")


def _snapshot_declarations(
    data: dict[str, Any], package: str
) -> tuple[list[dict[str, str]], list[str]]:
    declarations: list[dict[str, str]] = []
    limitations: list[str] = []
    for category in CATEGORIES:
        values = data.get(category, {})
        if not isinstance(values, dict) or package not in values:
            continue
        value = values[package]
        if not isinstance(value, str) or not 1 <= len(value) <= 4096:
            limitations.append("Malformed declaration omitted from snapshot.")
            continue
        if not _COMPATIBLE_DECLARATION.fullmatch(value):
            limitations.append("Non-numeric declaration omitted for privacy.")
            continue
        declarations.append({"name": package, "range": value, "category": category})
    return declarations, limitations


def run_plan(
    plan: dict[str, Any],
    approval: str | None,
    *,
    runtime: ContainerRuntime | None = None,
    cancel_event: threading.Event | None = None,
    now: Callable[[], str] = now_iso,
) -> dict[str, Any]:
    validated, digest = verify_approval(plan, approval)
    plan = validated
    repository = Path(plan["repository"]["path"]).resolve()
    revision = plan["repository"]["revision"]
    revision_sha, committed_at = resolve_revision(repository, revision)
    if revision_sha != revision:
        raise PlanError("Revision did not resolve to the planned commit.")
    manifest = plan["repository"]["manifestPath"]
    raw_manifest, manifest_data = _read_manifest_blob(repository, revision, manifest)
    if sha256_hex(raw_manifest) != plan["repository"]["manifestSha256"]:
        raise PlanError("Manifest content differs from the approved plan.")
    package = plan["package"]["name"]
    if not _declared_categories(manifest_data, package):
        raise PlanError("Package is no longer declared at the approved revision.")
    patched_hashes = {
        "baseline": sha256_hex(_patched_manifest(manifest_data, package, plan["baselineVersion"])),
        "candidate": sha256_hex(_patched_manifest(manifest_data, package, plan["candidateVersion"])),
    }
    with _single_run_lock():
        return _run_locked(
            plan, digest, repository, revision, committed_at, manifest, raw_manifest,
            manifest_data, patched_hashes, runtime=runtime, cancel_event=cancel_event,
            now=now,
        )


def _run_locked(
    plan: dict[str, Any],
    digest: str,
    repository: Path,
    revision: str,
    committed_at: str,
    manifest: str,
    raw_manifest: bytes,
    manifest_data: dict[str, Any],
    patched_hashes: dict[str, str],
    *,
    runtime: ContainerRuntime | None,
    cancel_event: threading.Event | None,
    now: Callable[[], str],
) -> dict[str, Any]:
    package = plan["package"]["name"]
    limits = plan["limits"]
    approved_at = now()
    descriptor: dict[str, Any] | None = None
    preflight_error: str | None = None
    selected_runtime = runtime
    try:
        if selected_runtime is None:
            selected_runtime = find_runtime(plan["isolation"]["runtime"])
        report = preflight(
            selected_runtime,
            plan["isolation"]["image"],
            cpus=limits["cpus"],
            memory_mb=limits["memoryMb"],
            pids_limit=limits["pidsLimit"],
        )
        if report.descriptor != plan["isolation"]:
            preflight_error = "isolation_preflight_failed: environment_changed"
        else:
            descriptor = report.descriptor
    except IsolationError as exc:
        preflight_error = str(exc)
    except Exception:  # noqa: BLE001 - preflight failures must fail closed
        preflight_error = "isolation_preflight_failed: preflight_error"
        descriptor = None
    if descriptor is None:
        selected_runtime = None

    run_token = secrets.token_hex(5)
    run_root: Path | None = None
    workspaces: dict[str, Path | None] = {"baseline": None, "candidate": None}
    role_results: dict[str, _RoleExecution] = {}
    execution_extra: list[str] = []
    has_submodules = False
    init_failed = False
    if descriptor is not None and selected_runtime is not None:
        try:
            run_root = Path(tempfile.mkdtemp(prefix="dependencywitness-experiment-"))
            os.chmod(run_root, 0o700)
            archive = _archive(repository, revision, limits["workspaceMaxBytes"])
            first = run_root / "baseline"
            second = run_root / "candidate"
            for role, workspace in (("baseline", first), ("candidate", second)):
                workspace.mkdir(mode=0o777)
                os.chmod(workspace, 0o777)
                workspaces[role] = workspace
                has_submodules = _extract_archive(
                    archive, workspace, limits["workspaceMaxBytes"]
                ) or has_submodules
                patched_hashes[role] = _patch_workspace_manifest(
                    workspace, manifest, package,
                    plan["baselineVersion"] if role == "baseline" else plan["candidateVersion"],
                )
        except Exception:  # noqa: BLE001 - initialization failures must be recorded and cleaned up
            init_failed = True
            run_root = run_root if "run_root" in locals() else None
        if not init_failed and run_root is not None and selected_runtime is not None and descriptor is not None:
            host_paths = (str(run_root), str(repository), str(Path.home()))
            for role in ("baseline", "candidate"):
                if role == "candidate":
                    baseline_execution = role_results.get("baseline")
                    if baseline_execution is None or baseline_execution.status != "passed":
                        break
                workspace = workspaces.get(role)
                if workspace is None:
                    init_failed = True
                    break
                try:
                    role_results[role] = _execute_role(
                        role, workspace, plan, descriptor, selected_runtime,
                        cancel_event, host_paths, run_token,
                    )
                except Exception:  # noqa: BLE001 - unexpected execution failure is recorded
                    role_results[role] = _RoleExecution(
                        status="infrastructure_failed",
                        started_at=now(),
                        completed_at=now(),
                        command_results=[],
                        container_failures={"container_presence_unverified"},
                        extra_limitations=["Experiment execution raised an unexpected infrastructure error."],
                    )
    # Cleanup is always attempted for resources created by this run.
    workspace_cleanup: dict[str, str] = {}
    workspace_failures: dict[str, set[str]] = {"baseline": set(), "candidate": set()}
    if run_root is not None:
        try:
            if run_root.exists():
                shutil.rmtree(run_root)
        except OSError:
            pass
        root_gone = not run_root.exists()
        for role in ("baseline", "candidate"):
            workspace = workspaces.get(role)
            if workspace is None:
                workspace_cleanup[role] = "not_created"
            elif not root_gone:
                workspace_cleanup[role] = "cleanup_failed"
                workspace_failures[role].add("workspace_remove_failed")
            else:
                workspace_cleanup[role] = "verified_absent"
    else:
        for role in ("baseline", "candidate"):
            workspace_cleanup[role] = "not_created"

    default_status = "isolation_failed" if descriptor is None else "infrastructure_failed"
    role_status: dict[str, str] = {}
    if descriptor is None:
        role_status = {"baseline": "isolation_failed", "candidate": "not_run"}
    elif init_failed:
        role_status = {"baseline": default_status, "candidate": "not_run"}
        execution_extra.append("Workspace initialization failed; no commands were executed.")
    else:
        for role in ("baseline", "candidate"):
            if role in role_results:
                role_status[role] = role_results[role].status
            elif role == "baseline":
                role_status[role] = "infrastructure_failed"
                execution_extra.append("Baseline execution did not complete.")
            else:
                role_status[role] = "not_run"
                execution_extra.append("Candidate was not executed.")

    experiment_id = "experiment:" + uuid4().hex
    baseline_eid = f"evidence:{experiment_id}:baseline"
    candidate_eid = f"evidence:{experiment_id}:candidate"
    evidence_ids = {"baseline": baseline_eid, "candidate": candidate_eid}
    runs: dict[str, dict[str, Any]] = {}
    for role in ("baseline", "candidate"):
        execution = role_results.get(role)
        status = role_status[role]
        if execution is not None:
            started_at, completed_at = execution.started_at, execution.completed_at
            results = execution.command_results
            container_failures = set(execution.container_failures)
            extra_limits = list(execution.extra_limitations)
        else:
            started_at = completed_at = approved_at
            results = []
            container_failures = set()
            extra_limits = []
        container_states = {item["containerCleanup"] for item in results}
        if "cleanup_failed" in container_states:
            container_cleanup = "cleanup_failed"
        elif not results or container_states == {"not_created"}:
            container_cleanup = "not_created"
        elif "verified_absent" in container_states:
            container_cleanup = "verified_absent"
        else:
            container_cleanup = "cleanup_failed"
        failures = sorted(container_failures | workspace_failures[role])
        cleanup = {
            "workspace": workspace_cleanup[role],
            "container": container_cleanup,
            "failures": failures,
        }
        if cleanup["workspace"] == "cleanup_failed" or cleanup["container"] == "cleanup_failed":
            execution_extra.append(
                "Resource cleanup could not be verified; result is inconclusive."
            )
        runs[role] = {
            "outcome": _outcome_for(status),
            "evidenceId": evidence_ids[role],
            "dependencyVersion": (
                plan["baselineVersion"] if role == "baseline" else plan["candidateVersion"]
            ),
            "status": status,
            "startedAt": started_at,
            "completedAt": completed_at,
            "manifestSha256": patched_hashes[role],
            "commandResults": results,
            "cleanup": cleanup,
        }
        execution_extra.extend(extra_limits)
    execution_extra = list(dict.fromkeys(execution_extra))
    experiment: dict[str, Any] = {
        "id": experiment_id,
        "snapshotId": f"snapshot:{revision}",
        "targetVersion": plan["candidateVersion"],
        "baselineVersion": plan["baselineVersion"],
        "baseline": runs["baseline"],
        "modified": runs["candidate"],
        "environment": (
            f"{descriptor['runtime']} {descriptor['runtimeVersion']}; image "
            f"{descriptor['image']}@{descriptor['imageDigest']}; user {descriptor['user']}; "
            "network none; read-only rootfs; capabilities none; no-new-privileges"
            if descriptor is not None else "Isolation preflight failed; no commands were executed."
        ),
        "limitations": [],
        "planDigest": digest,
        "approvedAt": approved_at,
        "commands": plan["commands"],
        "limits": plan["limits"],
        "isolation": plan["isolation"],
    }
    classification = classify_experiment(experiment) or "inconclusive"
    limitations = _limitations_for(
        classification, plan, role_status["baseline"], role_status["candidate"],
        preflight_error, execution_extra, has_submodules,
    )
    experiment["limitations"] = limitations

    investigation_id = str(uuid4())
    created_at = now()
    base_url = f"https://local.invalid/investigations/{investigation_id}"
    manifest_evidence_id = f"evidence:manifest:{revision}"
    evidence: list[dict[str, Any]] = [
        {
            "id": manifest_evidence_id,
            "sourceUrl": f"{base_url}/{revision}",
            "retrievedAt": created_at,
            "commitSha": revision,
            "path": manifest,
            "sha256": sha256_hex(raw_manifest),
        }
    ]
    for role in ("baseline", "candidate"):
        run = runs[role]
        evidence.append({
            "id": evidence_ids[role],
            "sourceUrl": f"{base_url}/experiments/{experiment_id}/{role}",
            "retrievedAt": run["completedAt"],
            "commitSha": revision,
            "sha256": sha256_hex(canonical(run)),
        })
    declarations, declaration_limitations = _snapshot_declarations(manifest_data, package)
    snapshot = {
        "id": f"snapshot:{revision}",
        "repositoryId": investigation_id,
        "commitSha": revision,
        "committedAt": committed_at,
        "manifestPath": manifest,
        "evidenceId": manifest_evidence_id,
        "declarations": declarations,
    }
    finding_limitations = list(dict.fromkeys(
        limitations + declaration_limitations
    ))[:100]
    finding = {
        "id": "finding:" + experiment_id,
        "repository": "local/repository",
        "release": plan["candidateVersion"],
        "status": classification,
        "method": "local_experiment",
        "evidenceIds": [manifest_evidence_id, baseline_eid, candidate_eid],
        "limitations": finding_limitations,
        "experimentId": experiment_id,
        "snapshotId": f"snapshot:{revision}",
    }
    return {
        "schemaVersion": "1.0.0",
        "id": investigation_id,
        "createdAt": created_at,
        "package": {"ecosystem": "npm", "name": package},
        "repositories": [{
            "id": investigation_id, "owner": "local", "name": "repository",
            "url": base_url,
        }],
        "evidence": evidence,
        "snapshots": [snapshot],
        "findings": [finding],
        "releases": [],
        "experiments": [experiment],
    }
