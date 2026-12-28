# Third-Party Notices

DependencyWitness is licensed under the MIT License (see `LICENSE`).

This project uses open-source dependencies installed by users via `pnpm` and `uv` lockfiles. Key license notices:

- **JavaScript / TypeScript (`apps/web`)**: Direct dependencies include React (`MIT`), AJV / ajv-formats (`MIT`), and `semver` (`ISC`). Transitive npm dependencies include `MIT`, `Apache-2.0`, `BSD`, `ISC`, `BlueOak-1.0.0`, `Python-2.0`, and `CC-BY-4.0` data packages (retain upstream attribution notices if bundling `dist/` with third-party data).
- **Python (`engine`)**: Core dependencies are `typer` (`MIT`) and `jsonschema` (`MIT`). The `jsonschema[format]` extra (which transitively pulled `rfc3987` GPLv3+ and `fqdn` MPL-2.0) has been **removed** in favor of explicit stdlib `date-time` and `uri` format checks in `engine/src/dependencywitness/contracts.py`.
- **Optional AI dependencies (`engine --extra ai`)**: Installed only when users explicitly run `uv sync --extra ai`. Users should review upstream licenses for `pydantic`, `numpy`, `langchain-core`, `langgraph`, `faiss-cpu`, `sentence-transformers`, `fastapi`, `uvicorn`, and any locally downloaded Ollama or embedding models before redistributing bundled images.

For automated inventory details, see `docs/LICENSE_AUDIT.md`. This file is informational and not formal legal advice.
