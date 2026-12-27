---
name: make-skills
description: How Freehand skills work and the SKILL.md format - use when creating, editing or debugging a skill.
---

# Make Skills

How skills work in Freehand and the exact file format. Use this when creating
or editing a skill.

## What a skill is

A skill is reusable instructions for the agent: a directory with a single
`SKILL.md`. Only its `name` and `description` are sent to the model at session
start; the full file is read on demand (progressive disclosure). Keep the
description accurate — it is what decides when the skill gets used.

## File format

A skill lives at `<skills-root>/<skill-name>/SKILL.md`:

    ---
    name: my-skill
    description: One concise line - what it does and when to use it.
    ---

    # My Skill

    (instructions in markdown; the model reads this file and follows it)

Frontmatter rules (the only YAML Freehand parses):

- The file MUST open with a `---` line, closed by another `---`; without the
  opening `---` nothing is parsed (name falls back to the directory name).
- `name:` — used in listings and invocations; default: the directory name.
- `description:` — truncated to 500 chars; keep it concise.
- Values may be quoted, or run over indented lines after `>` or `|`.
- Optional: `disable-model-invocation: true` keeps the skill out of the model's
  context while leaving it available to the person as a slash command.

## Where skills are looked for (in increasing order of precedence)

1. Bundled with Freehand (read-only): inside the installed `freehand`
   package, under `omfh/skills/<name>/SKILL.md`.
2. Shared personal (always): `~/.agents/skills/<name>/SKILL.md`.
3. Personal (always): `~/.freehand/skills/<name>/SKILL.md` (`$FREEHAND_HOME/skills`
   when a custom Freehand home is set).
4. Project (only in folders the person trusts), from the git root or cwd:
   - `<root>/.agents/skills/<name>/SKILL.md`
   - `<root>/.freehand/skills/<name>/SKILL.md`

A later skill with the same name replaces an earlier one.

## How a skill is used

- At session start the model is told where each skill's file is, with its
  name and description.
- When relevant, the model reads the `SKILL.md` and follows it; the person can
  also invoke it directly as a slash command (`/<name>`).
- Verify any new skill with `freehand skills` (run from the folder): the name
  must be followed by the description on the same line.

## Conventions in the oh-my-freehand repository

- Bundled skills live in `src/freehand/omfh/skills/<name>/` and ship with the
  package via `package-data`.
- Personal skills can be symlinked into `~/.freehand/skills/<name>` to keep the
  source in a project directory.

## Checklist for a new skill

1. `mkdir -p <skills-root>/<name>`; write `SKILL.md` opening with the `---`
   frontmatter.
2. Concise `description:` (what + when).
3. Body: imperative instructions, with concrete commands/examples where useful.
4. Put the directory in the desired scope (bundled, personal, shared or
   project).
5. Verify: `freehand skills` shows name + description; then test with a real
   task.
