# SPDX-License-Identifier: GPL-3.0-or-later
"""Collections and light linking.

Every add-on light lives in the shared "Wilma Gobos" collection. Objects put
in the shared "Wilma Excluded" collection (dragged in the Outliner or added
with the panel button) are skipped by every Wilma light, using Blender's
Light Linking (4.3+; Cycles and EEVEE).
"""

import bpy
from bpy.app.handlers import persistent

from . import rig
from .constants import COLLECTION_NAME, EXCLUDED_COLLECTION_NAME, PLANE_TAG

_last_state = {}  # signature of the last sync, so an unchanged scene costs nothing


# -- collections ---------------------------------------------------------------------------


def _is_linked(tree, coll):
    """True when ``coll`` is ``tree`` or one of its descendants."""
    return tree is coll or any(_is_linked(child, coll) for child in tree.children)


def _ensure_collection(name, scene):
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
    if scene is not None and not _is_linked(scene.collection, coll):
        scene.collection.children.link(coll)
    return coll


def wilma_collection(context):
    """The shared "Wilma Gobos" collection (created and linked on first use)."""
    return _ensure_collection(COLLECTION_NAME, context.scene)


def in_wilma_collection(ob):
    return any(c.name == COLLECTION_NAME for c in ob.users_collection)


def wilma_lights():
    """Every add-on light: gobo spot lights and the 3-point area lights."""
    return [ob for ob in bpy.data.objects
            if ob.type == "LIGHT" and (in_wilma_collection(ob) or rig.plane_of(ob) is not None)]


def has_wilma_setup():
    """True when the file has Wilma lights or an exclude list in use."""
    coll = bpy.data.collections.get(EXCLUDED_COLLECTION_NAME)
    if coll is not None and len(coll.objects):
        return True
    return bool(wilma_lights())


# -- exclude list ---------------------------------------------------------------------------


def excluded_collection(context=None):
    """The shared "Wilma Excluded" collection, linked to the scene so objects
    can be dragged into it in the Outliner."""
    scene = getattr(context if context is not None else bpy.context, "scene", None)
    return _ensure_collection(EXCLUDED_COLLECTION_NAME, scene)


def excluded_objects():
    coll = bpy.data.collections.get(EXCLUDED_COLLECTION_NAME)
    return list(coll.objects) if coll else []


def _mark_members_excluded(coll):
    """Every member is an EXCLUDE receiver however it got in: new members
    default to INCLUDE, which would mean "light ONLY these"."""
    for member in (*coll.collection_objects, *coll.collection_children):
        if member.light_linking.link_state != "EXCLUDE":
            member.light_linking.link_state = "EXCLUDE"


def can_exclude(ob):
    """Lights and the hidden gobo planes are never excluded."""
    return ob is not None and ob.type != "LIGHT" and not ob.get(PLANE_TAG)


def add_exclude(ob, context=None):
    """Put ``ob`` on the exclude list: no Wilma light will illuminate it."""
    if not can_exclude(ob):
        return False
    coll = excluded_collection(context)
    if ob.name not in coll.objects:
        coll.objects.link(ob)
    _mark_members_excluded(coll)
    return True


def remove_exclude(ob):
    """Take ``ob`` off the exclude list; Wilma lights light it again."""
    coll = bpy.data.collections.get(EXCLUDED_COLLECTION_NAME)
    if ob is None or coll is None or ob.name not in coll.objects:
        return False
    coll.objects.unlink(ob)
    return True


def link_exclude(lamp_ob, context=None):
    """Point one lamp's light-linking receiver at the exclude collection
    right away (used when a light is created)."""
    try:
        lamp_ob.light_linking.receiver_collection = excluded_collection(context)
    except (AttributeError, RuntimeError):
        return False
    lamp_ob.update_tag()
    return True


def _migrate_old_collection(old, coll):
    """Move the members of a per-light exclude collection (v1.4.4) over."""
    for ob in list(old.objects):
        if ob.name not in coll.objects:
            coll.objects.link(ob)
        old.objects.unlink(ob)
    if old.name.endswith(" Exclude") and not old.objects:
        bpy.data.collections.remove(old)


def sync(scene=None):
    """Keep every Wilma light pointed at the shared exclude collection and
    every member of it in EXCLUDE state. This is what makes dragging objects
    into "Wilma Excluded" in the Outliner work. Cheap when nothing changed."""
    if (EXCLUDED_COLLECTION_NAME not in bpy.data.collections
            and COLLECTION_NAME not in bpy.data.collections):
        _last_state.clear()
        return
    lights = wilma_lights()
    coll = bpy.data.collections.get(EXCLUDED_COLLECTION_NAME)
    if coll is None and not lights:
        _last_state.clear()
        return
    scene = scene or getattr(bpy.context, "scene", None)
    signature = (
        tuple(o.name for o in coll.objects) if coll else (),
        tuple(c.name for c in coll.children) if coll else (),
        tuple(o.name for o in lights),
        coll is not None and scene is not None and _is_linked(scene.collection, coll),
    )
    if _last_state.get("signature") == signature:
        return
    _last_state["signature"] = signature

    coll = _ensure_collection(EXCLUDED_COLLECTION_NAME, scene)
    for lamp in lights:
        receiver = lamp.light_linking.receiver_collection
        if receiver is coll:
            continue
        if receiver is not None:
            _migrate_old_collection(receiver, coll)
        lamp.light_linking.receiver_collection = coll
        lamp.update_tag()
    _mark_members_excluded(coll)


@persistent  # without it Blender drops the handler whenever a file is opened
def on_depsgraph(scene, depsgraph):
    """depsgraph_update_post handler. Only collection edits can change the
    exclude list, so moving objects or playing an animation costs nothing."""
    if depsgraph.id_type_updated("COLLECTION"):
        sync(scene)
