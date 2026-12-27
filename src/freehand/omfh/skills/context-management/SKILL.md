---
name: context-management
description: Context management - measure, prune and keep the model's editable transcript lean. Read when the context is larger than 150K tokens or above 70% of the maximum.
---

# Context management

Your context is your working memory. Freehand leaves it model-managed by
default: you decide what stays in it and can edit it directly.

The companion scripts `context_report.py` and `context_prune.py` live in the
same directory as this `SKILL.md`. In the commands below, replace
`<skill-dir>` with that directory's full path (shown next to this skill in
the session's `<skills>` list).

## When to act

The harness appends one note after every turn:

    [harness] turn N | context X / Y tokens | total in ... | ... elapsed

Act when `X` is larger than 300K tokens or above **70% of `Y`** (the model's window).
Do not wait for "context full" — a
full context fails the call, and auto-compaction (if enabled) is lossy and
costs an extra model call.

## What you control

`transcript.json` is the exact list of items sent to the model. It lives at
`$FREEHAND_SESSION/transcript.json` (the bash tool sets `FREEHAND_SESSION` to
this session's directory). Freehand rewrites it after every turn and adopts
an edited version before the next model call; if the API rejects it, the edit
is reverted and the error is shown. The framework keeps the session log
separately, so pruning the transcript does not lose history for the person —
only for the model.

## Process

1. **Persist state first.** Before removing anything, write what must
   survive to disk: current plan, decisions, constraints, file paths already
   changed, findings and open questions — a small notes file in the working
   directory (or the task's deliverable). Anything not on disk can be
   forgotten safely only because it is written down somewhere.
2. **Measure.** List the largest items and, with `--turns`, the real user turns
   (the scripts live next to this SKILL.md):

       python3 <skill-dir>/context_report.py "$FREEHAND_SESSION/transcript.json" --turns

   If `FREEHAND_SESSION` is not set, pass the transcript path as the
   argument. Output is TSV: a summary line (`chars`, `approx_tokens`); with
   `--turns`, one row per real user turn (`turn<TAB>start<TAB>items<TAB>chars<TAB>suffix_chars<TAB>suffix_tokens<TAB>preview`
   — suffix is what keeping that turn and the ones after costs); then one
   `chars<TAB>index<TAB>label<TAB>preview` row per largest item (`--top N`
   changes how many), and a final `by_type` line. JSON chars / 4 is a rough
   token estimate for English. Use this measurement to choose the plan in
   step 3: `suffix_tokens` is what `--keep-last-turns N` costs, and the
   largest items show whether a large old item needs a manual cut.
3. **Prune — the model decides the plan, the script executes it.** After
   persisting state and measuring (step 2), you choose what stays: how many
   turns to keep intact (from `--turns`/`suffix_tokens`), whether old final
   answers stay, and whether a large old item needs a manual cut. The script
   does not decide by itself — `--keep-last-turns N` is required (it errors
   if omitted), and the defaults below are only the baseline that the flags
   refine. Confirm the plan before writing:

       python3 <skill-dir>/context_prune.py "$FREEHAND_SESSION/transcript.json" --keep-last-turns 2 --dry-run
       # read the printed plan (real_user/answers/tail_from, dropped, sizes);
       # adjust N or other flags if it does not match your decision, then:
       python3 <skill-dir>/context_prune.py "$FREEHAND_SESSION/transcript.json" --keep-last-turns 2

   Given N, the baseline plan keeps item 0 (initial context/instructions),
   every real user message (not `[harness]` notes), assistant final answers
   (text, no tool calls), and the last N real user turns intact; outside that
   tail it strips reasoning (`--keep-old-reasoning` disables) and drops old
   intermediate tool calls/results, harness notes and leftovers.
   `--keep-first K` protects more initial items;
   `--no-final-answers` stops keeping old answers. A call/result pair is
   always kept or removed together (the kept set is closed over pairs).
   Before writing, the script re-reads the current file, recomputes the turn
   boundary, validates the current transcript and the resulting one (refusing
   to write if the current transcript already has an orphaned
   `tool_use`/`tool_result`, `function_call`/`function_call_output` or
   `tool_calls`/`tool_call_id` pair; it understands openai-chat, anthropic and
   openai-responses transcript shapes), writes a timestamped sibling backup
   (`transcript.before-prune-<when>.json`, or `--backup PATH`, which refuses
   to overwrite an existing file; `--no-backup` disables) and replaces the
   file atomically.
   `--dry-run` prints the plan and before/after sizes without writing;
   `--validate-only` only checks the current transcript. For a cut the plan
   does not cover (e.g. shortening one long old tool output to a few relevant
   lines), edit with your own small script and follow the rules below.

   Good targets:
   - old tool outputs that are no longer needed: full directory listings,
     superseded file reads, verbose logs, failed attempts, repeated output;
   - long outputs reducible to the few relevant lines (error, match, diff
     hunk) or to a note like `output saved in /tmp/x; key: ...`;
   - old reasoning/thinking blocks and intermediate chatter with no bearing
     on the current task.
   Keep:
   - the initial task statement, the person's constraints and the
     AGENTS.md/skill rules (first messages);
   - decisions, current plan, files changed, evidence for conclusions, test
     results, and anything the person is waiting on;
   - the last 2–3 turns and the most recent tool calls intact, so the work
     in progress stays coherent.
   Validity rules (when editing by hand):
   - top level stays `{"items": [...]}` (or the bare list, if that is what
     the session uses) with the same item schema;
   - remove a `function_call` and its matching `function_call_output`
     together (equally `tool_use`/`tool_result` in Anthropic/Chat format) —
     never leave one side orphaned; `context_prune.py --validate-only`
     checks this;
   - never drop the system prompt or edit the tool definitions;
   - re-read the transcript just before rewriting: the framework rewrites it
     after every turn, so start from the current file.
4. **Keep it lean from now on** so the next prune is rarer:
   - filter output at the source: `head`, `tail`, `grep -n`, `sed -n A,Bp`,
     `wc -l`; redirect big output to a temp file and read only the relevant
     part;
   - never re-read a large file whole — grep or read line ranges;
   - delegate broad exploration or independent heavy work to a sub-agent
     (see the `sub-agents` skill): its session context stays out of yours,
     only the deliverable comes back;
   - don't echo long file contents or command output in your replies.

## Undo / recovery

The pre-edit transcript is kept by Freehand (`<session>/.state/transcript.last_good.json`
and `log/outputs/` archives), and `context_prune.py` leaves its own
timestamped backup next to `transcript.json` (`transcript.before-prune-<when>.json`).
If an edit is rejected, the error appears in
the harness notes and the previous transcript is used — re-read the file and
retry with a smaller, schema-preserving change.

## Verification

After the edit, the next harness line shows the new `context` size; run
`context_report.py` before and after to confirm the drop, and
`context_prune.py TRANSCRIPT --validate-only` to confirm pairing. A successful
edit never removes information you still need — if the next turn finds
something missing, read it back from disk (or the session log), don't re-dump
it whole.
