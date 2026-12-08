# Contributing to RtlPrint

Thanks for helping. The most useful thing right now isn't code: it's a **printer report**. RtlPrint hasn't been tested on real printers yet, so if you have a thermal printer, print a receipt and [tell us what came out](https://github.com/ahsanishaq721/rtlprint/issues/new?template=2-printer-report.yml). A photo of the paper helps a lot, even when it went wrong.

## Report a bug

[Open a bug report](https://github.com/ahsanishaq721/rtlprint/issues/new?template=1-bug-report.yml). Please include the smallest code or JSON template that shows the problem, and a picture if it's about how the receipt looks. If you can't share your real receipt, change the names and numbers.

Security problems go through [SECURITY.md](SECURITY.md), not a public issue.

## Set up

You need Python 3.10 or newer.

```bash
git clone https://github.com/ahsanishaq721/rtlprint
cd rtlprint
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

All tests should pass before you change anything. If they don't, that's a bug: please report it.

## Make a change

1. For anything bigger than a small fix, open an issue first and say what you want to change. It saves you work if the idea doesn't fit.
2. Add a test for your change. A bug fix gets a test that fails without the fix.
3. Run `pytest`. CI runs it on Windows and Linux with Python 3.10 and 3.13.
4. Open a pull request and fill in the short template.

## Things that are easy to get wrong

- **Pixels.** `tests/golden/` holds a saved receipt image. If your change moves pixels on purpose, run `pytest --update-golden` and put a before and after picture in the pull request. If it moves pixels by accident, that's what the test is for.
- **The template format** is written in one place: `src/rtlprint/guide.md`. The agent skill has a copy, so after you edit the guide, copy it: `cp src/rtlprint/guide.md skills/rtlprint/references/template.md`. A test checks the two match.
- **README pictures** come from `python docs/make_images.py`. Run it again if you change how receipts look.
- **Error messages** say what's wrong and how to fix it, for example *"scale 0 makes the text 0 dots tall; use a scale from 0.38 to 10.6"*. Bad input raises `ValueError` (or `TemplateError` for templates); it never crashes and never gets guessed.
- **Invisible and lookalike characters** go in code as escapes: write `"⃁"` for the riyal sign, not the sign itself. Some editors quietly swap it, and U+20C0 looks almost the same.
- **New dependencies:** please ask in an issue first. RtlPrint installs with pip alone, with no system libraries, and that should stay true.

## How the code works

[DESIGN.md](../DESIGN.md) explains the pieces (shaping, bidi, layout, the printer bytes, QR codes) and why each one is built the way it is.

## Code of conduct

Be kind and assume good intent. See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

By contributing, you agree that your work is released under the [MIT License](../LICENSE).
