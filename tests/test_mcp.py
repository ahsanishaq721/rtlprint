"""The MCP server (rtlprint-mcp), driven through the official MCP client: in memory for speed, and
once as a real stdio subprocess, the way Claude, Codex, Cursor and the others start it."""

import asyncio
import base64
import io
import json
import re
import sys
from pathlib import Path

import pytest
from PIL import Image

pytest.importorskip("mcp")
from mcp import Client, StdioServerParameters  # noqa: E402

from rtlprint import from_dict  # noqa: E402
from rtlprint import mcp_server  # noqa: E402

CAFE = {"paper": "58mm", "lines": [{"title": "مقهى"}, {"row": ["قهوة / Coffee", "12.50"]}, {"total": ["Total", "12.50 \u20c1"]}]}
TOOLS = {"receipt_guide", "render_receipt", "save_receipt", "check_receipt", "check_totals", "decode_zatca_qr"}


def call(name, args=None, server=mcp_server.mcp):
    async def go():
        async with Client(server) as c:
            return await c.call_tool(name, args or {})

    return asyncio.run(go())


def tools():
    async def go():
        async with Client(mcp_server.mcp) as c:
            return (await c.list_tools()).tools, c.instructions

    return asyncio.run(go())


def text(result):
    return "\n".join(x.text for x in result.content if x.type == "text")


# ---- what clients see -----------------------------------------------------------------------

def test_tool_list_names_and_hints():
    listed, _ = tools()
    assert {t.name for t in listed} == TOOLS
    by = {t.name: t.annotations for t in listed}
    for name in TOOLS - {"save_receipt"}:
        assert by[name].read_only_hint is True
    assert by["save_receipt"].read_only_hint is False and by["save_receipt"].destructive_hint is False


def test_names_and_schemas_work_in_every_client():
    listed, instructions = tools()
    for t in listed:
        assert re.fullmatch(r"[A-Za-z0-9_]{1,64}", t.name)            # spec: 1-128 of [A-Za-z0-9_.-]
        assert len(f"mcp_rtlprint_{t.name}") <= 63                   # Gemini CLI cuts longer names
        assert t.description and len(t.description) < 1000
        schema = json.dumps(t.input_schema)
        for word in ('"anyOf"', '"oneOf"', '"allOf"', '"$ref"', '"$defs"'):  # Gemini and others reject or flatten these
            assert word not in schema, (t.name, word)
    assert len(instructions) <= 512  # Codex keeps only the first 512 characters


# ---- render -----------------------------------------------------------------------------------

def test_render_returns_the_same_picture_as_the_library():
    r = call("render_receipt", {"template": CAFE})
    assert not r.is_error
    img = next(x for x in r.content if x.type == "image")
    assert img.mime_type == "image/png"
    got = Image.open(io.BytesIO(base64.b64decode(img.data)))
    assert got.tobytes() == from_dict(CAFE).image().convert("L").convert("1").tobytes()
    assert "384 x" in text(r)


def test_render_accepts_the_template_as_json_text():
    assert not call("render_receipt", {"template": json.dumps(CAFE)}).is_error
    bad = call("render_receipt", {"template": "{not json"})
    assert bad.is_error and "not valid JSON" in text(bad)


def test_every_mistake_comes_back_as_a_tool_error_the_model_can_read():
    r = call("render_receipt", {"template": {"lines": [{"txt": "x"}, {"text": "y", "scale": 0}]}})
    assert r.is_error
    msg = text(r)
    assert "2 problems" in msg and "did you mean 'text'" in msg and "lines[1]" in msg and "receipt_guide" in msg


def test_warnings_are_shown_to_the_model():
    r = call("render_receipt", {"template": {"lines": [{"total": ["Total", "10 \u20c0"]}]}})
    assert not r.is_error and "LookalikeWarning" in text(r) and "U+20C1" in text(r)


def test_the_guide_example_renders_cleanly():
    guide = text(call("receipt_guide"))
    blocks = re.findall(r"```json\n(.*?)```", guide, re.S)
    assert len(blocks) >= 2
    for block in blocks:
        r = call("render_receipt", {"template": json.loads(block)})
        assert not r.is_error and "Warnings" not in text(r), text(r)


# ---- files --------------------------------------------------------------------------------------

