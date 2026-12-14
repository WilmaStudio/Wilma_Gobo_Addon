# SPDX-License-Identifier: GPL-3.0-or-later
"""Wilma Gobos lights: a spot lamp with a hidden "gobo" plane in front of it.

The plane is parented to the lamp and placed along its -Z axis by drivers
(no Python in the expressions, so files work without the add-on). It is
invisible to the camera and to reflections; it only casts shadows, through
a material whose transparency is the pattern. This works in both Cycles
and EEVEE. Coloured patterns (stained glass) tint the light in Cycles.

Lights created by the add-on are named W_Gobo_01, W_Gobo_02, ... and live
in a shared "Wilma Gobos" collection; their pattern planes are named
W_Pattern_01, W_Pattern_02, ...

Custom properties on the lamp object:
    wg_distance  distance from the lamp to the plane (the "focus")
    wg_size      plane width (only used if the lamp is switched away from Spot)
"""

import math
import re

import bpy
from mathutils import Vector

from . import nodekit, patterns

PLANE_TAG = "wg_shadow_plane"
MAT_TAG = "wg_shadow_material"
DISTANCE = "wg_distance"
SIZE = "wg_size"
TYPE = "wg_lamp_type"  # lamp type the plane drivers were built for
SPOT_MARGIN = 1.1   # the plane is a bit larger than the cone, so no light leaks
HAZE_NODE = "Wilma Haze"

LIGHT_PREFIX = "W_Gobo"       # created lights: W_Gobo_01, W_Gobo_02, ...
PLANE_PREFIX = "W_Pattern"    # pattern planes:  W_Pattern_01, W_Pattern_02, ...
COLLECTION_NAME = "Wilma Gobos"

N_TRANSFORM, N_PATTERN, N_IMAGE, N_FINISH = "Transform", "Pattern", "Image", "Finish"


# -- lookup ---------------------------------------------------------------------------


def plane_of(light_ob):
    if light_ob is None:
        return None
    for ch in light_ob.children:
        if ch.get(PLANE_TAG):
            return ch
    return None


def light_of(ob):
    """The shadow lamp for an object: the lamp itself or its gobo plane."""
    if ob is None:
        return None
    if ob.get(PLANE_TAG):
        return ob.parent if ob.parent and ob.parent.type == "LIGHT" else None
    if ob.type == "LIGHT" and plane_of(ob) is not None:
        return ob
    return None


def _in_wilma_collection(ob):
    return any(c.name == COLLECTION_NAME for c in getattr(ob, "users_collections", ()))


def wilma_light_of(ob):
    """The Wilma-created lamp an object belongs to: a gobo spot light (with
    its pattern plane) or one of the 3-point area lights. None otherwise."""
    lamp = light_of(ob)
    if lamp is not None:
        return lamp
    if ob is not None and ob.type == "LIGHT" and _in_wilma_collection(ob):
        return ob
    return None


def material_of(light_ob):
    plane = plane_of(light_ob)
    if plane is None or not plane.data.materials:
        return None
    return plane.data.materials[0]


def node(light_ob, name):
    mat = material_of(light_ob)
    return mat.node_tree.nodes.get(name) if mat else None


def current_pattern(light_ob):
    mat = material_of(light_ob)
    if mat is None:
        return None
    return mat.get("wg_pattern")


def current_preset(light_ob):
    """Preset id last applied to this light (stored on its material), or None.
    Used to reflect each light's own gobo in the browser when it is selected."""
    mat = material_of(light_ob)
    return mat.get("wg_preset") if mat else None


# -- naming and collections ---------------------------------------------------------------


def _next_index(prefix, names):
    """Next free number after the highest <prefix>_NN found in names."""
    pat = re.compile(rf"^{re.escape(prefix)}_(\d+)")
    best = 0
    for name in names:
        m = pat.match(name)
        if m:
            best = max(best, int(m.group(1)))
    return best + 1


def next_light_name():
    """W_Gobo_01, W_Gobo_02, ... skipping numbers taken by other objects."""
    return f"{LIGHT_PREFIX}_{_next_index(LIGHT_PREFIX, bpy.data.objects.keys()):02d}"


