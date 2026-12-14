"""The package people install: the PyPI README has no link that only works inside the repository,
and tools/check_dist.py stops a wheel or sdist that lacks a font, carries junk, or has the wrong tag.
The real build is checked in CI (the `package` job); these tests prove the checks themselves."""

import copy
import email.message
import importlib.util
import io
import json
import re
import tarfile
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("hatchling")  # hatch_build.py is a hatchling plugin; it is in the dev extra

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hatch_build = _load("hatch_build", ROOT / "hatch_build.py")
check_dist = _load("check_dist", ROOT / "tools" / "check_dist.py")
README = (ROOT / "README.md").read_text(encoding="utf-8")


# ---- the README that goes to PyPI -------------------------------------------------------------

def test_pypi_readme_has_only_full_links_and_no_github_alert():
    out = hatch_build.pypi_readme(README, "0.1.0", str(ROOT))
    assert not check_dist.RELATIVE.findall(out)
    assert "[!NOTE]" not in out and "> **Note**" in out
    # nothing else changed: the same number of links and pictures, the same text around them
    assert len(re.findall(r"\]\(", out)) == len(re.findall(r"\]\(", README))
    assert out.count("<img") == README.count("<img")


def test_pypi_readme_points_at_the_release_tag_or_main():
    tagged = hatch_build.pypi_readme(README, "0.1.0", str(ROOT))
    assert "/blob/v0.1.0/DESIGN.md" in tagged
    assert "https://raw.githubusercontent.com/ahsanishaq721/rtlprint/v0.1.0/docs/images/" in tagged
    assert "/tree/v0.1.0/examples/from-words)" in tagged  # a folder is a tree, not a blob
    assert "/blob/v0.1.0/README.md#agent-skill" in tagged  # an in-page anchor goes to GitHub's README
    assert "/blob/main/DESIGN.md" in hatch_build.pypi_readme(README, "0.2.0.dev0", str(ROOT))


def test_pypi_readme_keeps_full_links_and_fixes_a_linked_badge():
    text = "[![License](https://img.shields.io/x)](LICENSE) and [site](https://example.com/a)"
    out = hatch_build.pypi_readme(text, "0.1.0", str(ROOT))
    assert out == ("[![License](https://img.shields.io/x)](https://github.com/ahsanishaq721/rtlprint/blob/v0.1.0/LICENSE)"
                   " and [site](https://example.com/a)")


def test_pypi_readme_stops_the_build_on_a_broken_link():
    with pytest.raises(ValueError, match="nothing.md"):
        hatch_build.pypi_readme("see [this](docs/nothing.md)", "0.1.0", str(ROOT))


# ---- tools/check_dist.py -----------------------------------------------------------------------

def _make_dist(folder: Path, version="0.1.0", drop=(), extra_sdist=(), readme=None):
    folder.mkdir()
    meta = email.message.Message()
    meta["Metadata-Version"] = "2.4"
    meta["Name"] = "rtlprint"
    meta["Version"] = version
    meta["Description-Content-Type"] = "text/markdown"
    meta.set_payload(readme if readme is not None else hatch_build.pypi_readme(README, version, str(ROOT)))
    info = f"rtlprint-{version}.dist-info"
    with zipfile.ZipFile(folder / f"rtlprint-{version}-py3-none-any.whl", "w") as z:
        for name in check_dist.WHEEL_NEEDS:
            if name not in drop:
                z.writestr(name, "x")
        for lic in ["LICENSE", "src/rtlprint/fonts/OFL-NotoNaskhArabic.txt", "src/rtlprint/fonts/OFL-NotoSans.txt"]:
            z.writestr(f"{info}/licenses/{lic}", "x")
        z.writestr(f"{info}/METADATA", meta.as_string())
    with tarfile.open(folder / f"rtlprint-{version}.tar.gz", "w:gz") as t:
        for name in [*check_dist.SDIST_NEEDS, *extra_sdist]:
            if name in drop:
                continue
            data = b"x"
            member = tarfile.TarInfo(f"rtlprint-{version}/{name}")
            member.size = len(data)
            t.addfile(member, io.BytesIO(data))
    return folder


def released(version="0.1.0") -> str:
    """The README as it must read on release day."""
    text = hatch_build.pypi_readme(README, version, str(ROOT))
    for words in check_dist.NOT_FOR_A_RELEASE:
        text = text.replace(words, "rtlprint")
    return text


def test_check_dist_stops_a_release_whose_readme_says_it_is_not_on_pypi(tmp_path):
    text = released() + "\nnot on PyPI yet\npip install git+https://github.com/ahsanishaq721/rtlprint\n"
    dist = _make_dist(tmp_path / "dist", readme=text)
    assert check_dist.check(dist, None) == []  # fine for a normal build
    assert len(check_dist.check(dist, "v0.1.0")) == 2


