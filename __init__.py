# SPDX-License-Identifier: GPL-3.0-or-later
"""Wilma Gobos: procedural gobo spot lights for Blender 5.2."""

bl_info = {
    "name": "Wilma Gobos",
    "author": "Wilma Studio",
    "version": (1, 4, 5),
    "blender": (5, 2, 0),
    "location": "View3D > Sidebar > Wilma Gobos",
    "description": "Procedural gobo spot lights with pattern thumbnails",
    "category": "Lighting",
}

import bpy
from bpy.app.handlers import persistent

from . import ops, props, rig, thumbs, ui

_owner = object()


def _subscribe():
    bpy.msgbus.clear_by_owner(_owner)
    bpy.msgbus.subscribe_rna(key=(bpy.types.Light, "type"), owner=_owner, args=(),
                             notify=rig.sync_types)
    # Reflect the active light's own gobo in the browser when the user
    # clicks a different Wilma light (instead of leaving the last picked one).
    bpy.msgbus.subscribe_rna(key=(bpy.types.LayerObjects, "active"), owner=_owner,
                             args=(), notify=props._sync_active_preset)


@persistent
def _on_load(*_args):
    """Rebuild node groups saved with an older add-on version, keep every
    Wilma light pointed at the exclude collection, and refresh subscriptions
    (they are cleared when a file loads)."""
    try:
        rig.upgrade_file()
        rig.sync_excludes()
        rig.sync_types()
        props._sync_active_preset()
    except Exception as e:  # never block file loading
        print("Wilma Gobos: upgrade failed:", e)
    _subscribe()


def register():
    props.register()
    ops.register()
    ui.register()
    bpy.app.handlers.load_post.append(_on_load)
    if rig.sync_excludes not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(rig.sync_excludes)
    _subscribe()
    props._sync_active_preset()
    rig.sync_excludes()


def unregister():
    bpy.msgbus.clear_by_owner(_owner)
    if rig.sync_excludes in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(rig.sync_excludes)
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    ui.unregister()
    ops.unregister()
    props.unregister()
    thumbs.clear()