def next_plane_name(for_light=None):
    """W_Pattern_01, W_Pattern_02, ... matching the light's own number when
    the light follows the W_Gobo_NN scheme and the slot is still free."""
    if for_light is not None:
        m = re.match(rf"^{re.escape(LIGHT_PREFIX)}_(\d+)", for_light)
        if m:
            candidate = f"{PLANE_PREFIX}_{int(m.group(1)):02d}"
            if bpy.data.objects.get(candidate) is None:
                return candidate
    return f"{PLANE_PREFIX}_{_next_index(PLANE_PREFIX, bpy.data.objects.keys()):02d}"


def _collection_linked(tree, coll):
    if tree is coll:
        return True
    return any(_collection_linked(child, coll) for child in tree.children)


def wilma_collection(context):
    """The shared "Wilma Gobos" collection every add-on light lives in.
    Created and linked to the current scene on first use."""
    coll = bpy.data.collections.get(COLLECTION_NAME)
    if coll is None:
        coll = bpy.data.collections.new(COLLECTION_NAME)
    scene_coll = context.scene.collection
    if not _collection_linked(scene_coll, coll):
        scene_coll.children.link(coll)
    return coll


def three_point_layout(center, radius):
    """Positions, powers and sizes of a Key / Fill / Rim area-light trio
    around a subject of the given radius. Returns (name, location, energy,
    exposure, size) tuples; the front of the subject is assumed to face -Y."""
    radius = max(radius, 0.25)
    d = max(2.0, 3.0 * radius)
    # name, azimuth from the front axis (deg, + = left), elevation (deg),
    # power (W) - fixed, exposure (stops) - carries the balance,
    # size factor relative to the subject
    specs = (
        ("Key", 45.0, 35.0, 10.0, 5.0, 1.2),
        ("Fill", -55.0, 20.0, 10.0, 3.0, 1.8),
        ("Rim", 155.0, 40.0, 10.0, 2.0, 0.7),
    )
    out = []
    for name, az, el, energy, exposure, size_f in specs:
        azr, elr = math.radians(az), math.radians(el)
        off = Vector((math.sin(azr) * math.cos(elr),
                      -math.cos(azr) * math.cos(elr),
                      math.sin(elr))) * d
        out.append((name, center + off, energy, exposure,
                    max(0.25, radius * size_f)))
    return out


# -- creation ---------------------------------------------------------------------------


def _new_plane_mesh(name):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-0.5, -0.5, 0.0), (0.5, -0.5, 0.0), (0.5, 0.5, 0.0), (-0.5, 0.5, 0.0)],
                   [], [(0, 1, 2, 3)])
    me.update()
    return me


def _driver(ob, path, index, expression, variables):
    ob.driver_remove(path, index)
    fc = ob.driver_add(path, index)
    drv = fc.driver
    drv.type = "SCRIPTED"
    for name, id_type, idb, data_path in variables:
        v = drv.variables.new()
        v.name = name
        v.type = "SINGLE_PROP"
        v.targets[0].id_type = id_type
        v.targets[0].id = idb
        v.targets[0].data_path = data_path
    drv.expression = expression
    return fc


def add_drivers(light_ob, plane):
    """Place and size the plane. Spot lamps fit the plane to the cone; other
    lamps use the wg_size property. Only Spot lamps have a spot_size, so the
    drivers are rebuilt when the lamp type changes (see sync_types)."""
    lamp = light_ob.data
    _driver(plane, "location", 2, "-d", [("d", "OBJECT", light_ob, f'["{DISTANCE}"]')])
    if lamp.type == "SPOT":
        expr = f"2*d*tan(min(a,3.0)/2)*{SPOT_MARGIN}"
        variables = [("d", "OBJECT", light_ob, f'["{DISTANCE}"]'),
                     ("a", "LIGHT", lamp, "spot_size")]
    else:
        expr = "s"
        variables = [("s", "OBJECT", light_ob, f'["{SIZE}"]')]
    for i in (0, 1):
        _driver(plane, "scale", i, expr, variables)
    plane[TYPE] = lamp.type


def sync_types(*_args):
    """Rebuild the plane drivers of lamps whose type changed."""
    for ob in bpy.data.objects:
        if ob.type != "LIGHT":
            continue
        plane = plane_of(ob)
        if plane is not None and plane.get(TYPE) != ob.data.type:
            add_drivers(ob, plane)


