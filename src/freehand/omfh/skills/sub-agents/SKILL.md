---
name: sub-agents
description: Orchestrate sub-agents - isolated worker sessions, task mailbox, structured verdicts and review gates. Use when delegating work to one or more sub-agents.
---

# Sub-agents in Freehand

A generic sub-agent system built on Freehand's headless mode. Each
sub-agent is a `freehand -p` process with its own session — transcript,
context and history isolated from the orchestrator's. The `subagent.py`
next to this file handles the mechanical parts (task dir, message
composition, decisions). No external dependencies: Python stdlib + bash +
files.

## Principles

1. **Context isolation** — the heavy work happens in the sub-agent's
   session; only the structured deliverable comes back to the orchestrator. The orchestrator's window
   is not spent on delegated work.
2. **Full delegation** — if a task was delegated, the analysis is done by the
   sub-agent. The orchestrator does not do the work in parallel nor "take a peek" at the target; it reads and integrates the deliverable.
3. **Roles defined by the spec** — what a sub-agent may do (read,
   write, issue a verdict) is written in the task statement, not in
   configuration.
4. **State in files** — specs, deliverables and verdicts live in the
   task dir (resolved as below); important state is always recoverable
   from disk.

## Entrypoint: one message

Conceptually, the entrance of a sub-agent execution is a **single text
message** passed to `freehand -p`. Everything else is an option around
it: model, blocking/background, where stdout/stderr are captured. The
wrapper only does the mechanical parts of delivering that message.

## Primitive: the wrapper

`SA` = the `subagent.py` sitting next to this file.

    python3 "$SA" run --spec spec.md           # template file; also --stdin / --text '...'
    python3 "$SA" run --task task-02 ...       # explicit task dir, skips numbering
    python3 "$SA" run --dry-run ...            # print decisions + composed message, run nothing
    python3 "$SA" alloc                        # only resolve + create the task dir
    python3 "$SA" send --session <ID> 'msg'    # multi-turn: freehand --resume
    python3 "$SA" verdict task-NN              # parse result.md; exit 0/1/2

Blocking run (the next step depends on the result) is the default.
Background launch (fan-out, several in parallel): pass the same `run`
command to the `bash` tool with `background: true` instead of
`nohup ... &`:

    bash ( { "command": "python3 \"$SA\" run --spec ...",
             "background": true } )

It returns at once with the pid and the log path; the orchestrator session is
woken when the command finishes (exit code, duration, tail of its log), so
there is no polling. While the orchestrator is busy the wake arrives at its
next step; when idle it starts a turn. Launch every fan-out call first, then
consume the wakes and read each task dir's `stdout.txt` / `result.md`.
`stderr.log` still fills up with activity while it runs; `stdout.txt` only
receives the final summary, when it finishes. The flag is only available in
interactive sessions — a headless run refuses it, where `nohup ... &` is the
fallback.

