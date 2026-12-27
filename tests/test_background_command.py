"""The bash tool's `background` flag: detached command, pid returned, the session woken when it ends."""
from __future__ import annotations

import io
import json
import queue

from rich.console import Console

from fakes import make_session
from freehand import control, export, session, ui
from freehand.runtime import agent as runtime


def _agent(tmp_path):
    agent = runtime.Agent(make_session(tmp_path, "http://127.0.0.1:1"))
    agent.start()
    return agent


def test_background_flag_is_advertised_only_in_interactive_sessions():
    interactive = runtime.tool_specs("jose", interactive=True)[0]["parameters"]["properties"]
    headless = runtime.tool_specs("jose", interactive=False)[0]["parameters"]["properties"]
    assert interactive["background"]["type"] == "boolean"
    assert "background" not in headless


def test_background_must_be_a_boolean():
    assert runtime.invalid_arguments("bash", {"command": "x", "background": True}) is None
    assert runtime.invalid_arguments("bash", {"command": "x", "background": False}) is None
    assert "background" in runtime.invalid_arguments("bash", {"command": "x", "background": "yes"})


def test_background_is_refused_in_a_headless_run(tmp_path):
    agent = _agent(tmp_path)
    agent._interactive = False
    out = agent.tool_bash({"command": "echo hi", "background": True}, 1)
    assert "headless" in out and "not run" in out


def test_a_background_command_returns_a_pid_and_wakes_the_session_when_it_ends(tmp_path):
    agent = _agent(tmp_path)
    woke: queue.Queue[str] = queue.Queue()
    agent.background_done = woke.put
    out = agent.tool_bash({"command": "printf 'hello bg\\n'", "background": True}, 1)
    assert out.startswith("[background] pid ")
    assert "log:" in out
    message = woke.get(timeout=30)
    assert "exit 0" in message
    assert "hello bg" in message
    assert "log:" in message


def test_a_background_command_exit_code_reaches_the_wake_message(tmp_path):
    agent = _agent(tmp_path)
    woke: queue.Queue[str] = queue.Queue()
    agent.background_done = woke.put
    agent.tool_bash({"command": "echo oops >&2; exit 3", "background": True}, 1)
    message = woke.get(timeout=30)
    assert "exit 3" in message
    assert "oops" in message


def test_the_background_result_reads_as_a_success_in_the_ui(tmp_path):
    agent = _agent(tmp_path)
    out = agent.tool_bash({"command": "echo hi", "background": True}, 1)
    body, ok, status = ui.bash_parts(out)
    assert ok and status == "background"
    assert body.startswith("[background] pid ") and "log:" in body and "the session wakes when it finishes" in body


def test_a_background_command_is_not_counted_as_failed():
    buf = io.StringIO()
    r = ui.Renderer(Console(file=buf, force_terminal=False, width=100, highlight=False), live=True)
    r("tool_start", {"name": "bash", "args": {"command": "sleep 20"}})
    r("tool_end", {"name": "bash", "args": {"command": "sleep 20"},
                   "result": "[background] pid 51200; log: /tmp/t001_c1.log; the session wakes when it finishes\n"
                             "[exit 0, background]"})
    r("stream", {"event": "response.output_text.delta", "data": {"delta": "Started.\n"}})
    r("stream", {"event": "response.completed", "data": {}})
    out = buf.getvalue()
    assert "Ran 1 shell command" in out and "failed" not in out


def test_a_background_call_is_journaled_and_replayed_as_a_background_success(tmp_path):
    agent = _agent(tmp_path)
    args = {"command": "echo hi", "background": True}
    agent.journal("tool_call", tool="bash", args=json.dumps(args))
    out = agent.tool_bash(args, 1)
    pid = int(out.split()[2].rstrip(";"))
    h = agent.h
    bash = [e for e in export.timeline(h) if e["kind"] == "bash"]
    assert bash and bash[-1]["result"]["background"] is True and bash[-1]["result"]["pid"] == pid

    shown = [e for e in control.history(h) if e["type"] == "tool" and e["name"] == "bash"]
    assert shown[-1]["ok"] is True and shown[-1]["status"] == "background"
    assert f"pid {pid}" in shown[-1]["output"]

    buf = io.StringIO()
    r = ui.Renderer(Console(file=buf, force_terminal=False, width=100, highlight=False), live=True)
    r.replay(bash[-1])
    r.end_group()
    text = buf.getvalue()
    assert "Ran 1 shell command" in text and "failed" not in text

    md = session.export_markdown(h)
    assert "[background]" in md and "exit None" not in md
    page = export.export_html(h)
    assert "background" in page and "exit None" not in page
