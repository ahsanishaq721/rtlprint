"""Build hook: the README that goes to PyPI.

PyPI shows the README from the package, away from the repository, so its relative links
(docs/images/..., DESIGN.md, #anchors) would point nowhere. This hook writes them as full
GitHub links, pinned to the release tag (v0.1.0), or to main for a .dev version, and turns
GitHub's "> [!NOTE]" into a bold "Note", which PyPI does not render. README.md itself is
not changed. A link to a file that does not exist stops the build.
"""

from __future__ import annotations

import os
import re

from hatchling.metadata.plugin.interface import MetadataHookInterface

REPO = "https://github.com/ahsanishaq721/rtlprint"
RAW = "https://raw.githubusercontent.com/ahsanishaq721/rtlprint"

_LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)\)")
_BADGE = re.compile(r"\[(!\[[^\]]*\]\([^)\s]+\))\]\(([^)\s]+)\)")
_SRC = re.compile(r'src="([^"]+)"')
_ALERT = re.compile(r"^> \[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]$", re.MULTILINE)


def ref_for(version: str) -> str:
    """The git ref the links point to: the release tag, or main for a development version."""
    return "main" if "dev" in version else f"v{version}"


def _is_relative(target: str) -> bool:
    return not re.match(r"^[a-z][a-z0-9+.-]*:", target, re.IGNORECASE)


def pypi_readme(text: str, version: str, root: str) -> str:
    """Return the README with every relative link and picture made absolute."""
    ref = ref_for(version)

    def absolute(target: str, image: bool) -> str:
        if target.startswith("#"):
            return f"{REPO}/blob/{ref}/README.md{target}"
        path, _, anchor = target.partition("#")
        full = os.path.join(root, path)
        if not os.path.exists(full):
            raise ValueError(f"README links to {path}, which does not exist")
        if image:
            return f"{RAW}/{ref}/{path}"
        kind = "tree" if os.path.isdir(full) else "blob"
        return f"{REPO}/{kind}/{ref}/{path}" + (f"#{anchor}" if anchor else "")

    def link(m: re.Match) -> str:
        bang, label, target = m.groups()
        if not _is_relative(target):
            return m.group(0)
        return f"{bang}[{label}]({absolute(target, image=bool(bang))})"

    def src(m: re.Match) -> str:
        target = m.group(1)
        return m.group(0) if not _is_relative(target) else f'src="{absolute(target, image=True)}"'

    def badge(m: re.Match) -> str:  # a picture that is itself a link: [![alt](img)](target)
        inner, target = m.groups()
        inner = _LINK.sub(link, inner)
        return f"[{inner}]({absolute(target, image=False) if _is_relative(target) else target})"

    text = _BADGE.sub(badge, text)
    text = _LINK.sub(link, text)
    text = _SRC.sub(src, text)
    return _ALERT.sub(lambda m: f"> **{m.group(1).title()}**", text)


class CustomMetadataHook(MetadataHookInterface):
    def update(self, metadata: dict) -> None:
        with open(os.path.join(self.root, "README.md"), encoding="utf-8") as f:
            text = f.read()
        metadata["readme"] = {
            "content-type": "text/markdown",
            "text": pypi_readme(text, metadata["version"], self.root),
        }
