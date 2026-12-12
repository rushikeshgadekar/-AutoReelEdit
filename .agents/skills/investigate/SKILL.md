---
name: investigate
description: >-
  Token-efficient codebase exploration workflow for AutoReel Studio.
  Use when locating symbols, tracing pipeline stages, or answering architecture questions.
---

# Investigate Workflow (Low-Token)

1. Read `memory/current-state.md` and `docs/file-index.md` instead of listing directories.
2. Check `docs/architecture.md` or `docs/api-contracts.md` for stage flow and signatures.
3. Search with `Select-String` on root `*.py` files only (skip `venv/`, `hyperframes_engine/node_modules/`, `output/`).
4. Read only the matched function slice (`StartLine`/`EndLine` <= 120 lines).
5. Report exact file paths, line numbers, and observed symbols only.
