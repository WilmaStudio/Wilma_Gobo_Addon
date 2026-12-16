# SPDX-License-Identifier: GPL-3.0-or-later
"""The gobo rig: a spot lamp with a hidden "gobo" plane in front of it.

The plane is parented to the lamp and placed along its -Z axis by drivers
(plain expressions, no Python, so files render without the add-on). It is
invisible to the camera and to reflections and only casts shadows, through a
material whose transparency is the pattern. This works in both Cycles and
EEVEE. Coloured patterns (stained glass) tint the light in Cycles.

Custom properties on the lamp object:
    wg_distance  distance from the lamp to the plane (the "focus")
    wg_size      plane width (only used if the lamp is switched away from Spot)
"""

import re

import bpy
from mathutils import Vector

from . import nodekit, patterns, presets
from .constants import (
    CONSTRAINT_NAME,
    DEFAULT_DISTANCE,
    DEFAULT_SIZE,
    DISTANCE,
    LAMP_TYPE,
    LIGHT_PREFIX,
    MAT_PATTERN,
    MAT_PRESET,
    MAT_TAG,
    N_FINISH,
    N_IMAGE,
    N_IMAGE_MAPPING,
    N_PATTERN,
    N_TRANSFORM,
    PLANE_PREFIX,
    PLANE_TAG,
    SIZE,
    SPOT_MARGIN,
)

PLACEHOLDER_IMAGE = "Wilma White"  # stands in for the custom image until one is picked
PLACEHOLDER_TAG = "wg_placeholder"

# -- lookup -------------------------------------------------------------------------------


def plane_of(light_ob):
    """The hidden gobo plane parented to a lamp, or None."""
    if light_ob is None:
        return None
    for child in light_ob.children:
        if child.get(PLANE_TAG):
            return child
    return None


def light_of(ob):
    """The gobo lamp for an object: the lamp itself or its plane (else None)."""
    if ob is None:
        return None
    if ob.get(PLANE_TAG):
        return ob.parent if ob.parent and ob.parent.type == "LIGHT" else None
    if ob.type == "LIGHT" and plane_of(ob) is not None:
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
    """Pattern id (or patterns.IMAGE) of a lamp's gobo."""
    mat = material_of(light_ob)
    return mat.get(MAT_PATTERN) if mat else None


def current_preset(light_ob):
    """Preset id last applied to a lamp's gobo, or None."""
    mat = material_of(light_ob)
    return mat.get(MAT_PRESET) if mat else None


def gobo_lights(objects=None):
    """Every lamp that carries a gobo plane."""
    objects = bpy.data.objects if objects is None else objects
    return [ob for ob in objects if ob.type == "LIGHT" and plane_of(ob) is not None]


# -- naming ---------------------------------------------------------------------------------


def _next_index(prefix, names):
    """Next free number after the highest ``<prefix>_NN`` found in names."""
    pattern = re.compile(rf"^{re.escape(prefix)}_(\d+)")
    best = 0
    for name in names:
        m = pattern.match(name)
        if m:
            best = max(best, int(m.group(1)))
    return best + 1


def next_light_name():
    """W_Gobo_01, W_Gobo_02, ... skipping numbers taken by other objects."""
    return f"{LIGHT_PREFIX}_{_next_index(LIGHT_PREFIX, bpy.data.objects.keys()):02d}"


def next_plane_name(for_light=None):
    """W_Pattern_NN, matching the lamp's own number when that slot is free."""
    if for_light is not None:
        m = re.match(rf"^{re.escape(LIGHT_PREFIX)}_(\d+)", for_light)
        if m:
            candidate = f"{PLANE_PREFIX}_{int(m.group(1)):02d}"
            if bpy.data.objects.get(candidate) is None:
                return candidate
    return f"{PLANE_PREFIX}_{_next_index(PLANE_PREFIX, bpy.data.objects.keys()):02d}"


# -- placement drivers -------------------------------------------------------------------


def _set_driver(ob, path, index, expression, variables):
    ob.driver_remove(path, index)
    driver = ob.driver_add(path, index).driver
    driver.type = "SCRIPTED"
    for name, id_type, id_block, data_path in variables:
        var = driver.variables.new()
        var.name = name
        var.type = "SINGLE_PROP"
        var.targets[0].id_type = id_type
        var.targets[0].id = id_block
        var.targets[0].data_path = data_path
    driver.expression = expression


