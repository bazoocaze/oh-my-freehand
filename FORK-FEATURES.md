# Fork Features

Features and changes in this Freehand fork that differ from upstream `microsoft/FreeHand`:

- **OpenCode Go provider preset** — Built-in `opencode-go` provider for `https://opencode.ai/inference/go/openai/v1`: sends the required `x-opencode-session` header on requests, filters the OpenCode model list to usable chat models, and resolves the API key from OpenCode's `auth.json`.
- **OpenCode key login** — `freehand login opencode-go` (and `/login` → OpenCode Go) detects the key already stored in OpenCode's `auth.json`, skips the key prompt, saves no copy, and points new sessions at OpenCode Go.
- **Bash background execution** — The `bash` tool accepts `background: true` in interactive sessions: runs the command detached, returns the pid and log path immediately, and wakes the session when it finishes with exit code, duration, and log tail; replay and export show it as a background result. Headless sessions reject it.
- **Cache-friendly session prompt** — The system prompt names the editable transcript as `$FREEHAND_SESSION/transcript.json` instead of the absolute per-session path, so identical initial prompts in the same workspace and model share a prefix and can hit the provider prompt cache across sessions.

## Bundled Skills

The package ships three downstream skills under [src/freehand/omfh/skills/](src/freehand/omfh/skills/). They are offered to the model in every
session (and listed by `freehand skills`) with the lowest precedence: shared, personal, and trusted project skills
override a bundled skill with the same name. Settings shows them as "Bundled with Freehand (read-only)".

- **[context-management](src/freehand/omfh/skills/context-management/SKILL.md)** — Measures the session transcript and prunes it when the context grows too large, using the companion scripts `context_report.py`, `context_prune.py`, and `context_lib.py` from the skill's own directory.
- **[make-skills](src/freehand/omfh/skills/make-skills/SKILL.md)** — Explains Freehand's `SKILL.md` format, discovery order (including the bundled scope), and checklist for creating or editing skills.
- **[sub-agents](src/freehand/omfh/skills/sub-agents/SKILL.md)** — Orchestrates isolated headless sub-agent sessions with a task mailbox, structured verdicts, and review gates, using the companion `subagent.py`; background fan-out uses the `bash` tool's `background: true`.

## Dev Tooling

- **Parallel test runs** — `pytest-xdist` is part of the `dev` extra (`pyproject.toml` and `uv.lock`), so the core suite can run as `pytest -q --suite=core -n 8` (about 6x faster than serial; 16 workers saturate the box and make the timer-sensitive terminal-UI tests flaky).

## Rules For Editing This File

- Do not turn this file into a commit-by-commit changelog. Git history is the source of that information.

