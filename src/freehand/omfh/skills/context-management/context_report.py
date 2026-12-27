#!/usr/bin/env python3
"""Print transcript.json item sizes, largest first.

Usage: context_report.py [TRANSCRIPT_PATH] [--top N] [--turns]

--turns lists real user turns: start index, item count, chars, suffix tokens
(what keeping this turn and the ones after costs) and preview. TRANSCRIPT_PATH
defaults to $FREEHAND_SESSION (a session directory or its transcript.json).
"""
import argparse
import json
import os
import sys
from pathlib import Path

from context_lib import is_real_user, text_of


def label(item):
    if not isinstance(item, dict):
        return type(item).__name__
    t = item.get("type") or item.get("role") or "?"
    name = item.get("name")
    return f"{t} {name}" if name else str(t)


def preview(item, chars=100):
    text = text_of(item) if isinstance(item, dict) else ""
    if not text and isinstance(item, dict):
        text = str(item.get("arguments") or item.get("output") or "")
    return " ".join(text.split())[:chars]


def resolve_transcript(value):
    raw = value or os.environ.get("FREEHAND_SESSION", "")
    if not raw:
        return None
    path = Path(raw).expanduser()
    if path.is_dir():
        path = path / "transcript.json"
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Print transcript.json item sizes, largest first.",
        allow_abbrev=False)
    ap.add_argument("transcript", nargs="?",
                    help="transcript.json or its session directory (default: $FREEHAND_SESSION)")
    ap.add_argument("--top", type=int, default=20, metavar="N",
                    help="number of largest items to print (default 20)")
    ap.add_argument("--turns", action="store_true",
                    help="also list real user turns and their suffix cost")
    args = ap.parse_args(argv)

    if args.top < 0:
        ap.error("--top must be >= 0")
    path = resolve_transcript(args.transcript)
    if path is None:
        ap.error("transcript path required (argument or $FREEHAND_SESSION)")
    if not path.is_file():
        print(f"error: transcript not found: {path}", file=sys.stderr)
        return 2
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        items = data.get("items", []) if isinstance(data, dict) else data
        if not isinstance(items, list):
            raise ValueError("transcript is not a list of items")
    except Exception as exc:
        print(f"error: cannot read {path}: {exc}", file=sys.stderr)
        return 2

    rows = [(len(json.dumps(it, ensure_ascii=False)), i, label(it), preview(it))
            for i, it in enumerate(items)]
    total = sum(r[0] for r in rows)
    print(f"{path}\titems={len(items)}\tchars={total}\tapprox_tokens={total // 4}")
    if args.turns:
        sizes = [r[0] for r in rows]
        suffix = [0] * (len(sizes) + 1)
        for i in range(len(sizes) - 1, -1, -1):
            suffix[i] = suffix[i + 1] + sizes[i]
        starts = [i for i, it in enumerate(items) if is_real_user(it)]
        print("turn\tstart\titems\tchars\tsuffix_chars\tsuffix_tokens\tpreview")
        if not starts:
            print(f"-\t0\t{len(items)}\t{total}\t{total}\t{suffix[0] // 4}\t(no real user message found)")
        elif starts[0] > 0:
            print(f"-\t0\t{starts[0]}\t{suffix[0] - suffix[starts[0]]}\t{suffix[0]}\t"
                  f"{suffix[0] // 4}\t(before first user message)")
        for k, a in enumerate(starts, 1):
            b = starts[k] if k < len(starts) else len(items)
            print(f"{k}\t{a}\t{b - a}\t{suffix[a] - suffix[b]}\t{suffix[a]}\t"
                  f"{suffix[a] // 4}\t{preview(items[a], 70)}")
    print("chars\tindex\tlabel\tpreview")
    for size, i, lab, prev in sorted(rows, reverse=True)[:args.top]:
        print(f"{size}\t{i}\t{lab}\t{prev}")
    agg = {}
    for size, _, lab, _ in rows:
        k = lab.split()[0]
        s, n = agg.get(k, (0, 0))
        agg[k] = (s + size, n + 1)
    print("by_type\t" + "\t".join(f"{k}={s}/{n}" for k, (s, n) in
                                  sorted(agg.items(), key=lambda kv: -kv[1][0])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
