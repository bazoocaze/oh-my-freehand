#!/usr/bin/env python3
"""subagent.py — launcher for Freehand sub-agents (companion of SKILL.md).

Conceptually, the entrance of a sub-agent execution is a single text message:
`freehand -p "<text>"`. This wrapper does the mechanical parts around it:

  1. resolve the task dir base: ${FREEHAND_SESSION}/sub-agents (writable?)
     -> fallback to ./.agents of the workdir;
  2. allocate task-NN (scanning both candidate locations) unless --task says
     otherwise;
  3. compose the message: the spec template (with {{TASK_DIR}} substituted)
     plus an always-appended footer `TASK_DIR=<absolute path>`;
  4. run `freehand -p -` with the message on stdin (no shell quoting),
     stdout -> task_dir/stdout.txt, stderr -> task_dir/stderr.log.

Every command prints exactly one JSON line with its decisions to stdout
(except `send`, whose freehand summary owns stdout; its decisions go to
stderr). Exit code of `run` is freehand's; `verdict` exits 0=APPROVE,
1=REVISE, 2=parse error.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

PLACEHOLDER = "{{TASK_DIR}}"
FOOTER_KEY = "TASK_DIR"
SESSION_ID_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]+$")


def out(obj):
    print(json.dumps(obj, ensure_ascii=False))


def die(msg, code=1):
    print(json.dumps({"error": msg}, ensure_ascii=False), file=sys.stderr)
    sys.exit(code)


def probe(path):
    """True if `path` can be created and files written in it."""
    try:
        os.makedirs(path, exist_ok=True)
        probe_file = os.path.join(path, ".write-probe")
        with open(probe_file, "w") as fh:
            fh.write("ok")
        os.remove(probe_file)
        return True
    except OSError:
        return False


def session_base():
    env = os.environ.get("FREEHAND_SESSION")
    return os.path.join(env, "sub-agents") if env else None


def agents_base():
    return os.path.join(os.getcwd(), ".agents")


def resolve_base():
    """Return (base_path, source): freehand_session | agents_fallback."""
    sb = session_base()
    if sb and probe(sb):
        return sb, "freehand_session"
    ab = agents_base()
    if probe(ab):
        return ab, "agents_fallback"
    die("neither task base is writable: %s | %s" % (sb, agents_base()))


def existing_nn(*bases):
    nn = 0
    for base in bases:
        if not base or not os.path.isdir(base):
            continue
        for name in os.listdir(base):
            m = re.fullmatch(r"task-(\d+)", name)
            if m:
                nn = max(nn, int(m.group(1)))
    return nn


def normalize_task(arg):
    """'task-3' | '3' | '03' -> directory name; absolute path passes through."""
    if os.path.isabs(arg):
        return arg
    m = re.fullmatch(r"task-(\d+)|(\d+)", arg)
    if not m:
        die("--task must look like task-NN or NN, got: %s" % arg)
    return "task-%02d" % int(m.group(1) or m.group(2))


def allocate(task_arg=None, create=True):
    """Resolve base and task dir; create it when `create`.

    Returns dict with task_dir, base/source, nn, created.
    """
    base, source = resolve_base()
    if task_arg:
        name = normalize_task(task_arg)
        task_dir = name if os.path.isabs(name) else os.path.join(base, name)
    else:
        # Numbering is per-base; only in the fallback scan both locations so
        # a session-dir number is never reused in .agents/ (and vice versa).
        if source == "freehand_session":
            nn = existing_nn(base) + 1
        else:
            nn = existing_nn(session_base(), agents_base()) + 1
        task_dir = os.path.join(base, "task-%02d" % nn)
    created = False
    if not os.path.isdir(task_dir):
        if create:
            if not probe(task_dir):
                die("task dir not writable: %s" % task_dir)
            created = True
    task_dir = os.path.abspath(task_dir)
    m = re.search(r"task-(\d+)$", task_dir)
    return {
        "task_dir": task_dir,
        "base": source,
        "base_dir": os.path.dirname(task_dir),
        "nn": int(m.group(1)) if m else None,
        "created": created,
    }


def read_template(args):
    if args.spec:
        try:
            with open(args.spec, encoding="utf-8") as fh:
                return fh.read(), os.path.abspath(args.spec)
        except OSError as exc:
            die("cannot read --spec: %s" % exc)
    if args.stdin:
        return sys.stdin.read(), None
    if args.text is not None:
        return args.text, None
    die("run needs a message: --spec FILE | --stdin | --text '...'")


def compose(template, task_dir):
    """{{TASK_DIR}} substitution + always-appended footer."""
    msg = template.replace(PLACEHOLDER, task_dir)
    msg = msg.rstrip("\n") + "\n\n---\n%s=%s\n" % (FOOTER_KEY, task_dir)
    return msg


def list_sessions(limit=50):
    try:
        r = subprocess.run(
            ["freehand", "sessions", "list", "--limit", str(limit)],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    ids = []
    for line in r.stdout.splitlines():
        first = line.split()[0] if line.split() else ""
        if SESSION_ID_RE.match(first):
            ids.append(first)
    return ids


def cmd_alloc(args):
    info = allocate(args.task, create=not args.dry_run)
    if args.dry_run:
        info["dry_run"] = True
    out(info)
    return 0


def cmd_run(args):
    template, spec_path = read_template(args)
    info = allocate(args.task, create=not args.dry_run)
    task_dir = info["task_dir"]
    message = compose(template, task_dir)

    spec_file = os.path.join(task_dir, "spec.md")
    stdout_file = os.path.join(task_dir, "stdout.txt")
    stderr_file = os.path.join(task_dir, "stderr.log")

    decisions = dict(info)
    decisions.update(
        spec=spec_path,
        spec_file=spec_file,
        stdout=stdout_file,
        stderr=stderr_file,
        message=message if args.dry_run else None,
    )
    if args.dry_run:
        out(decisions)
        return 0

    with open(spec_file, "w", encoding="utf-8") as fh:
        fh.write(template)

    cmd = ["freehand", "-p", "-"]
    if args.model:
        cmd += ["--model", args.model]

    before = set(list_sessions())
    t0 = time.monotonic()
    try:
        with open(stdout_file, "w", encoding="utf-8") as fo, open(
            stderr_file, "w", encoding="utf-8"
        ) as fe:
            proc = subprocess.run(
                cmd, input=message.encode("utf-8"), stdout=fo, stderr=fe
            )
        code = proc.returncode
    except OSError as exc:
        die("failed to run freehand: %s" % exc)
    duration = round(time.monotonic() - t0, 1)

    new = [s for s in list_sessions() if s not in before]
    decisions.update(
        session_id=new[0] if new else None,
        duration_s=duration,
        exit=code,
    )
    out(decisions)
    return code


def cmd_send(args):
    if args.stdin:
        message = sys.stdin.read()
    elif args.msg:
        message = " ".join(args.msg)
    else:
        die("send needs a message: 'msg...' | --stdin")
    cmd = ["freehand", "--resume", args.session, "-p", "-"]
    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            cmd, input=message.encode("utf-8")
        )  # stdout/stderr inherited: summary passes through
    except OSError as exc:
        die("failed to run freehand: %s" % exc)
    # freehand's summary owns stdout -> decisions go to stderr
    print(
        json.dumps(
            {
                "session_id": args.session,
                "resume": True,
                "duration_s": round(time.monotonic() - t0, 1),
                "exit": proc.returncode,
            },
            ensure_ascii=False,
        ),
        file=sys.stderr,
    )
    return proc.returncode


def cmd_verdict(args):
    if args.result:
        result_file = os.path.abspath(args.result)
        task_dir = os.path.dirname(result_file)
    elif args.task:
        base, _ = resolve_base()
        task_dir = os.path.join(base, normalize_task(args.task))
        result_file = os.path.join(task_dir, "result.md")
    else:
        die("verdict needs task-NN or --result FILE")
    try:
        with open(result_file, encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        out({"task_dir": task_dir, "result": result_file, "verdict": None,
             "error": str(exc)})
        return 2
    m = re.search(r"VERDICT:\s*(APPROVE|REVISE)", text)
    if not m:
        out({"task_dir": task_dir, "result": result_file, "verdict": None,
             "error": "no VERDICT line found"})
        return 2
    issues = [
        line[2:].strip()
        for line in text.splitlines()
        if line.startswith("- ")
    ] if re.search(r"^ISSUES:", text, re.M) else []
    verdict = m.group(1)
    out({"task_dir": task_dir, "result": result_file, "verdict": verdict,
         "issues": issues})
    return 0 if verdict == "APPROVE" else 1


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="subagent.py",
        description="Launch Freehand sub-agents: one message in, "
        "task dir + decisions out.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    pa = sub.add_parser("alloc", help="resolve base + task dir only")
    pa.add_argument("--task", help="explicit task-NN (skips numbering)")
    pa.add_argument("--dry-run", action="store_true")
    pa.set_defaults(func=cmd_alloc)

    pr = sub.add_parser("run", help="alloc + compose + freehand -p (blocking)")
    pr.add_argument("--task", help="explicit task-NN (skips numbering)")
    g = pr.add_mutually_exclusive_group(required=True)
    g.add_argument("--spec", help="spec template file")
    g.add_argument("--stdin", action="store_true", help="read template from stdin")
    g.add_argument("--text", help="inline template text")
    pr.add_argument("--model", help="freehand --model slug")
    pr.add_argument("--dry-run", action="store_true",
                    help="print decisions + composed message, do not run")
    pr.set_defaults(func=cmd_run)

    ps = sub.add_parser("send", help="multi-turn: resume an existing session")
    ps.add_argument("--session", required=True, help="session id from run")
    ps.add_argument("--stdin", action="store_true")
    ps.add_argument("msg", nargs="*")
    ps.set_defaults(func=cmd_send)

    pv = sub.add_parser("verdict", help="parse result.md -> APPROVE/REVISE")
    pv.add_argument("task", nargs="?", help="task-NN")
    pv.add_argument("--result", help="explicit result file")
    pv.set_defaults(func=cmd_verdict)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