def add_drivers(light_ob, plane):
    """Place and size the plane. Spot lamps fit the plane to the cone; other
    lamp types use the wg_size property. Only spot lamps have a spot_size, so
    the drivers are rebuilt when the lamp type changes (see sync_types)."""
    lamp = light_ob.data
    distance = ("d", "OBJECT", light_ob, f'["{DISTANCE}"]')
    _set_driver(plane, "location", 2, "-d", [distance])
    if lamp.type == "SPOT":
        expression = f"2*d*tan(min(a,3.0)/2)*{SPOT_MARGIN}"
        variables = [distance, ("a", "LIGHT", lamp, "spot_size")]
    else:
        expression = "s"
        variables = [("s", "OBJECT", light_ob, f'["{SIZE}"]')]
    for axis in (0, 1):
        _set_driver(plane, "scale", axis, expression, variables)
    plane[LAMP_TYPE] = lamp.type


def sync_types(*_args):
    """Rebuild the plane drivers of lamps whose type changed."""
    for ob in gobo_lights():
        plane = plane_of(ob)
        if plane.get(LAMP_TYPE) != ob.data.type:
            add_drivers(ob, plane)


# -- material ------------------------------------------------------------------------------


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
    tree = mat.node_tree
    tree.nodes.clear()
    nb = nodekit.NB(tree)
    coords = nb.node("ShaderNodeTexCoord")
    transform = nodekit.group_node(nb, patterns.ensure_transform())
    transform.name = transform.label = N_TRANSFORM
    pattern = nb.node("ShaderNodeGroup")
    pattern.name = N_PATTERN
    image = nb.node("ShaderNodeTexImage", extension="CLIP")
    image.name = image.label = N_IMAGE
    finish = nodekit.group_node(nb, patterns.ensure_finish())
    finish.name = finish.label = N_FINISH
    bsdf = nb.node("ShaderNodeBsdfTransparent")
    output = nb.node("ShaderNodeOutputMaterial")
    nb.link(coords.outputs["Object"], transform.inputs["Vector"])
    nb.link(coords.outputs["Object"], finish.inputs["Vector"])
    nb.link(finish.outputs["Light"], bsdf.inputs["Color"])
    nb.link(bsdf.outputs[0], output.inputs["Surface"])
    # image coordinates: -0.5..0.5 -> 0..1
    mapping = nb.node("ShaderNodeMapping")
    mapping.name = N_IMAGE_MAPPING
    nb.set(mapping, "Location", (0.5, 0.5, 0.0))
    nb.link(transform.outputs["Vector"], mapping.inputs["Vector"])
    nb.link(mapping.outputs["Vector"], image.inputs["Vector"])
    for i, n in enumerate((coords, transform, pattern, finish, bsdf, output)):
        n.location = (i * 220, 0)
    mapping.location, image.location = (440, -260), (660, -260)
    return mat


def _placeholder_image():
    """A 1x1 white image: an empty image node would render magenta."""
    img = bpy.data.images.get(PLACEHOLDER_IMAGE)
    if img is None:
        img = bpy.data.images.new(PLACEHOLDER_IMAGE, 1, 1)
        img.generated_color = (1.0, 1.0, 1.0, 1.0)
        img[PLACEHOLDER_TAG] = True
    return img


def is_placeholder(image):
    return image is not None and bool(image.get(PLACEHOLDER_TAG))


# -- pattern, preset and look ----------------------------------------------------------------


def set_pattern(light_ob, pid, reset=True):
    """Switch the gobo to a pattern id (or patterns.IMAGE)."""
    mat = material_of(light_ob)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    pattern, image = nodes[N_PATTERN], nodes[N_IMAGE]
    finish, transform = nodes[N_FINISH], nodes[N_TRANSFORM]
    if pid == patterns.IMAGE:
        if image.image is None:
            image.image = _placeholder_image()
            image.interpolation = "Closest"  # a smooth 1x1 image would fade towards its edges
        links.new(image.outputs["Color"], finish.inputs["Light"])
        pattern.mute = True
    else:
        group = patterns.ensure(pid)
        same = pattern.node_tree == group
        pattern.node_tree = group
        pattern.label = patterns.PATTERN_BY_ID[pid].label
        pattern.mute = False
        links.new(transform.outputs["Vector"], pattern.inputs["Vector"])
        links.new(pattern.outputs["Light"], finish.inputs["Light"])
        # Swapping the tree keeps old values by socket, so write the defaults.
        if reset or not same:
            for name, value in patterns.default_inputs(pid).items():
                pattern.inputs[name].default_value = value
    mat[MAT_PATTERN] = pid