def test_check_dist_passes_a_good_build_and_its_tag(tmp_path):
    dist = _make_dist(tmp_path / "dist", readme=released())
    assert check_dist.check(dist, None) == []
    assert check_dist.check(dist, "v0.1.0") == []


@pytest.mark.parametrize("drop", ["rtlprint/guide.md", "rtlprint/fonts/NotoNaskhArabic-Regular.ttf"])
def test_check_dist_stops_a_wheel_without_a_file_the_library_needs(tmp_path, drop):
    problems = check_dist.check(_make_dist(tmp_path / "dist", drop=[drop]), None)
    assert problems == [f"wheel is missing {drop}"]


@pytest.mark.parametrize("junk", ["CLAUDE.md", ".venv/lib/x.py", "src/rtlprint/__pycache__/a.pyc", "out.bin"])
def test_check_dist_stops_an_sdist_with_junk(tmp_path, junk):
    problems = check_dist.check(_make_dist(tmp_path / "dist", extra_sdist=[junk]), None)
    assert problems and all(junk in p for p in problems)


def test_check_dist_stops_a_readme_with_repository_links(tmp_path):
    problems = check_dist.check(_make_dist(tmp_path / "dist", readme=README), None)
    assert any("docs/images/" in p for p in problems)
    assert any("GitHub alert" in p for p in problems)


@pytest.mark.parametrize("version, tag, says", [
    ("0.1.0", "v0.1.1", "does not match"),
    ("0.1.0", "0.1.0", "does not match"),
    ("0.1.0.dev0", "v0.1.0.dev0", "development version"),
])
def test_check_dist_stops_a_release_whose_tag_and_version_disagree(tmp_path, version, tag, says):
    problems = check_dist.check(_make_dist(tmp_path / "dist", version=version), tag)
    assert any(says in p for p in problems)


def test_check_dist_wants_exactly_one_wheel_and_one_sdist(tmp_path):
    (tmp_path / "empty").mkdir()
    assert "found 0 and 0" in check_dist.check(tmp_path / "empty", None)[0]


# ---- release notes from the CHANGELOG ----------------------------------------------------------

CHANGELOG = """# Changelog

## [Unreleased]

- not yet

## [0.1.0] - 2026-12-20

### Added

- one

## [0.0.9] - 2026-01-01

- old

[Unreleased]: https://example.com/a
[0.1.0]: https://example.com/b
"""


def test_release_notes_are_the_section_of_that_version_only():
    assert check_dist.release_notes(CHANGELOG, "v0.1.0") == "### Added\n\n- one"
    assert check_dist.release_notes(CHANGELOG, "v0.0.9") == "- old"  # the link lines are left out
    assert check_dist.release_notes(CHANGELOG, "v0.1.1") == ""
    assert check_dist.release_notes(CHANGELOG, "v0.1") == ""  # 0.1 is not 0.1.0


def test_release_without_a_changelog_section_fails(capsys, monkeypatch):
    monkeypatch.setattr("sys.argv", ["check_dist.py", "--notes", "v9.9.9"])
    assert check_dist.main() == 1
    assert "no '## [9.9.9]' section" in capsys.readouterr().err


# ---- server.json (the MCP Registry entry) ---------------------------------------------------------

SERVER = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))


def test_server_json_matches_the_readme_and_itself():
    version = SERVER["version"]
    assert check_dist.server_json_problems(SERVER, version, released(version)) == []
    assert len(SERVER["description"]) <= 100  # the Registry's limit
    assert SERVER["name"].startswith("io.github.ahsanishaq721/")  # GitHub login proves this prefix


def test_server_json_problems_are_found():
    version = SERVER["version"]
    readme = released(version)
    assert check_dist.server_json_problems(SERVER, "9.9.9", readme)  # a stale version
    assert check_dist.server_json_problems(SERVER, version, readme.replace("mcp-name:", "name:"))  # no marker
    assert check_dist.server_json_problems(SERVER, version, readme.replace("/rtlprint -->", "/rtlprint-x -->"))
    half = copy.deepcopy(SERVER)
    half["packages"][0]["runtimeArguments"][0]["value"] = "rtlprint[mcp]==0.0.9"  # one place forgotten
    assert check_dist.server_json_problems(half, version, readme)


def test_server_json_validates_against_the_packages_own_arguments():
    """The Registry runs `uvx --with ... rtlprint <arguments>`: the arguments must be real commands."""
    from rtlprint.cli import main

    arguments = [a["value"] for a in SERVER["packages"][0]["packageArguments"]]
    with pytest.raises(SystemExit) as stop:
        main([*arguments, "--help"])
    assert stop.value.code == 0
