import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from dependencywitness.ai.agents.graph import run_investigation
from dependencywitness.ai.agents.tools.domain_tools import (
    evaluate_package_semver_tool,
    search_compatibility_tool,
    search_git_history_tool,
    search_github_evidence_tool,
)
from dependencywitness.ai.exceptions import AIError
from dependencywitness.ai.indexing.index_manager import IndexManager
from dependencywitness.ai.ingestion.documents import make_document
from dependencywitness.ai.ingestion.repository import (
    classify_repo_file,
    ingest_repository_files,
)
from dependencywitness.ai.models.embeddings import LocalHashEmbeddings
from dependencywitness.ai.models.provider import GenerationRequest, GenerationResponse
from dependencywitness.cli import app


class _MockProvider:
    name = "mock"

    def is_available(self) -> bool:
        return True

    def list_models(self):
        return []

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        return GenerationResponse(
            model=request.model,
            text=json.dumps(
                {
                    "answer": "Grounded summary.",
                    "citations": [],
                    "limitations": [],
                    "evidence_sufficient": True,
                }
            ),
        )


def test_classify_repo_file_covers_supported_and_excludes_sensitive():
    assert classify_repo_file("README.md") == ("documentation", "markdown")
    assert classify_repo_file("CHANGELOG.md") == ("release_note", "markdown")
    assert classify_repo_file("package.json") == ("manifest", "json")
    assert classify_repo_file("pnpm-lock.yaml") == ("manifest", "yaml")
    assert classify_repo_file("src/index.ts") == ("source_code", "typescript")
    assert classify_repo_file("logs/build.log") == ("execution_log", None)
    assert classify_repo_file(".env") is None
    assert classify_repo_file(".env.local") is None
    assert classify_repo_file("certs/server.pem") is None
    assert classify_repo_file("dist/bundle.min.js") is None
    assert classify_repo_file("assets/logo.png") is None


def test_ingest_repository_files_filters_redacts_and_blocks_traversal(tmp_path: Path):
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "node_modules" / "dep").mkdir(parents=True)
    (repo / "README.md").write_text("# Demo\ntoken=topsecretvalue999\n", encoding="utf-8")
    (repo / "CHANGELOG.md").write_text("## 2.0.0\nBreaking router change\n", encoding="utf-8")
    (repo / "package.json").write_text('{"name":"demo","version":"2.0.0"}', encoding="utf-8")
    (repo / "src" / "app.ts").write_text("export function run() { return 1; }", encoding="utf-8")
    (repo / "build.log").write_text("ERROR failed test", encoding="utf-8")
    (repo / ".env").write_text("API_KEY=must_not_be_indexed", encoding="utf-8")
    (repo / "binary.js").write_bytes(b"abc\x00def")
    (repo / "node_modules" / "dep" / "index.js").write_text("module.exports = {}", encoding="utf-8")

    docs = ingest_repository_files(repo, investigation_id="inv-repo")
    paths = {doc.file_path for doc in docs}
    assert paths == {"README.md", "CHANGELOG.md", "package.json", "src/app.ts", "build.log"}

    readme = next(d for d in docs if d.file_path == "README.md")
    assert "topsecretvalue999" not in readme.content
    assert "[REDACTED]" in readme.content

    with pytest.raises(AIError, match="relative"):
        ingest_repository_files(repo, investigation_id="inv-repo", selected_paths=["/etc/passwd"])
    with pytest.raises(AIError, match="escapes root|does not exist"):
        ingest_repository_files(repo, investigation_id="inv-repo", selected_paths=["../outside.md"])