def set_image(light_ob, path):
    """Load an image file into the gobo's image node. True on success."""
    image_node = node(light_ob, N_IMAGE)
    if image_node is None or not path:
        return False
    try:
        image_node.image = bpy.data.images.load(bpy.path.abspath(path), check_existing=True)
    except RuntimeError:  # missing or unreadable file
        return False
    image_node.interpolation = "Linear"
    return True


def reset_look(light_ob):
    """Put the placement and finish inputs back to their defaults."""
    for name in (N_TRANSFORM, N_FINISH):
        group_node = node(light_ob, name)
        if group_node is None:
            continue
        for item in group_node.node_tree.interface.items_tree:
            if (item.item_type == "SOCKET" and item.in_out == "INPUT"
                    and hasattr(item, "default_value")):
                socket = group_node.inputs[item.name]
                if not socket.is_linked:
                    socket.default_value = item.default_value


def apply_values(light_ob, values):
    """Set pattern / placement / finish inputs by name (unknown names raise).

    "Transform.Scale" or "Finish.Invert" pick a node explicitly; plain names
    are looked up in the pattern, then the transform, then the finish.
    """
    for key, value in values.items():
        node_name, _, name = key.rpartition(".")
        names = (node_name,) if node_name else (N_PATTERN, N_TRANSFORM, N_FINISH)
        for group_node in (node(light_ob, n) for n in names):
            if (group_node is not None and not group_node.mute
                    and name in group_node.inputs and name != "Vector"):
                socket = group_node.inputs[name]
                if socket.type == "RGBA" and len(value) == 3:
                    value = (*value, 1.0)
                socket.default_value = value
                break
        else:
            raise KeyError(f"no input named {name!r}")


def apply_preset(light_ob, preset_id, image_path=""):
    """Give a gobo lamp the pattern and settings of a preset."""
    mat = material_of(light_ob)
    if preset_id == presets.CUSTOM_ID:
        set_pattern(light_ob, patterns.IMAGE)
        reset_look(light_ob)
        set_image(light_ob, image_path)
    else:
        pid = presets.pattern_of(preset_id)
        set_pattern(light_ob, pid)
        reset_look(light_ob)
        apply_values(light_ob, presets.converted(pid, presets.PRESET_BY_ID[preset_id][4]))
    mat[MAT_PRESET] = preset_id


# -- attach, detach, duplicate ----------------------------------------------------------------


def _new_plane_mesh(name):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(-0.5, -0.5, 0.0), (0.5, -0.5, 0.0), (0.5, 0.5, 0.0), (-0.5, 0.5, 0.0)],
                     [], [(0, 1, 2, 3)])
    mesh.update()
    return mesh


def _hide_from_camera(plane):
    for attr in ("visible_camera", "visible_diffuse", "visible_glossy", "visible_transmission"):
        setattr(plane, attr, False)
    plane.visible_shadow = True
    plane.display_type = "WIRE"
    plane.hide_select = True


def _describe_properties(light_ob):
    for key, soft_max, text in (
            (DISTANCE, 20.0, "Distance from the lamp to the shadow pattern"),
            (SIZE, 100.0, "Width of the shadow pattern (Sun, Area and Point lamps)")):
        light_ob.id_properties_ui(key).update(
            min=0.001, soft_max=soft_max, subtype="DISTANCE", description=text)


def attach(light_ob, preset_id, image_path=""):
    """Give a lamp a gobo plane showing a preset (or return the existing one)."""
    plane = plane_of(light_ob)
    if plane is not None:
        return plane
    lamp = light_ob.data
    if DISTANCE not in light_ob:
        light_ob[DISTANCE] = DEFAULT_DISTANCE
    if SIZE not in light_ob:
        light_ob[SIZE] = DEFAULT_SIZE
    _describe_properties(light_ob)

    name = next_plane_name(light_ob.name)
    plane = bpy.data.objects.new(name, _new_plane_mesh(name))
    plane[PLANE_TAG] = True
    for coll in light_ob.users_collection:
        coll.objects.link(plane)
    plane.parent = light_ob
    plane.matrix_parent_inverse.identity()
    _hide_from_camera(plane)
    plane.data.materials.append(_build_material(name))
    add_drivers(light_ob, plane)
    apply_preset(light_ob, preset_id, image_path)

    # sharper shadows read better with a gobo
    if lamp.type in {"SPOT", "POINT"} and lamp.shadow_soft_size > 0.05:
        lamp.shadow_soft_size = 0.01
    if lamp.type == "SPOT":
        lamp.spot_blend = min(lamp.spot_blend, 0.1)
    return plane


