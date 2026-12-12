---
name: implementation
description: >-
  Structured implementation workflow for adding or modifying features in AutoReel Studio
  while preserving Gradio UI wiring, NVENC safety, and low token usage.
---

# Implementation Workflow

1. Read `docs/file-index.md` and `docs/api-contracts.md` for the modules you will touch.
2. Check `AGENTS.md` guardrails (`cancel_event`, `GPU_SAFE_MODE`, FFmpeg codec rules).
3. Keep `app.py` UI inputs in lockstep with `run_studio(...)` parameter order and `generate_btn.click(inputs=[...])`.
4. Keep heavy optional stages (`hyperframes`, `faster-whisper`, `sfx`) skippable so default fast `-c:v copy` muxing stays intact when disabled.
5. Verify after final edit:
   - `.\venv\Scripts\python.exe -m py_compile ...`
   - `.\venv\Scripts\python.exe tests\smoke_test.py`
6. Update `memory/current-state.md` and `docs/api-contracts.md` if contracts changed.