def _build_material(name):
    mat = bpy.data.materials.new(name)
    mat[MAT_TAG] = True
    if hasattr(mat, "use_nodes") and not mat.use_nodes:
        mat.use_nodes = True
    # EEVEE: let the pattern's transparency through to shadows
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    if hasattr(mat, "use_transparent_shadow"):
        mat.use_transparent_shadow = True
    mat.diffuse_color = (0.1, 0.1, 0.1, 0.4)
    nt = mat.node_tree
    nt.nodes.clear()
    nb = nodekit.NB(nt)
    tc = nb.node("ShaderNodeTexCoord")
    tr = nodekit.group_node(nb, patterns.ensure_transform())
    tr.name = tr.label = N_TRANSFORM
    pat = nb.node("ShaderNodeGroup")
    pat.name = N_PATTERN
    img = nb.node("ShaderNodeTexImage", extension="CLIP")
    img.name = img.label = N_IMAGE
    fin = nodekit.group_node(nb, patterns.ensure_finish())
    fin.name = fin.label = N_FINISH
    bsdf = nb.node("ShaderNodeBsdfTransparent")
    out = nb.node("ShaderNodeOutputMaterial")
    nb.link(tc.outputs["Object"], tr.inputs["Vector"])
    nb.link(tc.outputs["Object"], fin.inputs["Vector"])
    nb.link(fin.outputs["Light"], bsdf.inputs["Color"])
    nb.link(bsdf.outputs[0], out.inputs["Surface"])
    # image coordinates: -0.5..0.5 -> 0..1
    mp = nb.node("ShaderNodeMapping")
    mp.name = "Image Mapping"
    nb.set(mp, "Location", (0.5, 0.5, 0.0))
    nb.link(tr.outputs["Vector"], mp.inputs["Vector"])
    nb.link(mp.outputs["Vector"], img.inputs["Vector"])
    for i, n in enumerate((tc, tr, pat, fin, bsdf, out)):
        n.location = (i * 220, 0)
    mp.location, img.location = (440, -260), (660, -260)
    return mat


def set_pattern(light_ob, pid, reset=True):
    """Switch the gobo to a pattern id (or patterns.IMAGE)."""
    mat = material_of(light_ob)
    nt = mat.node_tree
    pat, img, fin = nt.nodes[N_PATTERN], nt.nodes[N_IMAGE], nt.nodes[N_FINISH]
    tr = nt.nodes[N_TRANSFORM]
    if pid == patterns.IMAGE:
        nt.links.new(img.outputs["Color"], fin.inputs["Light"])
        pat.mute = True
    else:
        group = patterns.ensure(pid)
        same = pat.node_tree == group
        pat.node_tree = group
        pat.label = patterns.PATTERN_BY_ID[pid].label
        pat.mute = False
        nt.links.new(tr.outputs["Vector"], pat.inputs["Vector"])
        nt.links.new(pat.outputs["Light"], fin.inputs["Light"])
        # Swapping the tree keeps the old values by socket index, so always
        # write the new pattern's defaults.
        if reset or not same:
            for name, v in patterns.default_inputs(pid).items():
                pat.inputs[name].default_value = v
    mat["wg_pattern"] = pid


def set_image(light_ob, path):
    """Load an image file into the gobo's image node. Returns True on success."""
    n = node(light_ob, N_IMAGE)
    if n is None or not path:
        return False
    try:
        n.image = bpy.data.images.load(bpy.path.abspath(path), check_existing=True)
    except RuntimeError:  # missing or unreadable file
        return False
    return True


def reset_look(light_ob):
    for name in (N_TRANSFORM, N_FINISH):
        n = node(light_ob, name)
        if n is None:
            continue
        for item in n.node_tree.interface.items_tree:
            if item.item_type == "SOCKET" and item.in_out == "INPUT" and hasattr(item, "default_value"):
                if not n.inputs[item.name].is_linked:
                    n.inputs[item.name].default_value = item.default_value


