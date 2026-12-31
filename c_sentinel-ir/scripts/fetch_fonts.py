"""
fetch_fonts.py - download the console's fonts so the page serves them itself.

The page's security policy blocks other sites, so the three font files are
committed under `console/static/fonts/`. Run this again after using a new icon:

    python scripts/fetch_fonts.py

The icon font is a subset. Its list is every quoted word in the page's files
that is also an icon name, written to `icons.txt`, which
`console/tests/test_fonts.py` compares with the icons the page uses.

Author: Colile
"""

from __future__ import annotations

import re
import urllib.request
from pathlib import Path

_STATIC_DIR = Path(__file__).resolve().parent.parent / "console" / "static"
_FONT_DIR = _STATIC_DIR / "fonts"
_CSS = "https://fonts.googleapis.com/css2?family="
_TEXT_FONTS = {
    "roboto.woff2": "Roboto:wght@400..700",
    "roboto-mono.woff2": "Roboto+Mono",
}
_ICON_FONT = "Material+Symbols+Outlined:opsz,wght,FILL,GRAD@20..48,400,0..1,0"
_ICON_NAMES = (
    "https://raw.githubusercontent.com/google/material-design-icons/master/"
    "variablefont/MaterialSymbolsOutlined%5BFILL%2CGRAD%2Copsz%2Cwght%5D.codepoints"
)
# Google chooses the files by browser. A shorter string than this one gets a
# font with a single weight, which shows all text in bold.
_BROWSER = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)


def _download(url: str) -> bytes:
    """Purpose: fetch one file. Inputs: an https URL. Output: its bytes."""
    request = urllib.request.Request(url, headers={"User-Agent": _BROWSER})  # noqa: S310
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
        return response.read()


def latin_font_url(stylesheet: str) -> str:
    """Purpose: the font file for English text. Inputs: Google's stylesheet, which
    lists one file per alphabet with latin last. Output: the file's URL."""
    return re.findall(r"url\((https://fonts\.gstatic\.com/[^)]+)\)", stylesheet)[-1]


def icons_used(known: set[str]) -> list[str]:
    """Purpose: the icon names in the page's files. Inputs: known - every icon
    name. Output: a sorted list; it may hold a few ordinary words as well."""
    text = "".join(
        path.read_text(encoding="utf-8")
        for pattern in ("*.js", "*.html") for path in _STATIC_DIR.glob(pattern)
    )
    settings = (_STATIC_DIR.parent / "stack_status.py").read_text(encoding="utf-8")
    return sorted(set(re.findall(r"""['">]([a-z0-9_]+)['"<]""", text + settings)) & known)


def main() -> int:
    """Purpose: write the fonts and the icon list. Inputs: none. Output: 0."""
    _FONT_DIR.mkdir(exist_ok=True)
    known = {line.split()[0] for line in _download(_ICON_NAMES).decode().splitlines() if line}
    icons = icons_used(known)
    families = {
        **_TEXT_FONTS,
        "material-symbols.woff2": f"{_ICON_FONT}&icon_names={','.join(icons)}",
    }
    for name, family in families.items():
        content = _download(latin_font_url(_download(_CSS + family).decode()))
        (_FONT_DIR / name).write_bytes(content)
        print(f"{name}: {len(content) // 1024} KB")
    (_FONT_DIR / "icons.txt").write_text("\n".join(icons) + "\n", encoding="utf-8", newline="\n")
    print(f"Icons: {len(icons)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
