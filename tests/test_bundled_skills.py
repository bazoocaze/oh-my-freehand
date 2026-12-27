"""Skills shipped inside the freehand package (omfh/skills) and their precedence."""
from __future__ import annotations

from pathlib import Path

from freehand import session
from freehand.runtime import auth


REAL_BUNDLED = Path(session.__file__).resolve().parent / "omfh" / "skills"


def test_bundled_skills_are_packaged_listed_and_offered_to_the_model(tmp_path, monkeypatch):
    monkeypatch.setattr(session, "BUNDLED_SKILLS", REAL_BUNDLED)
    found = {s["name"]: s for s in session.skills(tmp_path, project=False)}
    assert {"context-management", "make-skills", "sub-agents"} <= set(found)
    for name in ("context-management", "make-skills", "sub-agents"):
        skill = found[name]
        assert skill["source"] == "bundled"
        assert Path(skill["path"]).is_file()
        assert Path(skill["path"]).parent == REAL_BUNDLED / name
        assert skill["description"]
        assert skill["model_invocation"] is True

    for script in ("context-management/context_report.py", "context-management/context_prune.py",
                   "context-management/context_lib.py", "sub-agents/subagent.py"):
        assert (REAL_BUNDLED / script).is_file()

    block = session.context_block(tmp_path, project=False)
    assert "context-management" in block and "make-skills" in block and "sub-agents" in block
    assert str(REAL_BUNDLED / "make-skills" / "SKILL.md") in block


def test_personal_and_project_skills_override_bundled_with_the_same_name(tmp_path, monkeypatch):
    monkeypatch.setattr(session, "BUNDLED_SKILLS", REAL_BUNDLED)
    personal = auth.home() / "skills" / "make-skills" / "SKILL.md"
    personal.parent.mkdir(parents=True)
    personal.write_text("---\nname: make-skills\ndescription: my make-skills\n---\nbody\n", encoding="utf-8")
    project = tmp_path / ".agents" / "skills" / "context-management" / "SKILL.md"
    project.parent.mkdir(parents=True)
    project.write_text("---\nname: context-management\ndescription: project context\n---\nbody\n", encoding="utf-8")
    session.set_trust(tmp_path, True)

    found = {s["name"]: s for s in session.skills(tmp_path, project=True)}
    assert found["make-skills"]["path"] == str(personal)
    assert found["make-skills"]["source"] == "freehand"
    assert found["context-management"]["path"] == str(project)
    assert found["context-management"]["source"] == "project"
    assert found["sub-agents"]["source"] == "bundled"       # untouched names still come from the package

    untrusted = {s["name"]: s for s in session.skills(tmp_path, project=False)}
    assert untrusted["make-skills"]["path"] == str(personal)
    assert untrusted["context-management"]["source"] == "bundled"   # project skills stay out


def test_bundled_skill_scripts_are_standalone():
    import py_compile
    for script in ("context-management/context_report.py", "context-management/context_prune.py",
                   "context-management/context_lib.py", "sub-agents/subagent.py"):
        py_compile.compile(str(REAL_BUNDLED / script), doraise=True)
