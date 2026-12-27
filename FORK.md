# Fork

This project is a downstream fork of [microsoft/FreeHand](https://github.com/microsoft/FreeHand).

## Relationship

- Upstream repository: https://github.com/microsoft/FreeHand
- Upstream branch: `main`
- Downstream repository: https://github.com/bazoocaze/oh-my-freehand
- Downstream branch: `main`

The goal of this fork is to maintain personal fixes, improvements, and extensions independently of upstream PR acceptance.

## Development Workflow

- Keep `main` usable and based on the latest upstream version that has been integrated and tested.
- Prefer isolated extensions and minimal modifications to upstream-owned code whenever practical.
- Trivial, low-risk changes can be committed directly to `main`, including documentation updates, typos, and obvious small fixes.
- Use short-lived branches for substantial features, complex bug fixes, refactoring, and experimental work:
  - `feat/<name>` — new features.
  - `fix/<name>` — bug fixes.
  - `refactor/<name>` — refactoring.
  - `exp/<name>` — experiments.
- Keep commits small, focused, and logically independent.
- Separate downstream-specific changes from upstream-derived changes whenever practical.
- Avoid unrelated formatting or refactoring in upstream-owned files.
- Preserve meaningful commit history; avoid squashing independent changes.

When a branch change is ready, merge it into `main`, preferably using `--no-ff`, run relevant checks, and push to `origin`.

## Synchronizing Upstream

The upstream remote is the source of truth for the original project. Never push downstream changes to it.

Typical synchronization procedure:

```bash
git fetch upstream
git switch main
git merge --no-ff upstream/main
```

Resolve conflicts deliberately, review the resulting diff, and run relevant tests before publishing:

```bash
git push origin main
```

Prefer merge over rebase for upstream synchronization. This preserves both upstream and downstream history without rewriting published commits.

Do not merge upstream updates blindly. Pay particular attention to conflicts involving prompts, tools, agent behavior, configuration, and harness internals.

## Commit Message Conventions

Use conventional prefixes to make the history easier to inspect:

- `feat:` — downstream feature.
- `fix:` — downstream bug fix.
- `refactor:` — downstream refactoring.
- `docs:` — documentation.
- `test:` — tests.
- `sync:` — upstream synchronization.

Keep upstream commits unchanged. Do not rewrite their history.

## Tracking Downstream Differences

Document significant intentional deviations from upstream in [FORK-FEATURES.md](FORK-FEATURES.md).

## Bundled Skills

Downstream bundled skills live in `src/freehand/omfh/skills/<name>/` and are included in the package through
`[tool.setuptools.package-data]` (`omfh/skills/*/SKILL.md`, `omfh/skills/*/*.py`).

`session.skill_dirs()` exposes that directory as the lowest-precedence `bundled` source, so shared
(`~/.agents/skills`), personal (`~/.freehand/skills` or `$FREEHAND_HOME/skills`), and trusted project skills override
a bundled skill with the same name. They appear in `freehand skills` and in the Settings skills page as
"Bundled with Freehand (read-only)".

Each skill is a directory with a `SKILL.md` and optional helper scripts beside it; scripts must not assume a
workspace-relative `skills/...` path. Keep the packaged copy and `tests/test_bundled_skills.py` in sync when changing
a bundled skill.

## Releases

Version downstream releases independently.

When practical, record the upstream commit or release on which each downstream release is based, allowing versions to be reproduced and compared later.