def test_cli_ai_index_repo_end_to_end(tmp_path: Path):
    repo = tmp_path / "sample-repo"
    repo.mkdir()
    (repo / "README.md").write_text("# Sample\nExpress 5 migration notes\n", encoding="utf-8")
    idx_dir = tmp_path / "idx"
    runner = CliRunner()
    res = runner.invoke(
        app,
        [
            "ai",
            "index",
            "--repo",
            str(repo),
            "--index-id",
            "sample-idx",
            "--index-dir",
            str(idx_dir),
            "--use-hash-fallback",
        ],
    )
    assert res.exit_code == 0, res.output
    assert "Indexed sample-idx: docs=1" in res.stdout


def test_evaluate_package_semver_tool():
    assert evaluate_package_semver_tool("4.19.2", "^4.17.1")["satisfies"] is True
    assert evaluate_package_semver_tool("5.0.0", "^4.17.1")["satisfies"] is False
    assert evaluate_package_semver_tool("0.2.3", "^0.2.0")["satisfies"] is True
    assert evaluate_package_semver_tool("0.3.0", "^0.2.0")["satisfies"] is False
    assert evaluate_package_semver_tool("1.2.9", "~1.2.3")["satisfies"] is True
    assert evaluate_package_semver_tool("1.3.0", "~1.2.3")["satisfies"] is False
    assert evaluate_package_semver_tool("2.0.0", ">=2.0.0")["satisfies"] is True
    assert evaluate_package_semver_tool("not-a-semver", "^1.0.0")["reason"] == "invalid_version"


def test_domain_tools_and_complex_graph_tool_wiring(tmp_path: Path):
    manager = IndexManager(tmp_path / "tools-idx", LocalHashEmbeddings())
    docs = [
        make_document(
            document_id="d-finding",
            content="Finding: router compatibility failure in candidate 5.0.0",
            source_type="finding",
            investigation_id="inv-1",
        ),
        make_document(
            document_id="d-commit",
            content="Commit abcdef: update package.json router migration",
            source_type="git_commit",
            investigation_id="inv-1",
        ),
        make_document(
            document_id="d-release",
            content="Release notes: Express 5 router breaking change",
            source_type="release_note",
            investigation_id="inv-1",
        ),
    ]
    manager.index_documents("idx-tools", "inv-1", [d for d in docs if d is not None])

    assert any(
        "d-finding" in h.chunk_id
        for h in search_compatibility_tool(manager, "idx-tools", "router")
    )
    assert any(
        "d-commit" in h.chunk_id
        for h in search_git_history_tool(manager, "idx-tools", "router")
    )
    assert any(
        "d-release" in h.chunk_id
        for h in search_github_evidence_tool(manager, "idx-tools", "router")
    )

    events: list[dict] = []
    state = run_investigation(
        question="Compare router migration failure and history across repositories",
        index_id="idx-tools",
        manager=manager,
        provider=_MockProvider(),
        model="mock-local",
        on_event=lambda name, payload: events.append({"event": name, **payload}),
    )
    assert state.status == "completed"
    tool_names = {r["tool"] for r in state.tool_results}
    assert tool_names == {
        "search_compatibility_tool",
        "search_git_history_tool",
        "search_github_evidence_tool",
    }
    started_tools = {e["tool"] for e in events if e["event"] == "tool_started"}
    assert started_tools == tool_names


def test_graph_invokes_semver_tool_when_version_and_range_present(tmp_path: Path):
    manager = IndexManager(tmp_path / "semver-idx", LocalHashEmbeddings())
    doc = make_document(
        document_id="d-semver",
        content="express package manifest declaration ^4.17.1",
        source_type="manifest",
        investigation_id="inv-s",
    )
    assert doc is not None
    manager.index_documents("idx-semver", "inv-s", [doc])

    state = run_investigation(
        question="Does express 4.19.2 satisfy ^4.17.1 in this migration?",
        index_id="idx-semver",
        manager=manager,
        provider=_MockProvider(),
        model="mock-local",
    )
    assert state.status == "completed"
    semver_results = [r for r in state.tool_results if r["tool"] == "evaluate_package_semver_tool"]
    assert len(semver_results) == 1
    assert semver_results[0]["result"]["satisfies"] is True