def attach(light_ob, pid="PANES"):
    """Give a lamp a shadow plane (or return the existing one)."""
    plane = plane_of(light_ob)
    if plane is not None:
        return plane
    lamp = light_ob.data
    if DISTANCE not in light_ob:
        light_ob[DISTANCE] = 1.0
    if SIZE not in light_ob:
        light_ob[SIZE] = 2.0
    ui = light_ob.id_properties_ui(DISTANCE)
    ui.update(min=0.001, soft_max=20.0, subtype="DISTANCE",
              description="Distance from the lamp to the shadow pattern")
    ui = light_ob.id_properties_ui(SIZE)
    ui.update(min=0.001, soft_max=100.0, subtype="DISTANCE",
              description="Width of the shadow pattern (Sun, Area and Point lamps)")
    name = next_plane_name(light_ob.name)
    plane = bpy.data.objects.new(name, _new_plane_mesh(name))
    plane[PLANE_TAG] = True
    for coll in light_ob.users_collection:
        coll.objects.link(plane)
    plane.parent = light_ob
    plane.matrix_parent_inverse.identity()
    for attr in ("visible_camera", "visible_diffuse", "visible_glossy",
                 "visible_transmission"):
        setattr(plane, attr, False)
    plane.visible_shadow = True
    plane.display_type = "WIRE"
    plane.hide_select = True
    mat = _build_material(name)
    plane.data.materials.append(mat)
    add_drivers(light_ob, plane)
    set_pattern(light_ob, pid)
    # sharper shadows read better with a gobo
    if lamp.type in {"SPOT", "POINT"} and lamp.shadow_soft_size > 0.05:
        lamp.shadow_soft_size = 0.01
    if lamp.type == "SPOT":
        lamp.spot_blend = min(lamp.spot_blend, 0.1)
    return plane


def detach(light_ob):
    plane = plane_of(light_ob)
    if plane is None:
        return
    mesh = plane.data
    mats = list(mesh.materials)
    bpy.data.objects.remove(plane)
    if mesh.users == 0:
        bpy.data.meshes.remove(mesh)
    for m in mats:
        if m is not None and m.users == 0:
            bpy.data.materials.remove(m)
    for key in (DISTANCE, SIZE):
        if key in light_ob:
            del light_ob[key]


def make_unique(light_ob):
    plane = plane_of(light_ob)
    mat = material_of(light_ob)
    if mat is None or mat.users <= 1:
        return
    plane.data = plane.data.copy()
    plane.data.materials[0] = mat.copy()


def aim(light_ob, target):
    direction = Vector(target) - light_ob.matrix_world.translation
    if direction.length < 1e-6:
        return
    light_ob.rotation_mode = "XYZ"
    light_ob.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


CON_NAME = "Wilma Target"


def target_constraint(light_ob):
    """The Track To constraint that makes the lamp follow its target, if any."""
    if light_ob is None:
        return None
    for con in light_ob.constraints:
        if con.type == "TRACK_TO" and con.name == CON_NAME:
            return con
    return None


def set_target(light_ob, target):
    """Make the lamp follow an object with a Track To constraint (visible in
    the Object Constraints tab). target=None removes the constraint."""
    con = target_constraint(light_ob)
    if target is None:
        if con is not None:
            light_ob.constraints.remove(con)
        return
    if con is None:
        con = light_ob.constraints.new("TRACK_TO")
        con.name = CON_NAME
        con.track_axis = "TRACK_NEGATIVE_Z"  # lamps shine down their -Z axis
        con.up_axis = "UP_Y"
    con.target = target


# -- light linking (objects excluded from every Wilma light) ----------------

EXCLUDED_COLL_NAME = "Wilma Excluded"
_sync_cache = {}


def wilma_lights():
    """Every add-on light in the file: gobo spot lights (they carry a pattern
    plane) and the 3-point area lights (members of the Wilma collection)."""
    out = []
    for ob in bpy.data.objects:
        if ob.type == "LIGHT" and (plane_of(ob) is not None or _in_wilma_collection(ob)):
            out.append(ob)
    return out


def has_wilma_setup():
    """True when the file has Wilma lights or an exclude list in use."""
    if wilma_lights():
        return True
    coll = bpy.data.collections.get(EXCLUDED_COLL_NAME)
    return coll is not None and len(list(coll.objects)) > 0


def excluded_collection(context=None):
    """The shared "Wilma Excluded" collection. Everything dropped into it is
    skipped by every Wilma light (Blender 4.3+ Light Linking). It is linked
    to the scene so objects can be dragged into it in the Outliner."""
    coll = bpy.data.collections.get(EXCLUDED_COLL_NAME)
    if coll is None:
        coll = bpy.data.collections.new(EXCLUDED_COLL_NAME)
    scene = None
    try:
        ctx = context if context is not None else bpy.context
        scene = getattr(ctx, "scene", None)
    except AttributeError:
        scene = None  # no context available (tests, background jobs)
    if scene is not None:
        scene_coll = scene.collection
        if not _collection_linked(scene_coll, coll):
            scene_coll.children.link(coll)
    return coll


