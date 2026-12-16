# SPDX-License-Identifier: GPL-3.0-or-later
"""Prebuilt node-group library.

Building a pattern from Python takes from a fraction of a second up to
several seconds (Blender re-evaluates the whole tree after every node edit).
So the add-on ships every node group baked into ``data/patterns.blend`` and
simply appends the one it needs - a few milliseconds. When the library is
missing or out of date, callers fall back to building the group from code.

Rebuild the library after changing a pattern: ``tools/build_library.py``.
Set the environment variable ``WILMA_GOBO_DEV=1`` to ignore the library
while developing patterns.
"""

import json
import os

import bpy

from .constants import GROUP_VERSION_KEY

_DATA = os.path.join(os.path.dirname(__file__), "data")
PATH = os.path.join(_DATA, "patterns.blend")
DEPENDENCIES_PATH = os.path.join(_DATA, "patterns.json")  # {group: [nested groups]}

_dependencies = None


def available():
    return os.path.isfile(PATH) and not os.environ.get("WILMA_GOBO_DEV")


def dependencies():
    """{group name: [names of the groups nested inside it]}."""
    global _dependencies
    if _dependencies is None:
        try:
            with open(DEPENDENCIES_PATH, encoding="utf-8") as f:
                _dependencies = json.load(f)
        except (OSError, ValueError):
            _dependencies = {}
    return _dependencies


def load(name, version):
    """Append node group ``name`` (with the groups nested in it) and return it.

    Returns None when the library cannot provide a current copy, so the caller
    can build the group itself. A stale copy of the group already in the file
    (saved by an older version) is replaced: its users move to the new one.
    Nested groups that are already current in the file are reused.
    """
    if not available():
        return None
    groups = bpy.data.node_groups
    names = [name, *dependencies().get(name, ())]
    reused, replaced = {}, {}
    for n in names:
        existing = groups.get(n)
        if existing is None:
            continue
        if n != name and existing.get(GROUP_VERSION_KEY) == version:
            reused[n] = existing
        else:
            existing.name = n + ".stale"
            replaced[n] = existing

    loaded = _append(names)
    if loaded is None or loaded[0].get(GROUP_VERSION_KEY) != version:
        for ng in loaded or ():
            groups.remove(ng)
        for n, existing in {**replaced}.items():
            existing.name = n
        return None

    for n, ng in zip(names, loaded, strict=True):
        ng.use_fake_user = False  # like any other group: freed when unused
        if n in reused:  # the file already has a good copy of this one
            ng.user_remap(reused[n])
            groups.remove(ng)
        elif n in replaced:
            replaced[n].user_remap(ng)
            groups.remove(replaced[n])
    return loaded[0]


def _append(names):
    try:
        with bpy.data.libraries.load(PATH, link=False) as (src, dst):
            if any(n not in src.node_groups for n in names):
                return None
            dst.node_groups = list(names)
    except (OSError, RuntimeError):
        return None
    return list(dst.node_groups)
