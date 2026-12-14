"""Check the built wheel and sdist before anyone installs them.

    python -m build
    python tools/check_dist.py dist                 # every build (CI)
    python tools/check_dist.py dist --tag v0.1.0    # a release: the tag must match the version
    python tools/check_dist.py --notes v0.1.0       # print that version's CHANGELOG section

Stops with a list of problems (exit 1) if a file the library needs is missing from the wheel,
if junk got into the sdist (local notes, caches, printer output), if the PyPI README still has a
link that only works inside the repository, or if a release tag and the version disagree.
Standard library only.
"""

from __future__ import annotations

import argparse
import email
import json
import re
import sys
import tarfile
import zipfile
from pathlib import Path

WHEEL_NEEDS = [
    "rtlprint/__init__.py",
    "rtlprint/guide.md",  # `rtlprint guide` and the MCP server read it
    "rtlprint/fonts/NotoNaskhArabic-Regular.ttf",
    "rtlprint/fonts/NotoNaskhArabic-Bold.ttf",
    "rtlprint/fonts/NotoSans-Regular.ttf",
    "rtlprint/fonts/NotoSans-Bold.ttf",
    "rtlprint/fonts/OFL-NotoNaskhArabic.txt",
    "rtlprint/fonts/OFL-NotoSans.txt",
]
WHEEL_LICENSES = ["LICENSE", "OFL-NotoNaskhArabic.txt", "OFL-NotoSans.txt"]
SDIST_NEEDS = ["pyproject.toml", "hatch_build.py", "README.md", "LICENSE", "CHANGELOG.md", "tests/conftest.py"]
SDIST_NEVER = re.compile(r"(^|/)(CLAUDE\.md|\.venv|__pycache__|\.pytest_cache|dist|build)(/|$)|\.(pyc|bin)$|(^|/)out\.png$")
WHEEL_MAX = 2_000_000  # bytes; 0.1.0 is about 0.7 MB, mostly the four fonts
SDIST_MAX = 5_000_000  # 0.1.0 is about 2.1 MB with the tests and pictures
NOT_FOR_A_RELEASE = ["not on PyPI", "git+https://github.com/ahsanishaq721/rtlprint"]  # true only before 0.1.0
RELATIVE = re.compile(r'\]\((?!https?://|mailto:)[^)]+\)|src="(?!https?://)[^"]*"')


