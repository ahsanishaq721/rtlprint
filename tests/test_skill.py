"""The agent skill in skills/rtlprint: valid by the Agent Skills specification (agentskills.io),
its copy of the template guide never drifts from the package's guide, and every example in it
really works."""

import json
import re
from pathlib import Path

import pytest

from rtlprint import from_dict
from rtlprint.cli import main

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "skills" / "rtlprint"
SKILL = SKILL_DIR / "SKILL.md"


def frontmatter_and_body():
    text = SKILL.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    assert m, "SKILL.md must start with --- frontmatter ---"
    fields, current = {}, None
    for line in m.group(1).splitlines():  # flat 'key: value' lines only (no YAML library needed)
        key, sep, value = line.partition(":")
        assert sep and re.fullmatch(r"[a-z-]+", key), f"unexpected frontmatter line: {line!r}"
        fields[key] = value.strip()
    return fields, m.group(2)


def test_frontmatter_follows_the_specification():
    fields, _ = frontmatter_and_body()
    assert set(fields) <= {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
    name, desc = fields["name"], fields["description"]
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) and len(name) <= 64
    assert name == SKILL_DIR.name                                   # must match the folder
    assert "anthropic" not in name and "claude" not in name          # reserved words (Claude platform)
    assert 1 <= len(desc) <= 1024 and "<" not in desc and ">" not in desc
    assert "Use when" in desc                                        # what it does AND when to use it
    assert not re.match(r"(I|You)\b", desc)                          # third person
    assert len(fields.get("compatibility", "")) <= 500


def test_body_is_short_and_links_resolve():
    _, body = frontmatter_and_body()
    assert len(SKILL.read_text(encoding="utf-8").splitlines()) < 500
    links = re.findall(r"\]\(([^)#]+)\)", body)
    assert links
    for link in links:
        if link.startswith("http"):
            continue
        assert (SKILL_DIR / link).is_file(), link
        assert link.count("/") <= 1, f"{link}: references stay one level deep"


def test_template_reference_is_exactly_the_package_guide():
    """One owner: src/rtlprint/guide.md. The skill carries a copy so it works without the package;
    after editing the guide, copy it again: cp src/rtlprint/guide.md skills/rtlprint/references/template.md"""
    guide = (ROOT / "src" / "rtlprint" / "guide.md").read_bytes()
    assert (SKILL_DIR / "references" / "template.md").read_bytes() == guide


def _blocks(lang):
    _, body = frontmatter_and_body()
    return re.findall(rf"```{lang}\n(.*?)```", body, re.S)


def test_python_example_in_the_skill_runs(tmp_path, monkeypatch):
    blocks = _blocks("python")
    assert blocks
    monkeypatch.chdir(tmp_path)
    for code in blocks:
        scope = {}
        exec(compile(code, "SKILL.md", "exec"), scope)
        assert (tmp_path / "receipt.png").is_file() and scope["data"].startswith(b"\x1b@")


def test_every_json_example_in_the_skill_folder_renders():
    count = 0
    for md in SKILL_DIR.rglob("*.md"):
        for block in re.findall(r"```json\n(.*?)```", md.read_text(encoding="utf-8"), re.S):
            from_dict(json.loads(block)).image()
            count += 1
    assert count >= 2


def test_cli_guide_prints_the_guide(capsysbinary):
    assert main(["guide"]) == 0
    out = capsysbinary.readouterr().out
    assert out == (ROOT / "src" / "rtlprint" / "guide.md").read_bytes()


def test_no_private_names_in_the_skill():
    """Names that must never be published live in a PRIVATE file (one regex per line), so they are
    never written into this public repo. Point RTLPRINT_DENY_WORDS at it to run this check."""
    import os

    deny = os.environ.get("RTLPRINT_DENY_WORDS")
    if not deny or not Path(deny).is_file():
        pytest.skip("RTLPRINT_DENY_WORDS not set (the private name list stays outside the repo)")
    patterns = [re.compile(p.strip(), re.I) for p in Path(deny).read_text(encoding="utf-8").splitlines()
                if p.strip() and not p.startswith("#")]
    for f in SKILL_DIR.rglob("*"):
        if f.is_file():
            text = f.read_text(encoding="utf-8")
            hits = [p.pattern for p in patterns if p.search(text)]
            assert not hits, f"{f.name}: a private name is in the skill"