def _flip_exclude_state(coll):
    """Every member of the exclude collection is an EXCLUDE receiver, no
    matter how it got in (panel button or Outliner drag & drop - new members
    default to INCLUDE, which would mean 'light hits ONLY these')."""
    try:
        for member in coll.collection_objects:
            member.light_linking.link_state = 'EXCLUDE'
        for member in coll.collection_children:
            member.light_linking.link_state = 'EXCLUDE'
    except Exception:
        pass


def add_exclude(target_ob, context=None):
    """Put `target_ob` on the exclude list: no Wilma light will illuminate
    it. Lights themselves and the hidden gobo planes are never excluded."""
    if target_ob is None or target_ob.type == "LIGHT" or target_ob.get(PLANE_TAG):
        return False
    coll = excluded_collection(context)
    if target_ob.name not in coll.objects:
        coll.objects.link(target_ob)
    _flip_exclude_state(coll)
    return True


def remove_exclude(target_ob):
    """Take `target_ob` off the exclude list; Wilma lights light it again."""
    if target_ob is None:
        return False
    coll = bpy.data.collections.get(EXCLUDED_COLL_NAME)
    if coll is not None and target_ob.name in coll.objects:
        coll.objects.unlink(target_ob)
        return True
    return False


def excluded_objects():
    """Objects currently on the exclude list."""
    coll = bpy.data.collections.get(EXCLUDED_COLL_NAME)
    return list(coll.objects) if coll else []


def link_exclude(lamp_ob, context=None):
    """Point one lamp's light-linking receiver at the shared exclude
    collection right away (used when a light is created)."""
    ll = getattr(lamp_ob, "light_linking", None)
    if ll is None:
        return False
    try:
        ll.receiver_collection = excluded_collection(context)
        lamp_ob.update_tag()
        return True
    except Exception:
        return False


def sync_excludes(*_args):
    """Keep every Wilma light pointed at the shared exclude collection and
    every member in EXCLUDE state. Runs on file load, add-on enable, scene
    changes (depsgraph) and after the panel's add/remove buttons - this is
    what makes dragging objects into "Wilma Excluded" in the Outliner work.
    Also migrates the per-light exclude collections of v1.4.4."""
    if (EXCLUDED_COLL_NAME not in bpy.data.collections
            and COLLECTION_NAME not in bpy.data.collections):
        _sync_cache.clear()
        return  # nothing Wilma-related in this file
    lights = wilma_lights()
    coll = bpy.data.collections.get(EXCLUDED_COLL_NAME)
    members = tuple(o.name for o in coll.objects) if coll else ()
    children = tuple(c.name for c in coll.children) if coll else ()
    linked = True
    if coll is not None:
        try:
            linked = _collection_linked(bpy.context.scene.collection, coll)
        except Exception:
            linked = True  # no usable context right now (background mode)
    key = (members, children, tuple(o.name for o in lights), linked)
    if not lights and not coll:
        _sync_cache.clear()
        return
    if _sync_cache.get("key") == key:
        return  # nothing changed since the last pass
    _sync_cache["key"] = key
    coll = excluded_collection()  # creates it and links it to the scene
    for lamp in lights:
        ll = getattr(lamp, "light_linking", None)
        if ll is None:
            continue
        old = getattr(ll, "receiver_collection", None)
        if old is coll:
            continue
        # migrate members of an old per-light exclude collection (v1.4.4)
        if old is not None:
            for o in list(old.objects):
                if o.name not in coll.objects:
                    coll.objects.link(o)
                old.objects.unlink(o)  # objects can live in several collections
            if old.name.endswith(" Exclude") and len(list(old.objects)) == 0:
                try:
                    bpy.data.collections.remove(old)
                except Exception:
                    pass
        try:
            ll.receiver_collection = coll
            lamp.update_tag()
        except Exception:
            pass
    _flip_exclude_state(coll)


def create(context, pid="PANES", target=None, reach=1.0):
    """New Wilma Gobos spot light, named W_Gobo_NN and placed in the shared
    "Wilma Gobos" collection. With a target object the lamp follows it
    (Track To); otherwise it is aimed once at the 3D cursor. reach scales
    how far the lamp starts from the target (big objects)."""
    scene = context.scene
    target_ob = target
    target = Vector(target_ob.matrix_world.translation if target_ob is not None
                    else scene.cursor.location)
    name = next_light_name()
    lamp = bpy.data.lights.new(name, "SPOT")
    lamp.energy = 1500.0
    lamp.spot_size = math.radians(45.0)
    lamp.spot_blend = 0.05
    lamp.shadow_soft_size = 0.0  # sharp, like a gobo projector; raise for softer shadows
    ob = bpy.data.objects.new(name, lamp)
    wilma_collection(context).objects.link(ob)
    link_exclude(ob, context)
    ob.location = target + Vector((1.5, -2.5, 3.5)) * max(1.0, reach)
    context.view_layer.update()
    aim(ob, target)
    ob[DISTANCE] = 1.0
    attach(ob, pid)
    if target_ob is not None:
        set_target(ob, target_ob)
    return ob