def check(folder: Path, tag: str | None) -> list[str]:
    problems: list[str] = []
    wheels, sdists = sorted(folder.glob("*.whl")), sorted(folder.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        return [f"expected 1 wheel and 1 sdist in {folder}, found {len(wheels)} and {len(sdists)}"]
    wheel, sdist = wheels[0], sdists[0]

    with zipfile.ZipFile(wheel) as z:
        names = z.namelist()
        meta_name = next((n for n in names if n.endswith(".dist-info/METADATA")), None)
        if meta_name is None:
            return [f"{wheel.name} has no METADATA"]
        meta = email.message_from_bytes(z.read(meta_name))
    version = meta["Version"]

    for need in WHEEL_NEEDS:
        if need not in names:
            problems.append(f"wheel is missing {need}")
    licenses = [n.rsplit("/", 1)[-1] for n in names if ".dist-info/licenses/" in n]
    for lic in WHEEL_LICENSES:
        if lic not in licenses:
            problems.append(f"wheel has no licence file {lic}")
    for n in names:
        if "__pycache__" in n or n.endswith(".pyc"):
            problems.append(f"wheel carries a cache file: {n}")
    if wheel.stat().st_size > WHEEL_MAX:
        problems.append(f"wheel is {wheel.stat().st_size:,} bytes, over {WHEEL_MAX:,}: did something big get in?")

    readme = meta.get_payload()
    if meta["Description-Content-Type"] != "text/markdown" or len(readme) < 1000:
        problems.append("the PyPI README is missing or not markdown")
    for link in sorted({m.group(0) for m in RELATIVE.finditer(readme)}):
        problems.append(f"PyPI README keeps a link that only works in the repository: {link}")
    if "[!NOTE]" in readme or "[!WARNING]" in readme:
        problems.append("PyPI README keeps a GitHub alert that PyPI shows as plain text")

    with tarfile.open(sdist) as t:
        members = [m.name.split("/", 1)[1] for m in t.getmembers() if "/" in m.name]
    for need in SDIST_NEEDS:
        if need not in members:
            problems.append(f"sdist is missing {need}")
    for m in members:
        if SDIST_NEVER.search(m):
            problems.append(f"sdist carries a file it should not: {m}")
    if sdist.stat().st_size > SDIST_MAX:
        problems.append(f"sdist is {sdist.stat().st_size:,} bytes, over {SDIST_MAX:,}: did something big get in?")
    if f"-{version}." not in sdist.name:
        problems.append(f"sdist {sdist.name} and wheel version {version} differ")

    if tag is not None:
        if tag != f"v{version}":
            problems.append(f"tag {tag} does not match the version {version}: the tag must be v{version}")
        if re.search(r"dev|\+", version):
            problems.append(f"version {version} is a development version; set __version__ before tagging a release")
        for words in NOT_FOR_A_RELEASE:
            if words in readme:
                problems.append(f"the README still says \"{words}\": change it before a release")
    return problems


def server_json_problems(server: dict, version: str, readme: str) -> list[str]:
    """server.json is what the MCP Registry gets: its versions must be the released one, and the
    PyPI README must carry its name (the Registry checks that to prove the package is ours)."""
    problems = []
    found = [server.get("version")]
    for package in server.get("packages", []):
        found.append(package.get("version"))
        found += [a["value"].partition("==")[2] for a in package.get("runtimeArguments", []) if "==" in a.get("value", "")]
    if set(found) != {version}:
        problems.append(f"server.json says version {sorted(set(map(str, found)))}, the release is {version}")
    if not re.search(rf"mcp-name: {re.escape(server.get('name', ''))}(?=\s|-->|<|$)", readme):
        problems.append(f"the PyPI README has no \"mcp-name: {server.get('name')}\" line for the MCP Registry")
    return problems


def release_notes(changelog: str, tag: str) -> str:
    """The CHANGELOG section of one version ("## [0.1.0] - date" up to the next "## ["), without the
    link lines at the bottom of the file. Empty if the version has no section."""
    version = tag.removeprefix("v")
    lines, inside = [], False
    for line in changelog.splitlines():
        if line.startswith("## ["):
            inside = line.startswith(f"## [{version}]")
            continue
        if inside and not re.match(r"^\[[^\]]+\]: ", line):
            lines.append(line)
    return "\n".join(lines).strip()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("folder", type=Path, nargs="?", help="the folder python -m build wrote to (usually dist)")
    p.add_argument("--tag", help="the release tag, e.g. v0.1.0; it must equal v + the package version")
    p.add_argument("--notes", metavar="TAG", help="print the CHANGELOG section of TAG; fail if there is none")
    args = p.parse_args()
    if args.notes:
        changelog = (Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")
        notes = release_notes(changelog, args.notes)
        if not notes:
            print(f"FAIL: CHANGELOG.md has no '## [{args.notes.removeprefix('v')}]' section", file=sys.stderr)
            return 1
        print(notes)
        return 0
    if args.folder is None:
        p.error("give the dist folder, or --notes TAG")
    problems = check(args.folder, args.tag)
    if args.tag:
        root = Path(__file__).resolve().parent.parent
        wheel = next(args.folder.glob("*.whl"), None)
        if wheel is not None:
            with zipfile.ZipFile(wheel) as z:
                meta = email.message_from_bytes(z.read(next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))))
            server = json.loads((root / "server.json").read_text(encoding="utf-8"))
            problems += server_json_problems(server, args.tag.removeprefix("v"), meta.get_payload())
    for problem in problems:
        print(f"FAIL: {problem}")
    if not problems:
        print(f"OK: {', '.join(sorted(f.name for f in args.folder.iterdir() if f.suffix in {'.whl', '.gz'}))}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
