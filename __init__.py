# SPDX-License-Identifier: GPL-3.0-or-later
"""Wilma Gobos: procedural gobo spot lights for Blender 5.2."""

bl_info = {
    "name": "Wilma Gobos",
    "author": "Wilma Studio",
    "version": (1, 5, 2),
    "blender": (5, 2, 0),
    "location": "View3D > Sidebar > Wilma Gobos",
    "description": "Procedural gobo spot lights with pattern thumbnails",
    "category": "Lighting",
}

import bpy
from bpy.app.handlers import persistent

from . import icons, linking, ops, props, rig, thumbs, ui

_owner = object()  # owner of the msgbus subscriptions


def _subscribe():
    bpy.msgbus.clear_by_owner(_owner)
    # rebuild the plane drivers when a lamp's type changes
    bpy.msgbus.subscribe_rna(key=(bpy.types.Light, "type"), owner=_owner, args=(),
                             notify=rig.sync_types)
    # show a gobo light's own preset in the browser when it becomes active
    bpy.msgbus.subscribe_rna(key=(bpy.types.LayerObjects, "active"), owner=_owner, args=(),
                             notify=props.sync_active_preset)


def _prepare_file():
    """Replace node groups saved by an older version, re-point the lights at
    the exclude collection and show the active light's preset."""
    rig.upgrade_file()
    linking.sync()
    rig.sync_types()
    props.sync_active_preset()


@persistent
def _on_load(*_args):
    try:
        _prepare_file()
    except Exception as exc:  # never block loading a file
        print("Wilma Gobos: could not prepare the file:", exc)
    _subscribe()


def _after_register():
    """Timer: Blender hides bpy.data while an add-on registers, so everything
    that reads the file waits until registration is over."""
    try:
        _prepare_file()
    except Exception as exc:
        print("Wilma Gobos: could not prepare the file:", exc)


def register():
    try:
        props.register()
        ops.register()
        ui.register()
        bpy.app.handlers.load_post.append(_on_load)
        bpy.app.handlers.depsgraph_update_post.append(linking.on_depsgraph)
        _subscribe()
        bpy.app.timers.register(_after_register, first_interval=0.1)
    except Exception:
        unregister()  # leave nothing half-registered behind
        raise


def unregister():
    if bpy.app.timers.is_registered(_after_register):
        bpy.app.timers.unregister(_after_register)
    bpy.msgbus.clear_by_owner(_owner)
    for handlers, func in ((bpy.app.handlers.depsgraph_update_post, linking.on_depsgraph),
                           (bpy.app.handlers.load_post, _on_load)):
        if func in handlers:
            handlers.remove(func)
    ui.unregister()
    ops.unregister()
    props.unregister()
    thumbs.clear()
    icons.clear()