def apply_values(light_ob, values):
    """Set pattern / placement / finish inputs by name (unknown names raise).

    "Transform.Scale" or "Finish.Invert" pick a node explicitly; plain names
    are looked up in the pattern, then the transform, then the finish.
    """
    for key, v in values.items():
        node_name, _, name = key.rpartition(".")
        names = (node_name,) if node_name else (N_PATTERN, N_TRANSFORM, N_FINISH)
        targets = [node(light_ob, n) for n in names]
        for n in targets:
            if n is not None and not n.mute and name in n.inputs and name != "Vector":
                sock = n.inputs[name]
                if sock.type == "RGBA" and len(v) == 3:
                    v = (*v, 1.0)
                sock.default_value = v
                break
        else:
            raise KeyError(f"no input named {name!r}")


# -- haze ------------------------------------------------------------------------------------


def haze_node(world):
    if world is None or world.node_tree is None:
        return None
    return world.node_tree.nodes.get(HAZE_NODE)


def set_haze(scene, enable, density=0.03):
    """Thin volume in the world so shadow lights draw visible beams."""
    world = scene.world
    if enable:
        if world is None:
            world = scene.world = bpy.data.worlds.new("World")
        if hasattr(world, "use_nodes") and not world.use_nodes:
            world.use_nodes = True
        nt = world.node_tree
        if nt.nodes.get(HAZE_NODE):
            return
        out = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputWorld"
                    and n.is_active_output), None)
        if out is None:
            out = nt.nodes.new("ShaderNodeOutputWorld")
        if out.inputs["Volume"].is_linked:
            return  # keep the user's own volume
        vol = nt.nodes.new("ShaderNodeVolumeScatter")
        vol.name = vol.label = HAZE_NODE
        vol.inputs["Density"].default_value = density
        vol.location = out.location + Vector((-220.0, -200.0))
        nt.links.new(vol.outputs[0], out.inputs["Volume"])
    else:
        n = haze_node(world)
        if n is not None:
            world.node_tree.nodes.remove(n)


# -- file upgrades ----------------------------------------------------------------------------


def shadow_materials():
    return [m for m in bpy.data.materials if m.get(MAT_TAG) and m.node_tree]


def upgrade_file():
    """Rebuild node groups saved by another add-on version, keeping values."""
    stale = [g for g in patterns.all_groups() if not patterns.is_current(g)]
    if not stale:
        return
    saved = []
    for mat in shadow_materials():
        for n in mat.node_tree.nodes:
            if n.bl_idname == "ShaderNodeGroup" and n.node_tree in stale:
                vals = {s.name: _copy(s.default_value) for s in n.inputs
                        if hasattr(s, "default_value") and not s.is_linked}
                saved.append((mat, n.name, vals))
    for g in stale:
        pid = g.get("wg_pattern")
        if pid in patterns.PATTERN_BY_ID:
            patterns.ensure(pid)
        elif g.name == patterns.TRANSFORM:
            patterns.ensure_transform()
        elif g.name == patterns.FINISH:
            patterns.ensure_finish()
    for mat, name, vals in saved:
        n = mat.node_tree.nodes.get(name)
        for k, v in vals.items():
            if n is not None and k in n.inputs and hasattr(n.inputs[k], "default_value"):
                try:
                    n.inputs[k].default_value = v
                except (TypeError, ValueError):
                    pass


def _copy(v):
    try:
        return tuple(v)
    except TypeError:
        return v


def apply_preset(light_ob, preset_id, image_path=""):
    from . import presets
    if preset_id == presets.CUSTOM_ID:
        set_pattern(light_ob, patterns.IMAGE)
        reset_look(light_ob)
        set_image(light_ob, image_path)
        material_of(light_ob)["wg_preset"] = preset_id
        return
    _, _, _, pid, values = presets.PRESET_BY_ID[preset_id]
    set_pattern(light_ob, pid)
    reset_look(light_ob)
    apply_values(light_ob, presets.converted(pid, values))
    material_of(light_ob)["wg_preset"] = preset_id
