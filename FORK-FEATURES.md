# Fork Features

Features and changes in this Freehand fork that differ from upstream `microsoft/FreeHand`:

- **OpenCode Go provider preset** — Built-in `opencode-go` provider for `https://opencode.ai/inference/go/openai/v1`: sends the required `x-opencode-session` header on requests, filters the OpenCode model list to usable chat models, and resolves the API key from OpenCode's `auth.json`.
- **OpenCode key login** — `freehand login opencode-go` (and `/login` → OpenCode Go) detects the key already stored in OpenCode's `auth.json`, skips the key prompt, saves no copy, and points new sessions at OpenCode Go.
- **Bash background execution** — The `bash` tool accepts `background: true` in interactive sessions: runs the command detached, returns the pid and log path immediately, and wakes the session when it finishes with exit code, duration, and log tail; replay and export show it as a background result. Headless sessions reject it.

## Rules For Editing This File

- Do not turn this file into a commit-by-commit changelog. Git history is the source of that information.

