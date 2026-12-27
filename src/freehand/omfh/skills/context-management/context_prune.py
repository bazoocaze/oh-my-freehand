#!/usr/bin/env python3
"""Prune a Freehand transcript.json with an explicit, validated plan.

Usage:
  context_prune.py TRANSCRIPT --keep-last-turns N [--keep-first K]
                   [--no-final-answers] [--keep-old-reasoning]
                   [--dry-run] [--validate-only]
                   [--backup PATH | --no-backup]

The model chooses the plan from context_report.py --turns (suffix_tokens
shows what N turns cost), confirms it with --dry-run, then applies it; N is
required, the script never picks how much to keep by itself.  Given N, the
baseline plan keeps item 0 (initial context), every real user message (not
[harness] notes), assistant final answers (text, no tool calls) and the last
N turns intact; old tool calls/results, [harness] notes and other intermediate
steps are dropped, and reasoning is stripped from kept old items.  Pairs are
kept/removed together.  The transcript is re-read and turn boundaries are
recomputed just before writing; the written file is validated, backed up and
replaced atomically.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import sys
import time
from pathlib import Path

from context_lib import (THINKING_TYPES, REASONING_KEYS, calls_and_results,
                         detect_format, is_final_answer, is_real_user,
                         validate_pairs)


def json_chars(value) -> int:
    return len(json.dumps(value, ensure_ascii=False))


def close_pairs(items: list, kept: set) -> list:
    """Keep both sides of every call/result pair that touches the kept set."""
    call_at: dict = {}
    result_at: dict = {}
    for i, it in enumerate(items):
        cs, rs = calls_and_results(it)
        for c in cs:
            call_at.setdefault(c, []).append(i)
        for r in rs:
            result_at.setdefault(r, []).append(i)
    added = []
    queue = list(kept)
    while queue:
        i = queue.pop()
        cs, rs = calls_and_results(items[i])
        for c in cs:
            for j in result_at.get(c, []):
                if j not in kept:
                    kept.add(j)
                    queue.append(j)
                    added.append((j, "result", c))
        for r in rs:
            for j in call_at.get(r, []):
                if j not in kept:
                    kept.add(j)
                    queue.append(j)
                    added.append((j, "call", r))
    return added


def strip_item(item: dict) -> tuple[int, bool]:
    """Strip reasoning from one item in place. Returns (chars removed, drop)."""
    before = json_chars(item)
    if item.get("type") == "reasoning":
        return before, True
    for key in REASONING_KEYS:
        item.pop(key, None)
    content = item.get("content")
    if isinstance(content, list):
        kept_blocks = [b for b in content if not (
            isinstance(b, dict) and b.get("type") in THINKING_TYPES)]
        if len(kept_blocks) != len(content):
            item["content"] = kept_blocks
    removed = before - json_chars(item)
    calls, results = calls_and_results(item)
    drop = (isinstance(item.get("content"), list) and not item["content"]
            and not calls and not results)
    return max(removed, 0), drop


def build_plan(items: list, keep_first: int, keep_last_turns: int,
               keep_answers: bool, strip_reasoning: bool) -> dict:
    n = len(items)
    starts = [i for i, it in enumerate(items) if is_real_user(it)]
    tail_start = None
    if starts and keep_last_turns > 0:
        tail_start = starts[max(0, len(starts) - keep_last_turns)]
    protected_tail = set(range(tail_start, n)) if tail_start is not None else set()

    finals = [i for i, it in enumerate(items) if is_final_answer(it)]
    kept = set(range(min(keep_first, n)))
    kept.update(starts)
    if keep_answers:
        kept.update(finals)
    kept.update(protected_tail)

    closures = close_pairs(items, kept)
    work = {i: json.loads(json.dumps(items[i])) for i in kept}
    stripped = 0
    stripped_chars = 0
    if strip_reasoning:
        for i in list(kept):
            if i in protected_tail:
                continue
            removed, drop = strip_item(work[i])
            if removed:
                stripped += 1
                stripped_chars += removed
            if drop:
                kept.discard(i)
                work.pop(i, None)
    new_items = [work[i] for i in sorted(kept)]
    return {
        "new_items": new_items,
        "starts": starts,
        "answers": len(finals) if keep_answers else 0,
        "tail_start": tail_start,
        "closures": closures,
        "stripped": stripped,
        "stripped_chars": stripped_chars,
        "errors": validate_pairs(new_items),
    }


def resolve_transcript(value: str | None) -> Path:
    raw = value or os.environ.get("FREEHAND_SESSION", "")
    if not raw:
        raise SystemExit("usage: context_prune.py TRANSCRIPT_PATH [options]")
    path = Path(raw).expanduser()
    if path.is_dir():
        path = path / "transcript.json"
    return path


def backup_path_for(path: Path) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    candidate = path.with_name(f"{path.stem}.before-prune-{stamp}{path.suffix}")
    n = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}.before-prune-{stamp}-{n}{path.suffix}")
        n += 1
    return candidate


def write_json_atomic(path: Path, data, items: list) -> None:
    if isinstance(data, dict):
        out = dict(data)
        out["items"] = items
    else:
        out = items
    tmp = path.with_name(f"{path.name}.tmp-{os.getpid()}")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False)
        try:
            os.chmod(tmp, stat.S_IMODE(path.stat().st_mode))
        except OSError:
            pass
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Prune a Freehand transcript.json with an explicit, validated plan.",
        allow_abbrev=False)
    ap.add_argument("transcript", nargs="?", help="transcript.json or its session directory "
                    "(default: $FREEHAND_SESSION)")
    ap.add_argument("--keep-last-turns", type=int, default=None, metavar="N",
                    help="REQUIRED: keep every item from the Nth-from-last real user turn "
                    "onward intact; choose N from context_report.py --turns")
    ap.add_argument("--keep-first", type=int, default=1, metavar="K",
                    help="always keep the first K items (default 1: the initial context)")
    ap.add_argument("--no-final-answers", dest="keep_answers", action="store_false",
                    help="do not keep old assistant final answers")
    ap.add_argument("--strip-old-reasoning", dest="strip_reasoning",
                    action="store_true", default=True,
                    help="strip reasoning from kept items outside the kept tail (default)")
    ap.add_argument("--keep-old-reasoning", dest="strip_reasoning",
                    action="store_false", help="keep reasoning on kept old items")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the plan and sizes without writing")
    ap.add_argument("--validate-only", action="store_true",
                    help="only validate call/result pairing of the current transcript")
    ap.add_argument("--backup", metavar="PATH", help="backup path (default: timestamped sibling)")
    ap.add_argument("--no-backup", dest="backup", action="store_const", const="")
    ap.set_defaults(backup=None)
    args = ap.parse_args()

    if args.keep_first < 0:
        ap.error("--keep-first must be >= 0")

    path = resolve_transcript(args.transcript)
    if not path.is_file():
        print(f"error: transcript not found: {path}", file=sys.stderr)
        return 2
    try:
        data, items = __import__("context_lib").load_transcript(path)
    except Exception as exc:
        print(f"error: cannot read {path}: {exc}", file=sys.stderr)
        return 2

    fmt = detect_format(items)
    if args.validate_only:
        errors = validate_pairs(items)
        print(f"{path}\titems={len(items)}\tformat={fmt}\t"
              f"validation={'ok' if not errors else 'FAILED'}")
        for e in errors:
            print(f"error: {e}")
        return 0 if not errors else 1

    if args.keep_last_turns is None:
        ap.error("--keep-last-turns N is required: choose N from context_report.py --turns "
                 "(the model decides the plan; this script only executes it)")
    if args.keep_last_turns < 1:
        ap.error("--keep-last-turns must be >= 1 (the current turn stays intact)")
    input_errors = validate_pairs(items)
    if input_errors:
        print(f"error: refusing to write {path}: the current transcript is invalid:")
        for e in input_errors:
            print(f"  {e}")
        return 1
    plan = build_plan(items, args.keep_first, args.keep_last_turns,
                      args.keep_answers, args.strip_reasoning)
    if plan["errors"]:
        print(f"error: refusing to write {path}: the edited transcript is invalid:")
        for e in plan["errors"]:
            print(f"  {e}")
        return 1

    before_chars = json_chars({"items": items}) if isinstance(data, dict) else json_chars(items)
    after_chars = json_chars({"items": plan["new_items"]}) if isinstance(data, dict) \
        else json_chars(plan["new_items"])
    print(f"{path}\tformat={fmt}\titems={len(items)} -> {len(plan['new_items'])}\t"
          f"chars={before_chars} -> {after_chars}\t"
          f"approx_tokens={before_chars // 4} -> {after_chars // 4}")
    print(f"plan: keep_first={min(args.keep_first, len(items))} "
          f"real_user={len(plan['starts'])} answers={plan['answers']} "
          f"keep_last_turns={args.keep_last_turns} "
          f"tail_from={plan['tail_start']} stripped_reasoning={plan['stripped']} "
          f"items (-{plan['stripped_chars']} chars) pair_closures={len(plan['closures'])} "
          f"dropped={len(items) - len(plan['new_items'])}")

    if args.dry_run:
        return 0
    if after_chars >= before_chars:
        print("nothing to prune; transcript left untouched")
        return 0

    if args.backup != "":
        bpath = Path(args.backup).expanduser() if args.backup else backup_path_for(path)
        if args.backup and bpath.exists():
            print(f"error: backup path already exists (refusing to overwrite): {bpath}",
                  file=sys.stderr)
            return 1
        try:
            if args.backup:
                bpath.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, bpath)
        except OSError as exc:
            print(f"error: cannot write backup {bpath}: {exc}", file=sys.stderr)
            return 1
        print(f"backup: {bpath}")
    try:
        write_json_atomic(path, data, plan["new_items"])
    except OSError as exc:
        print(f"error: cannot write {path}: {exc}", file=sys.stderr)
        return 1
    print(f"written: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
