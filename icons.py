# SPDX-License-Identifier: GPL-3.0-or-later
"""Coloured panel icons (icons/<name>.png, drawn by tools/make_icons.py)."""

import os

import bpy.utils.previews

DIR = os.path.join(os.path.dirname(__file__), "icons")
_previews = None


def _icon_id(name):
    global _previews
    if _previews is None:
        _previews = bpy.utils.previews.new()
    if name in _previews:
        return _previews[name].icon_id
    path = os.path.join(DIR, name + ".png")
    return _previews.load(name, path, "IMAGE").icon_id if os.path.isfile(path) else 0


def kw(name, fallback="BLANK1"):
    """Keyword argument for ``layout.label/prop/operator``: the coloured icon,
    or a built-in one when previews are unavailable (background mode)."""
    icon_id = _icon_id(name)
    return {"icon_value": icon_id} if icon_id else {"icon": fallback}


def clear():
    global _previews
    if _previews is not None:
        bpy.utils.previews.remove(_previews)
        _previews = None
