"""Deterministic test doubles. These do not verify real container isolation."""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from dependencywitness.isolation import (
    ContainerOutcome,
    ContainerSpec,
    IsolationError,
)


def outcome(
    status: str = "exited",
    exit_code: int | None = 0,
    *,
    stdout: bytes = b"",
    stderr: bytes = b"",
    stdout_truncated: bool = False,
    stderr_truncated: bool = False,
    container_cleanup: str = "verified_absent",
    cleanup_failures: tuple[str, ...] = (),
) -> ContainerOutcome:
    return ContainerOutcome(
        status, exit_code, stdout, stderr, stdout_truncated, stderr_truncated,
        container_cleanup, cleanup_failures,
    )


class FakeRuntime:
    name = "docker"
    version_value = "fake-1.0"
    digest = "sha256:" + "a" * 64

    def __init__(
        self,
        command_outcomes: list[ContainerOutcome | Callable[[ContainerSpec], ContainerOutcome]] | None = None,
        *,
        preflight_failure: IsolationError | None = None,
        report_overrides: dict[str, Any] | None = None,
        canary_cleanup: str = "verified_absent",
        timeout_status: str = "timed_out",
        timeout_cleanup: str = "verified_absent",
        version_value: str | None = None,
        digest: str | None = None,
    ) -> None:
        self.command_outcomes = list(command_outcomes or [])
        self.preflight_failure = preflight_failure
        self.report_overrides = report_overrides or {}
        self.canary_cleanup = canary_cleanup
        self.timeout_status = timeout_status
        self.timeout_cleanup = timeout_cleanup
        if version_value is not None:
            self.version_value = version_value
        if digest is not None:
            self.digest = digest
        self.specs: list[ContainerSpec] = []
        self.preflight_calls = 0

    @property
    def experiment_specs(self) -> list[ContainerSpec]:
        return [s for s in self.specs if not s.name.startswith("dw-preflight-")]

    def version(self) -> str:
        if self.preflight_failure is not None and self.preflight_failure.args == (
            "isolation_runtime_unavailable",
        ):
            raise self.preflight_failure
        return self.version_value

    def image_digest(self, image: str) -> str:
        if self.preflight_failure is not None and self.preflight_failure.args == (
            "isolation_image_unavailable",
        ):
            raise self.preflight_failure
        return self.digest

    def _canary_report(self, spec: ContainerSpec) -> dict[str, Any]:
        report: dict[str, Any] = {
            "probe": "dependencywitness-preflight-v1",
            "uid": 65532,
            "capEff": "0" * 16,
            "noNewPrivs": "1",
            "rootWritable": False,
            "rootWriteCode": "EROFS",
            "tmpWritable": True,
            "workspaceWrite": True,
            "interfaces": ["lo"],
            "loopbackOnly": True,
            "dockerSocketAbsent": True,
            "envKeys": sorted(["PATH", "HOSTNAME", "NODE_VERSION", *spec.env.keys()]),
            "memoryMax": str(spec.memory_mb * 1024 * 1024),
            "memorySwapMax": "0",
            "cpuMax": f"{round(spec.cpus * 100000)} 100000",
            "pidsMax": str(spec.pids_limit),
        }
        report.update(self.report_overrides)
        return report

    def run(self, spec: ContainerSpec) -> ContainerOutcome:
        self.specs.append(spec)
        script = " ".join(spec.argv)
        if "dependencywitness-preflight-v1" in script:
            self.preflight_calls += 1
            if self.preflight_failure is not None:
                raise self.preflight_failure
            match = re.search(r"/workspace/\.dw-preflight-token', \"([0-9a-f]+)\"", script)
            if match:
                (spec.workspace / ".dw-preflight-token").write_text(match.group(1), encoding="utf-8")
            payload = json.dumps(self._canary_report(spec)).encode() + b"\n"
            return outcome(
                "exited", 0, stdout=payload, container_cleanup=self.canary_cleanup,
            )
        if spec.argv == ("node", "-e", "setInterval(() => {}, 1000);"):
            return outcome(
                self.timeout_status,
                None if self.timeout_status != "exited" else 0,
                container_cleanup=self.timeout_cleanup,
            )
        if spec.cancel_event is not None and spec.cancel_event.is_set():
            return outcome("cancelled", None)
        if self.command_outcomes:
            scripted = self.command_outcomes.pop(0)
            if callable(scripted):
                return scripted(spec)
            return scripted
        return outcome()