def detach(light_ob):
    """Remove the gobo (plane, mesh, material) and keep the lamp."""
    plane = plane_of(light_ob)
    if plane is None:
        return
    mesh = plane.data
    materials = list(mesh.materials)
    bpy.data.objects.remove(plane)
    if mesh.users == 0:
        bpy.data.meshes.remove(mesh)
    for mat in materials:
        if mat is not None and mat.users == 0:
            bpy.data.materials.remove(mat)
    for key in (DISTANCE, SIZE):
        if key in light_ob:
            del light_ob[key]


def make_unique(light_ob):
    """Give a lamp its own copy of a gobo material shared with other lamps."""
    plane, mat = plane_of(light_ob), material_of(light_ob)
    if mat is None or mat.users <= 1:
        return
    plane.data = plane.data.copy()
    plane.data.materials[0] = mat.copy()


def clone(light_ob, offset=(0.5, 0.0, 0.0)):
    """Duplicate a gobo lamp together with its plane and its own material
    (a plain Shift+D leaves the plane behind: it cannot be selected)."""
    plane = plane_of(light_ob)
    name = next_light_name()
    lamp = light_ob.data.copy()
    lamp.name = name
    new_light = light_ob.copy()
    new_light.data, new_light.name = lamp, name
    new_light.location += Vector(offset)
    for coll in light_ob.users_collection:
        coll.objects.link(new_light)

    plane_name = next_plane_name(name)
    mesh = plane.data.copy()
    mesh.name = plane_name
    new_plane = plane.copy()
    new_plane.data, new_plane.name = mesh, plane_name
    for coll in light_ob.users_collection:
        coll.objects.link(new_plane)
    new_plane.parent = new_light
    new_plane.matrix_parent_inverse.identity()
    mat = plane.data.materials[0].copy()
    mat.name = plane_name
    mesh.materials[0] = mat
    add_drivers(new_light, new_plane)  # the copied drivers still read the original lamp
    return new_light


# -- aiming ---------------------------------------------------------------------------------------


def aim(light_ob, point):
    """Rotate a (parentless) lamp so it shines at a world-space point."""
    direction = Vector(point) - light_ob.location
    if direction.length < 1e-6:
        return
    light_ob.rotation_mode = "XYZ"
    light_ob.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def target_constraint(light_ob):
    """The Track To constraint that makes the lamp follow its target, if any."""
    if light_ob is None:
        return None
    for con in light_ob.constraints:
        if con.type == "TRACK_TO" and con.name == CONSTRAINT_NAME:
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
        con.name = CONSTRAINT_NAME
        con.track_axis = "TRACK_NEGATIVE_Z"  # lamps shine down their -Z axis
        con.up_axis = "UP_Y"
    con.target = target


# -- opening files saved by another version ------------------------------------------------


def gobo_materials():
    return [m for m in bpy.data.materials if m.get(MAT_TAG) and m.node_tree]


def upgrade_file():
    """Replace node groups saved by another add-on version, keeping values."""
    stale = [g for g in patterns.all_groups() if not patterns.is_current(g)]
    if not stale:
        return
    saved = []
    for mat in gobo_materials():
        for n in mat.node_tree.nodes:
            if n.bl_idname == "ShaderNodeGroup" and n.node_tree in stale:
                values = {s.name: _copy_value(s.default_value) for s in n.inputs
                          if hasattr(s, "default_value") and not s.is_linked}
                saved.append((mat, n.name, values))
    # Snapshot the names first: loading one group may replace others (nested).
    for name, pid in [(g.name, g.get(MAT_PATTERN)) for g in stale]:
        if pid in patterns.PATTERN_BY_ID:
            patterns.ensure(pid)
        elif name == patterns.TRANSFORM:
            patterns.ensure_transform()
        elif name == patterns.FINISH:
            patterns.ensure_finish()
    for mat, name, values in saved:
        group_node = mat.node_tree.nodes.get(name)
        if group_node is None:
            continue
        for key, value in values.items():
            socket = group_node.inputs.get(key)
            if socket is not None and hasattr(socket, "default_value"):
                try:
                    socket.default_value = value
                except (TypeError, ValueError):
                    pass


def _copy_value(value):
    try:
        return tuple(value)
    except TypeError:
        return value
