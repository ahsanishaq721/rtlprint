"""The README and the GitHub files must tell the truth: every link and picture exists, every code
example runs, the error example is the real output, and the tables match the code."""

import json
import re
import runpy
import shutil
import subprocess
import sys
import warnings
from pathlib import Path
from unittest.mock import Mock

import pytest
from PIL import Image

from rtlprint import TemplateError, from_dict

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
DOCS = [README, ROOT / "CHANGELOG.md", *sorted((ROOT / ".github").glob("*.md"))]
FORMS = ROOT / ".github" / "ISSUE_TEMPLATE"


def blocks(lang: str, path: Path = README) -> list[str]:
    return re.findall(rf"```{lang}\n(.*?)```", path.read_text(encoding="utf-8"), re.S)


def slug(heading: str) -> str:
    """GitHub's anchor for a heading: lower case, punctuation dropped, spaces to hyphens."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


# ---- links and pictures ------------------------------------------------------------------------

@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_every_local_link_and_picture_exists(doc):
    text = doc.read_text(encoding="utf-8")
    targets = re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'<img src="([^"]+)"', text)
    local = [t for t in targets if not re.match(r"[a-z]+:", t)]
    for t in local:
        path, _, anchor = t.partition("#")
        if path:
            assert (doc.parent / path).exists(), f"{doc.name}: broken link {t}"
        if anchor and not path:
            heads = re.findall(r"^#{1,6} (.+)$", text, re.M)
            assert anchor in {slug(h) for h in heads}, f"{doc.name}: no heading for #{anchor}"


def test_alerts_are_never_inside_a_collapsed_section():
    """GitHub draws > [!NOTE] boxes only at the top level; inside <details> they show as raw text."""
    for doc in DOCS:
        for section in re.findall(r"<details>(.*?)</details>", doc.read_text(encoding="utf-8"), re.S):
            assert "[!" not in section, f"{doc.name}: an alert inside <details> is not drawn"


def test_issue_form_links_point_to_real_forms():
    for doc in DOCS:
        for name in re.findall(r"issues/new\?template=([\w.-]+)", doc.read_text(encoding="utf-8")):
            assert (FORMS / name).exists(), f"{doc.name} links to a missing form {name}"


def test_readme_pictures_are_real_images_and_the_social_preview_fits_github():
    for img in (ROOT / "docs" / "images").glob("*.png"):
        Image.open(img).verify()
        assert img.name in README.read_text(encoding="utf-8") or img.name == "social-preview.png"
    preview = ROOT / "docs" / "images" / "social-preview.png"
    assert Image.open(preview).size == (1280, 640) and preview.stat().st_size < 1_000_000


# ---- the code in the README runs ---------------------------------------------------------------------

def test_readme_python_examples_run(tmp_path, monkeypatch):
    pytest.importorskip("zxingcpp")
    monkeypatch.chdir(tmp_path)
    shutil.copy(ROOT / "examples" / "palm_logo.png", tmp_path / "logo.png")
    code = [b for b in blocks("python") if "socket" not in b]  # that one needs a printer
    assert len(code) >= 5
    scope: dict = {}
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # a LookalikeWarning in an example would be a bad example
        for block in code:
            exec(compile(block, "README.md", "exec"), scope)
    assert (tmp_path / "receipt.png").exists()
    assert scope["zatca"].decode(scope["text"])["seller"] == "Palm Cafe"


def test_readme_socket_example_is_valid_python():
    (sock,) = [b for b in blocks("python") if "socket" in b]
    compile(sock, "README.md", "exec")


@pytest.mark.parametrize("args", [[], ["--host", "192.0.2.10"]])
def test_python_escpos_example(monkeypatch, args):
    # Exercise both paths without requiring python-escpos or contacting a printer.
    printers = Mock()
    monkeypatch.setitem(sys.modules, "escpos.printer", printers)
    script = str(ROOT / "examples" / "print_escpos.py")
    monkeypatch.setattr(sys, "argv", [script, *args])
    runpy.run_path(script, run_name="__main__")

    if args:
        printers.Network.assert_called_once_with(args[1])
        printer = printers.Network.return_value
    else:
        printers.Network.assert_not_called()
        printer = printers.Dummy.return_value
    printer._raw.assert_called_once()
    assert printer._raw.call_args.args[0].startswith(b"\x1b@\x1dv0")
    printer.close.assert_called_once_with()


def test_readme_json_template_renders_and_the_render_command_works(tmp_path):
    (template,) = [b for b in blocks("json") if '"lines"' in b]
    (tmp_path / "receipt.json").write_text(template, encoding="utf-8")
    cmd = next(line for b in blocks("bash") for line in b.splitlines() if line.startswith("rtlprint render"))
    args = cmd.split()[1:]
    subprocess.run([sys.executable, "-m", "rtlprint", *args], cwd=tmp_path, check=True)
    assert (tmp_path / "receipt.png").exists() and (tmp_path / "receipt.bin").read_bytes().startswith(b"\x1b@")


def test_readme_error_example_is_the_real_output():
    (shown,) = blocks("text")
    bad = {"paper": "80mm", "lines": [{"txt": "x"}, {"text": "y", "scale": 0}, {"text": "ok"}, {"space": -4}]}
    with pytest.raises(TemplateError) as err:
        from_dict(bad)
    assert [f"- {e}" for e in err.value.errors] == shown.strip().splitlines()[1:]
    assert shown.startswith(f"rtlprint: {len(err.value.errors)} problems in the template:")


def test_readme_totals_example_is_the_real_output(tmp_path):
    (reading,) = [b for b in blocks("json") if '"items"' in b]
    (shown,) = blocks("console")
    (tmp_path / "reading.json").write_text(reading, encoding="utf-8")
    assert "```bash\nrtlprint totals reading.json\n```" in README.read_text(encoding="utf-8")
    run = subprocess.run([sys.executable, "-m", "rtlprint", "totals", "reading.json"], cwd=tmp_path,
                         capture_output=True, text=True, encoding="utf-8")
    assert run.returncode == 1  # something does not add up
    assert run.stdout.splitlines()[:3] == shown.strip().splitlines()


def test_mcp_config_examples_are_valid():
    configs = [json.loads(b) for b in blocks("json") if "mcpServers" in b]
    assert configs
    for c in configs:
        server = c["mcpServers"]["rtlprint"]
        assert server["command"] == "uvx" and server["args"][-1] == "rtlprint-mcp"
    tomllib = pytest.importorskip("tomllib")  # Python 3.11+
    (toml,) = blocks("toml")
    assert tomllib.loads(toml)["mcp_servers"]["rtlprint"]["args"][-1] == "rtlprint-mcp"


def test_readme_tool_table_matches_the_mcp_server():
    pytest.importorskip("mcp")
    from rtlprint import mcp_server  # noqa: PLC0415

    import asyncio  # noqa: PLC0415
    from mcp import Client  # noqa: PLC0415

    async def names():
        async with Client(mcp_server.mcp) as c:
            return {t.name for t in (await c.list_tools()).tools}

    table = set(re.findall(r"^\| `(\w+)` \|", README.read_text(encoding="utf-8"), re.M))
    assert table == asyncio.run(names())


def test_cli_commands_named_in_the_readme_exist():
    out = subprocess.run([sys.executable, "-m", "rtlprint", "--help"], capture_output=True, text=True).stdout
    for sub in set(re.findall(r"`rtlprint (\w[\w-]*)", README.read_text(encoding="utf-8"))):
        assert sub in out, f"README names `rtlprint {sub}`, which does not exist"


# ---- GitHub files -------------------------------------------------------------------------------------

def test_license_is_plain_mit_so_github_detects_it():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.startswith("MIT License\n") and text.rstrip().endswith("OTHER DEALINGS IN THE\nSOFTWARE.")


def test_issue_forms_follow_githubs_schema():
    yaml = pytest.importorskip("yaml")
    forms = sorted(FORMS.glob("[0-9]-*.yml"))
    assert len(forms) == 3
    names = set()
    for f in forms:
        form = yaml.safe_load(f.read_text(encoding="utf-8"))
        assert {"name", "description", "body"} <= set(form), f.name
        assert len(form["name"]) > 3 and form["name"] not in names  # GitHub hides names of 3 characters or less
        names.add(form["name"])
        ids = [el["id"] for el in form["body"] if el["type"] != "markdown"]
        assert len(ids) == len(set(ids)), f"{f.name}: ids must be unique"
        for el in form["body"]:
            assert el["type"] in {"markdown", "textarea", "input", "dropdown", "checkboxes"}
            if el["type"] != "markdown":
                assert re.fullmatch(r"[\w-]+", el["id"]) and el["attributes"]["label"]
            if el["type"] == "dropdown":
                opts = el["attributes"]["options"]
                assert opts and len(opts) == len(set(opts))
    config = yaml.safe_load((FORMS / "config.yml").read_text(encoding="utf-8"))
    for link in config["contact_links"]:
        assert {"name", "url", "about"} <= set(link)


def test_citation_file_has_the_basic_fields():
    yaml = pytest.importorskip("yaml")
    cff = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    assert cff["cff-version"] == "1.2.0" and cff["title"] and cff["authors"] and cff["message"]