def test_no_file_can_be_read_without_a_logo_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("RTLPRINT_LOGO_DIR", raising=False)
    Image.new("L", (20, 20), 0).save(tmp_path / "l.png")
    r = call("render_receipt", {"template": {"lines": [{"logo": str(tmp_path / "l.png")}]}})
    assert r.is_error and "files are not allowed" in text(r)


def test_logo_folder_allows_only_files_inside_it(tmp_path, monkeypatch):
    inside = tmp_path / "logos"
    inside.mkdir()
    Image.new("L", (20, 20), 0).save(inside / "l.png")
    Image.new("L", (20, 20), 0).save(tmp_path / "secret.png")
    monkeypatch.setenv("RTLPRINT_LOGO_DIR", str(inside))
    assert not call("render_receipt", {"template": {"lines": [{"logo": "l.png"}]}}).is_error
    for path in ("../secret.png", str(tmp_path / "secret.png")):
        r = call("render_receipt", {"template": {"lines": [{"logo": path}]}})
        assert r.is_error and "only files inside" in text(r)


def test_save_writes_png_and_printer_bytes_and_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.setenv("RTLPRINT_OUTPUT_DIR", str(tmp_path / "out"))
    first = call("save_receipt", {"template": CAFE, "name": "../../order 1042"})
    second = call("save_receipt", {"template": CAFE, "name": "../../order 1042"})
    assert not first.is_error and not second.is_error
    files = sorted(p.name for p in (tmp_path / "out").iterdir())
    assert files == ["order-1042-2.bin", "order-1042-2.png", "order-1042.bin", "order-1042.png"]
    assert (tmp_path / "out" / "order-1042.bin").read_bytes().startswith(b"\x1b@")
    assert not list(tmp_path.glob("*.png"))  # nothing escaped the output folder


def test_save_reports_a_folder_it_cannot_write(tmp_path, monkeypatch):
    blocker = tmp_path / "a-file"
    blocker.write_text("x")
    monkeypatch.setenv("RTLPRINT_OUTPUT_DIR", str(blocker / "sub"))
    r = call("save_receipt", {"template": CAFE})
    assert r.is_error and "cannot write" in text(r)


# ---- check and ZATCA -------------------------------------------------------------------------------

def test_check_says_when_there_is_no_qr_and_rates_a_qr():
    assert "no QR code" in text(call("check_receipt", {"template": CAFE}))
    pytest.importorskip("zxingcpp")
    r = call("check_receipt", {"template": {**CAFE, "lines": [*CAFE["lines"], {"qr": "https://example.com/r/1"}]}})
    assert not r.is_error and "SAFE" in text(r)


def test_decode_zatca_qr_gives_fields_and_clear_errors():
    from rtlprint import zatca

    payload = zatca.encode("مقهى النخلة", "300123456700003", "2026-12-05T10:30:00Z", "48.50", "6.33")
    r = call("decode_zatca_qr", {"text": payload})
    assert not r.is_error and r.structured_content["seller"] == "مقهى النخلة"
    bad = call("decode_zatca_qr", {"text": "not base64!"})
    assert bad.is_error and "Base64" in text(bad)


# ---- the real thing: a stdio subprocess ---------------------------------------------------------

@pytest.mark.parametrize("command", [["-m", "rtlprint.mcp_server"], ["-m", "rtlprint", "mcp"]], ids=["rtlprint-mcp", "rtlprint mcp"])
def test_stdio_server_starts_and_answers(tmp_path, command):
    params = StdioServerParameters(command=sys.executable, args=command, env=None, cwd=str(tmp_path))

    async def go():
        async with Client(params) as c:
            names = {t.name for t in (await c.list_tools()).tools}
            r = await c.call_tool("render_receipt", {"template": CAFE})
            return names, r

    names, r = asyncio.run(go())
    assert names == TOOLS
    assert not r.is_error and any(x.type == "image" for x in r.content)