Each command prints **one JSON line of decisions** (`run`/`alloc`/`verdict`
→ stdout; `send` → stderr, because freehand's summary owns stdout):

    {"task_dir":".../sub-agents/task-01","base":"freehand_session",
     "spec_file":"...","stdout":"...","stderr":"...",
     "session_id":"...","duration_s":142,"exit":0}

Read the paths from that line — never re-derive them by hand.

### Message composition

The wrapper feeds the message to `freehand -p -` via stdin (no shell
quoting). Two mechanisms point the sub-agent at its task dir; both are
resolved by the wrapper, so a spec never needs to know the task dir
beforehand:

- **footer (always appended)** — `---` + `TASK_DIR=<absolute path>`;
- **placeholder** — every `{{TASK_DIR}}` in the spec template is replaced
  by the absolute path.

### Notes

- Each run creates a new session (visible in `freehand sessions list`);
  the wrapper returns its id as `session_id`. Full activity stays in the
  session's transcript.
- Multi-turn with the same sub-agent: `send --session <ID> 'msg'` (i.e.
  `freehand -p "msg" --resume <ID>`).
- Fork to experiment without touching the original: `freehand --fork
  --resume <ID>`.
- Model per role: `run --model <slug>` — only when the user or role
  requires a different model (strong model for the orchestrator, another
  one for reviewers).

### Raw primitive (fallback)

If the wrapper is unavailable, the primitive is the same by hand — put
absolute paths in the spec yourself:

    t0=$(date +%s)
    freehand -p "$(cat spec.md)" > stdout.txt 2> stderr.log
    t1=$(date +%s)   # duration: $((t1-t0)) s

### Defaults

- **Run mode** — unless the user says otherwise, use the blocking run (the
  orchestrator waits for the result). Background/fan-out is opt-in; when
  chosen, launch with the `bash` tool's `background: true`.
- **Model** — unless the user says otherwise, use the same model as the
  orchestrator. For a **reviewer** sub-agent with no
  model specified by the user, ask before launching with a numbered list:
  option 1 "same model" + 5 different slugs from `freehand models`, and let
  the user pick.

## Task dir (resolution)

The wrapper resolves it; the rules, for reference:

1. **Base** — `${FREEHAND_SESSION}/sub-agents` when the env var is set
   **and** the dir is writable (probe: mkdir + create a file); otherwise
   `.agents/` in the workdir. `base` in the decisions JSON says which one
   was used (`freehand_session` | `agents_fallback`).
2. **Per task** — writability is probed again for the task dir itself
   (creating it and files in it); if it fails, that task goes to the other
   base. Never mix the two bases inside one task.
3. **Numbering** — `task-NN` is per base when the session dir is used; in
   the fallback it scans **both** locations, so a number is never reused
   across them.
4. **Record it** — write the resolved base (from the decisions JSON) into
   the task file/journal at every gate, so state is recoverable at any
   moment.
5. **Paths** — the task dir reaches the sub-agent only inside the message
   (footer + `{{TASK_DIR}}`), always absolute.

## Mailbox (directory layout)

    task-NN/                 # created under the resolved base
      spec.md                # the template as written, before substitution
      stdout.txt             # sub-agent's final summary
      stderr.log             # activity (fills while it runs)
      result.md              # structured deliverable; format defined in the spec

    base (primary)  = ${FREEHAND_SESSION}/sub-agents/   # outside the repo
    base (fallback) = .agents/ in the workdir           # when primary is unusable

## Keeping the task dir out of git

Only relevant when the **fallback** put a task dir inside the repo
(`.agents/task-NN/`). Tasks under `${FREEHAND_SESSION}/sub-agents/` live
outside the repository — nothing to ignore.

The mailbox is local working state: **never commit a task dir**. Ignore only
the task dirs (`.agents/task-*/`), not the whole `.agents/` — the user may
keep other things there. When the fallback is in use in a git repo:

- Ignore them locally, without committing anything:
  `echo '.agents/task-*/' >> .git/info/exclude` (this clone only) or add
  `.agents/task-*/` to the global ignore (`git config --global
  core.excludesFile`). If the project wants it shared, add `.agents/task-*/`
  to the versioned `.gitignore` — as an orchestrator/human commit, not a
  sub-agent one.
- Already tracked by accident: `git rm -r --cached .agents/task-NN` and
  commit the removal.
- State it in the spec: sub-agents must not stage, commit or push the task
  dir (or anything outside their scope). Only the orchestrator commits, and
  only the artifacts the spec allows.

## Roles

| Role | Access | Expected output |
|---|---|---|
| Executor | read + write within the scope defined in the spec | `result.md` with the deliverable |
| Reviewer | read-only on artifacts + only its own verdict file | structured verdict |
| Explorer/analyst | read-only on the target | descriptive `result.md` |

### Verdict (format for reviewers)

    VERDICT: APPROVE | REVISE
    ISSUES:
    - [location] description of the problem and suggested fix

Parse it with `python3 "$SA" verdict task-NN` (exit 0 = APPROVE, 1 =
REVISE, 2 = missing/unparseable). The gate is deterministic: `APPROVE`
moves on; `REVISE` → the orchestrator fixes and
re-reviews, with an iteration cap (suggestion: 3) and escalation to the human if it does not
converge.

## Patterns

- **Fan-out/fan-in** — N independent sub-tasks in parallel, each launched with
  the `bash` tool's `background: true`; the orchestrator collects the wakes and
  integrates the deliverables. Cap concurrency at the local inference machine's capacity.
- **Pipeline with gates** — sequential stages; a reviewer with a verdict at each gate; only moves on when approved.
- **Supervisor** — a worker produces work (e.g.: a diff on a branch/worktree); a
  reviewer approves before integration/merge.

## Best practices

- **Time it in the orchestrator** — the wrapper reports `duration_s`; with
  the raw primitive use `date +%s` before/after each step — sub-agents do
  not know they are being timed. Table of times at the end.
- **Task file as journal** — when there is a task file, update it
  at every gate (not only at the end), recording the resolved task dir, so
  state is recoverable at any moment.
- **Reviewer with fresh context** — the reviewer does not see the orchestrator's session;
  it reviews only the artifacts. A different model from the executor breaks correlated blind spots.
- **Timeouts and retry** — every sub-agent has a timeout; on failure, re-launch with
  the same spec (the run is idempotent) or escalate to the human.
- **Worktrees for concurrent writes** — multiple executors in the same repo → one
  worktree/branch per worker; merge afterwards.
