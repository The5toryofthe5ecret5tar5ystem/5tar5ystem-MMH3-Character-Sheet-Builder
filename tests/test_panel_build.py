# ComfyUI-H3-Character-Sheet - the panel's own build tag.
# Distributed under GNU GPL v3.0. See repository LICENSE.

"""The browser must never be handed a cached panel under a new build's name.

``h3sheet_ui.js`` imports the panel with a cache-busting query, and that query is what makes a
ComfyUI page pick up a changed ``h3sheet_core.mjs`` at all: the module URL is the cache key, so a
new build served under the old key silently keeps the old panel - which is exactly how the
Video/Image switch "did not appear" in a running install while the file on disk (and the file the
server was serving) already had it.
"""

from __future__ import annotations

import pathlib
import re

WEB = pathlib.Path(__file__).resolve().parents[1] / "web" / "js"


def test_the_core_module_is_imported_under_the_current_build_tag():
    core = (WEB / "h3sheet_core.mjs").read_text(encoding="utf-8")
    ui = (WEB / "h3sheet_ui.js").read_text(encoding="utf-8")
    found = re.search(r'export const PANEL_BUILD = "([^"]+)"', core)
    assert found, "PANEL_BUILD is what the title's tooltip shows; keep it"
    build = found.group(1)
    assert f'"./h3sheet_core.mjs?boot={build}"' in ui, (
        f"h3sheet_ui.js must import the panel as ?boot={build}: bump the query with PANEL_BUILD "
        "or a browser serves the previous panel from cache"
    )


def test_the_panel_still_imports_only_its_two_comfy_modules():
    """The core stays DOM-only (no ComfyUI imports), which is what lets its tests run alone."""
    core = (WEB / "h3sheet_core.mjs").read_text(encoding="utf-8")
    assert "from \"./h3sheet_ui.js\"" not in core
    assert "scripts/api.js" not in core
