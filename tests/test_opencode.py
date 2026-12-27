"""OpenCode Go: the x-opencode-session header, the service preset and the key from OpenCode's own auth.json."""
from __future__ import annotations

import io
import json
import uuid
from types import SimpleNamespace

from freehand import cli, session
from freehand.runtime import auth, providers

GO_BASE = "https://opencode.ai/inference/go/openai/v1"


def agent_at(url, **cfg):
    cfg = {"provider": "openai-chat", "api_base": url, "model": "deepseek-v4.1-flash", **cfg}
    return SimpleNamespace(cfg=cfg, items=[{"role": "user", "content": "hi"}], prompt="old prompt", tools=[],
                           meta={"session_id": uuid.uuid4().hex}, h=None, sending=lambda *a, **k: None)


def test_session_headers_only_for_opencode_hosts():
    sid = uuid.uuid4().hex
    assert providers.session_headers(GO_BASE, sid) == {"x-opencode-session": str(uuid.UUID(sid))}
    assert providers.session_headers("https://api.opencode.ai/v1", sid) == {
        "x-opencode-session": str(uuid.UUID(sid))}
    assert providers.session_headers("https://api.openai.com/v1", sid) == {}
    assert providers.session_headers("http://127.0.0.1:7301/v1", sid) == {}


def test_chat_sends_the_opencode_session_header(monkeypatch):
    seen = {}

    def post(agent, url, headers, body, read_stream):
        seen.update(headers=headers, url=url)
        return {"output": {"role": "assistant", "content": "ok"}, "usage": {}}

    monkeypatch.setattr(providers, "_post", post)
    a = agent_at(GO_BASE)
    providers.Chat().send(a, "sk-test", "api_key")
    assert seen["url"] == GO_BASE + "/chat/completions"
    assert seen["headers"]["x-opencode-session"] == str(uuid.UUID(a.meta["session_id"]))


def test_chat_sends_no_opencode_header_to_other_services(monkeypatch):
    seen = {}

    def post(agent, url, headers, body, read_stream):
        seen.update(headers=headers, url=url)
        return {"output": {"role": "assistant", "content": "ok"}, "usage": {}}

    monkeypatch.setattr(providers, "_post", post)
    providers.Chat().send(agent_at("https://api.example.com/v1"), "sk-test", "api_key")
    assert "x-opencode-session" not in seen["headers"]


def test_opencode_go_preset_points_at_the_go_endpoint():
    spec = session.SERVICES["opencode-go"]
    assert spec["provider"] == providers.CHAT
    assert spec["api_base"] == GO_BASE
    assert spec["api_key_env"] == "OPENCODE_API_KEY"
    assert cli.KEY_SERVICES["opencode-go"] == ("OpenCode Go", providers.CHAT, "OPENCODE_API_KEY")
    extra = session.service_settings("opencode-go")
    assert extra["api_base"] == GO_BASE and extra["api_key_env"] == "OPENCODE_API_KEY"
    assert session.service_of(providers.CHAT, GO_BASE) == "opencode-go"


def opencode_auth(tmp_path, monkeypatch, key="oc_sk_from_auth"):
    auth_file = tmp_path / "opencode" / "auth.json"
    auth_file.parent.mkdir(parents=True, exist_ok=True)
    auth_file.write_text(json.dumps({"opencode-go": {"type": "api", "key": key}}), encoding="utf-8")
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.delenv("OPENCODE_AUTH_JSON", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("FREEHAND_HOME", str(tmp_path / "fh"))
    return auth_file


def test_the_key_comes_from_opencodes_auth_file(tmp_path, monkeypatch):
    opencode_auth(tmp_path, monkeypatch)
    assert providers.api_key("OPENCODE_API_KEY") == "oc_sk_from_auth"
    assert providers.request_key("OPENCODE_API_KEY") == "oc_sk_from_auth"


def test_the_environment_still_wins_over_opencodes_file(tmp_path, monkeypatch):
    opencode_auth(tmp_path, monkeypatch)
    monkeypatch.setenv("OPENCODE_API_KEY", "oc_sk_from_env")
    assert providers.api_key("OPENCODE_API_KEY") == "oc_sk_from_env"


def test_opencodes_file_is_not_read_for_other_variables(tmp_path, monkeypatch):
    opencode_auth(tmp_path, monkeypatch)
    assert providers.api_key("OPENAI_API_KEY") is None
    assert providers.foreign_api_key("ANTHROPIC_API_KEY") is None


def test_a_missing_or_broken_opencode_auth_file_gives_no_key(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.setenv("OPENCODE_AUTH_JSON", str(tmp_path / "nope.json"))
    monkeypatch.setenv("FREEHAND_HOME", str(tmp_path / "fh"))
    assert providers.api_key("OPENCODE_API_KEY") is None
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("OPENCODE_AUTH_JSON", str(broken))
    assert providers.api_key("OPENCODE_API_KEY") is None


def test_login_opencode_go_uses_the_existing_key_and_makes_it_default(tmp_path, monkeypatch, capsys):
    opencode_auth(tmp_path, monkeypatch)
    monkeypatch.setattr("sys.stdin", io.StringIO(""))        # nobody to ask for a key: none is asked for
    assert cli.main(["login", "opencode-go"]) == 0
    out = capsys.readouterr().out
    assert "New sessions use OpenCode Go" in out and "nothing saved" in out
    settings = session.load_settings()
    assert settings["provider"] == "openai-chat" and settings["api_base"] == GO_BASE
    assert settings["api_key_env"] == "OPENCODE_API_KEY" and settings["model"] == "deepseek-v4.1-flash"
    assert not (tmp_path / "fh" / "auth.json").exists()      # no second copy of the key
    assert cli.main(["login", "opencode-go"]) == 0
    assert "already use OpenCode Go" in capsys.readouterr().out


def test_opencode_listings_keep_chat_models_and_go_free_models():
    free = {"type": "chat", "cost": {"text": {"input": {"price": 0}, "output": {"price": 0}}}}
    paid = {"type": "chat", "cost": {"text": {"input": {"price": 1}, "output": {"price": 2}}}}
    assert auth.offered({"id": "kimi-k3", "type": "chat"}, GO_BASE)
    assert not auth.offered({"id": "text-embedding-3-small", "type": "embedding"}, GO_BASE)
    assert auth.offered(dict(free, id="go-free"), GO_BASE)
    assert not auth.offered(dict(free, id="zen-free"), "https://opencode.ai/inference/openai/v1")
    assert auth.offered(dict(paid, id="zen-paid"), "https://opencode.ai/inference/openai/v1")
    assert auth.offered({"id": "anything"}, "https://api.example.com/v1")
