"""Read bounded historical Git blobs without checking out or executing code."""
import hashlib
import json
import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

MAX_BYTES = 1024 * 1024
CATEGORIES = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")


class HistoryError(RuntimeError):
    pass


@dataclass(frozen=True)
class Snapshot:
    sha: str
    committed_at: str
    digest: str | None
    declarations: list[dict[str, str]]
    limitation: str | None = None


def history(repository: Path, manifest: str = "package.json", limit: int = 30,
            package: str | None = None) -> list[Snapshot]:
    if not 1 <= limit <= 30:
        raise HistoryError("Snapshot limit must be between 1 and 30.")
    path = PurePosixPath(manifest)
    if (path.is_absolute() or ".." in path.parts or str(path) != manifest
            or not re.fullmatch(r"[A-Za-z0-9_./@-]{1,512}", manifest)
            or manifest.startswith("-") or manifest == "."):
        raise HistoryError("Invalid relative manifest path.")
    root = repository.resolve()
    if not root.is_dir():
        raise HistoryError("Repository directory does not exist.")
    deadline = time.monotonic() + 45
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1",
               GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0")

    def git(*args: str, allow_missing: bool = False) -> bytes | None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise HistoryError("History time budget exhausted.")
        try:
            result = subprocess.run(
                ["git", "--no-pager", "--literal-pathspecs", "-c", "protocol.allow=never",
                 "-c", "protocol.file.allow=never", "-c", "core.fsmonitor=false",
                 "-C", str(root), *args],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=min(remaining, 10), check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise HistoryError("Git unavailable or command timed out.") from exc
        if result.returncode:
            if allow_missing:
                return None
            raise HistoryError("Git could not read repository history.")
        return result.stdout

    if git("rev-parse", "--is-bare-repository") != b"false\n":
        raise HistoryError("A non-bare repository is required.")
    if git("rev-parse", "--show-prefix") != b"\n":
        raise HistoryError("Select the repository root, not a subdirectory.")
    head = (git("rev-parse", "--verify", "HEAD^{commit}") or b"").decode().strip()
    if not re.fullmatch(r"[a-f0-9]{40}", head):
        raise HistoryError("Only SHA-1 Git repositories are supported.")
    rows = (git("log", "--no-show-signature", "--no-notes", "--no-ext-diff",
                "--no-textconv", "--format=%H %cI", "-n", str(limit + 1), head, "--", manifest)
            or b"").decode().splitlines()
    if not rows:
        raise HistoryError("No historical manifest found at the selected path.")
    truncated = len(rows) > limit
    shallow = git("rev-parse", "--is-shallow-repository") == b"true\n"
    snapshots = []
    for row in rows[:limit]:
        sha, date = row.split(" ", 1)
        if not re.fullmatch(r"[a-f0-9]{40}", sha):
            raise HistoryError("Invalid commit identifier.")
        spec = f"{sha}:{manifest}"
        kind = git("cat-file", "-t", spec, allow_missing=True)
        if kind != b"blob\n":
            snapshots.append(Snapshot(sha, date, None, [], "Manifest unavailable or not a blob."))
            continue
        try:
            size = int(git("cat-file", "-s", spec) or b"0")
        except ValueError:
            snapshots.append(Snapshot(sha, date, None, [], "Could not determine manifest size."))
            continue
        if size > MAX_BYTES:
            snapshots.append(Snapshot(sha, date, None, [], "Manifest exceeds 1 MiB."))
            continue
        raw = git("cat-file", "blob", spec) or b""
        if len(raw) > MAX_BYTES:
            snapshots.append(Snapshot(sha, date, None, [], "Manifest exceeds 1 MiB."))
            continue
        digest = hashlib.sha256(raw).hexdigest()
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise TypeError("Expected object")
            declarations = []
            for category in CATEGORIES:
                values = data.get(category, {})
                if not isinstance(values, dict):
                    raise TypeError("Expected dependency object")
                for name, value in values.items():
                    if package is not None and name != package:
                        continue
                    if not isinstance(value, str) or not 1 <= len(value) <= 4096:
                        raise ValueError("Invalid declaration")
                    if not 1 <= len(name) <= 4096 or len(declarations) >= 1000:
                        raise ValueError("Declaration limit exceeded")
                    declarations.append({"name": name, "range": value, "category": category})
            snapshots.append(Snapshot(sha, date, digest, declarations))
        except (ValueError, TypeError, UnicodeError, RecursionError):
            snapshots.append(Snapshot(sha, date, digest, [], "Invalid manifest declarations."))
    if truncated or shallow:
        last = snapshots[-1]
        reasons = [last.limitation] if last.limitation else []
        if truncated:
            reasons.append("History truncated at snapshot limit.")
        if shallow:
            reasons.append("Shallow repository; older history may be unavailable.")
        snapshots[-1] = Snapshot(last.sha, last.committed_at, last.digest,
                                 last.declarations, " ".join(reasons))
    return snapshots