def test_stdout_carries_only_protocol_messages(tmp_path):
    """The stdio rule: nothing but JSON-RPC lines on stdout, even when a tool fails or warns.
    Read the raw bytes, because the client library quietly skips a bad line."""
    import subprocess

    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "raw-test", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "render_receipt", "arguments": {"template": {
            "lines": [{"total": ["Total", "10 \u20c0"]}]}}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "render_receipt", "arguments": {"template": {"lines": [{"txt": 1}]}}}},
    ]
    feed = "".join(json.dumps(m) + "\n" for m in msgs).encode("utf-8")
    proc = subprocess.Popen([sys.executable, "-m", "rtlprint.mcp_server"], cwd=tmp_path,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out_lines, seen = [], set()
    try:
        proc.stdin.write(feed)
        proc.stdin.flush()
        while seen != {1, 2, 3}:
            line = proc.stdout.readline()
            assert line, proc.stderr.read().decode("utf-8", "replace")[-2000:]
            out_lines.append(line)
            msg = json.loads(line)  # fails on any stray text
            seen.add(msg.get("id"))
    finally:
        proc.kill()
        proc.wait(timeout=10)
    # A refused template is a normal answer, not news: clients show stderr to the user as noise.
    assert b"failed" not in proc.stderr.read()
    replies = {json.loads(x)["id"]: json.loads(x) for x in out_lines if "id" in json.loads(x)}
    assert replies[2]["result"].get("isError") in (None, False)
    assert replies[3]["result"]["isError"] is True


def test_cli_help_and_version(capsys):
    assert mcp_server.main(["--version"]) == 0
    assert "rtlprint-mcp" in capsys.readouterr().out
    assert mcp_server.main(["serve"]) == 2


def test_allow_files_folder_in_the_library(tmp_path):
    (tmp_path / "logos").mkdir()
    Image.new("L", (20, 20), 0).save(tmp_path / "logos" / "l.png")
    Image.new("L", (20, 20), 0).save(tmp_path / "x.png")
    assert from_dict({"lines": [{"logo": "l.png"}]}, allow_files=tmp_path / "logos").image()
    with pytest.raises(Exception, match="only files inside"):
        from_dict({"lines": [{"logo": "../x.png"}]}, allow_files=tmp_path / "logos")
    with pytest.raises(ValueError, match="does not exist"):
        from_dict({"lines": [{"text": "x"}]}, allow_files=tmp_path / "missing")
    assert Path(tmp_path / "x.png").exists()


# ---- check_totals: the numbers read from a photo ---------------------------------------------------

READING = {
    "items": [{"qty": "2", "price": "6.50", "amount": "13.00"}, {"qty": "1", "price": "41.00", "amount": None}],
    "total": "54.00", "vat_rate": "15", "paid": "100.00", "change": "46.00",
}


def test_check_totals_answers_in_text_and_names_what_is_missing():
    r = call("check_totals", {"reading": READING})
    assert not r.is_error
    answer = text(r)
    assert answer.startswith("Receipt arithmetic:") and "MISSING  item 2" in answer and "ask the owner" in answer
    assert "both ways agree" in answer and "OK       item 1: 2 x 6.50 = 13.00" in answer


def test_check_totals_catches_a_misread_digit_and_accepts_json_text():
    wrong = {**READING, "items": [{"qty": "8", "price": "6.50", "amount": "13.00"}, {"amount": "41.00"}]}
    r = call("check_totals", {"reading": json.dumps(wrong)})          # some clients send the object as JSON text
    assert not r.is_error and "MISMATCH item 1" in text(r) and "a digit was probably misread" in text(r)


def test_check_totals_bad_input_is_a_tool_error_the_model_can_read():
    for bad, part in (({"items": [{"amount": "13.00 SAR"}]}, "write only the digits"),
                      ({"items": [{"amount": "1"}], "totl": "1"}, "did you mean 'total'"),
                      ("{not json", "not valid JSON"),
                      ({"items": []}, "at least one line")):
        r = call("check_totals", {"reading": bad})
        assert r.is_error and part in text(r), text(r)
        assert "Traceback" not in text(r)


def test_check_totals_schema_has_no_features_some_clients_reject():
    listed, _ = tools()
    schema = json.dumps(next(t for t in listed if t.name == "check_totals").input_schema)
    for word in ("anyOf", "oneOf", "$ref", "allOf"):
        assert word not in schema
    assert '"type": ["' not in schema                                # Gemini wants one type word, not a list
    assert next(t for t in listed if t.name == "check_totals").annotations.read_only_hint is True
