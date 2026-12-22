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
3. Run `pytest`. CI runs it on Linux with Python 3.10 to 3.14 and on Windows with 3.10 and 3.14, and runs it again against the built wheel.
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

## Releasing

For the maintainer. `.github/workflows/release.yml` does the work; nothing is uploaded by hand, and no PyPI password or token is stored anywhere ([trusted publishing](https://docs.pypi.org/trusted-publishers/)).

**Once, before the first release:**

1. On [pypi.org](https://pypi.org/manage/account/publishing/) (an account with two-factor login), add a pending publisher: project `rtlprint`, owner `ahsanishaq721`, repository `rtlprint`, workflow `release.yml`, environment `pypi`. Do the same on [test.pypi.org](https://test.pypi.org/manage/account/publishing/) with environment `testpypi`. A pending publisher does not reserve the name until the first upload.
2. Make the repository public. GitHub Free offers environments and required reviewers only for public repositories, and the workflow will not upload to PyPI from a private one. Then, on GitHub, **Settings → Environments**: create `pypi` with yourself as a required reviewer and deployments limited to tags `v*`, and create `testpypi`.

**Every release:**

1. Dry run: **Actions → release → Run workflow**. It builds, checks, runs every test against the wheel and uploads to TestPyPI. TestPyPI takes each version only once.
2. In one commit: set `__version__` in `src/rtlprint/__init__.py` (for example `0.1.0`); in `CHANGELOG.md` rename `[Unreleased]` to `[0.1.0] - YYYY-MM-DD`, start a new empty `[Unreleased]`, and update the link lines at the bottom; add `version` and `date-released` to `CITATION.cff`; set the three versions in `server.json`; for the first release, change the README's `git+https://...` install lines to `pip install rtlprint` and drop "not on PyPI yet" from its note (the check stops the release until both are done). `main` only takes pull requests with CI passing, so make this commit on a branch, open a pull request, merge it when CI is green, then `git switch main` and `git pull`.
3. Tag and push the tag:

   ```bash
   git tag -a v0.1.0 -m "RtlPrint 0.1.0"
   git push origin v0.1.0
   ```

4. Approve the `pypi` step on the Actions tab. The workflow stops if the tag and the version differ or the CHANGELOG has no section for it; otherwise it publishes to PyPI (with signed attestations) and creates the GitHub release from that CHANGELOG section, with the wheel and sdist attached, and lists the MCP server in the MCP Registry (`publish-mcp.yml`).
5. Set `__version__` to the next development version, for example `0.1.1.dev0`, with another pull request.

The rules for `main` (**Settings → Rules → Rulesets**) require the CI checks by their exact names. If you add or remove a Python version or an operating system in `ci.yml`, or rename a job, change the list there too. A required check that never runs blocks every pull request.

To check a build on your own machine: `python -m build`, then `python tools/check_dist.py dist`.

## Code of conduct

Be kind and assume good intent. See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

By contributing, you agree that your work is released under the [MIT License](../LICENSE).
