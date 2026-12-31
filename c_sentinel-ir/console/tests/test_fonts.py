"""
test_fonts.py - the page's icons and fonts all come from its own folder.

An icon missing from the subset shows as its name in plain text, which is easy
to overlook in a review.

Author: Colile
"""

from __future__ import annotations

import re

import pytest

from console.settings import PROJECT_ROOT

_STATIC = PROJECT_ROOT / "console" / "static"
_PAGES = sorted(path for path in _STATIC.iterdir() if path.suffix in (".html", ".js", ".css"))
_ICON_USES = re.compile(
    r"""(?:\bicon\(|emptyState\(|iconName:\s*)'([a-z0-9_]+)'"""
    r"""|material-symbols-outlined[^>]*>([a-z0-9_]+)<"""
)


def test_every_icon_is_in_the_subset() -> None:
    """Run scripts/fetch_fonts.py when this fails."""
    text = "".join(path.read_text(encoding="utf-8") for path in _PAGES)
    used = {first or second for first, second in _ICON_USES.findall(text)}
    included = set((_STATIC / "fonts" / "icons.txt").read_text(encoding="utf-8").split())
    assert used and used <= included, f"not in the subset: {sorted(used - included)}"


@pytest.mark.parametrize("path", _PAGES, ids=lambda path: path.name)
def test_nothing_is_loaded_from_another_site(path) -> None:
    """A link may point elsewhere; a script, stylesheet or font may not."""
    text = path.read_text(encoding="utf-8")
    assert not re.findall(r"""(?:<script[^>]+src=|<link[^>]+href=|url\()["']?https?://""", text)
