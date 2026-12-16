# SPDX-License-Identifier: GPL-3.0-or-later
"""Preview thumbnails of the presets (thumbs/<preset id>.png)."""

import os

import bpy.utils.previews

DIR = os.path.join(os.path.dirname(__file__), "thumbs")
_previews = None


def icon(key):
    """Icon id of thumbs/<key>.png, or 0 when there is no such thumbnail."""
    global _previews
    if _previews is None:
        _previews = bpy.utils.previews.new()
    if key in _previews:
        return _previews[key].icon_id
    path = os.path.join(DIR, key + ".png")
    if not os.path.isfile(path):
        return 0
    return _previews.load(key, path, "IMAGE").icon_id


def clear():
    global _previews
    if _previews is not None:
        bpy.utils.previews.remove(_previews)
        _previews = None
