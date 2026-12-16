# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings.

Per-light settings are views onto the rig (custom properties and material
nodes), so nothing here has to be kept in sync with the file's data.
"""

import contextlib

import bpy

from . import atmosphere, patterns, presets, rig, thumbs
from .constants import (
    DEFAULT_DISTANCE,
    DEFAULT_SIZE,
    DISTANCE,
    N_FINISH,
    N_TRANSFORM,
    PLANE_TAG,
    SIZE,
)

# -- preset browser ---------------------------------------------------------------------------

_items_by_category = {}  # Blender needs the item lists kept alive
_syncing = False         # True while the add-on itself moves the browser selection


@contextlib.contextmanager
def _silent():
    """Changes made inside do not re-apply the preset to the active light."""
    global _syncing
    _syncing = True
    try:
        yield
    finally:
        _syncing = False


def preset_items(self, _context):
    """Browser items of the chosen category. "Custom Image" always leads."""
    category = self.category if self else "ALL"
    items = _items_by_category.get(category)
    if items is None:
        items = [(presets.CUSTOM_ID, presets.CUSTOM_LABEL, presets.CUSTOM_DESC,
                  thumbs.icon(presets.CUSTOM_ID), len(presets.PRESETS))]
        for index, (pid, label, cat, pattern, _values) in presets.preset_order():
            if category in {"ALL", cat}:
                description = patterns.PATTERN_BY_ID[pattern].description
                items.append((pid, label, description, thumbs.icon(pid), index))
        _items_by_category[category] = items
    return items


def _active_gobo_light(context):
    return rig.light_of(context.active_object) if context else None


def _on_preset_changed(self, context):
    """Picking a preset changes the active gobo light (if there is one)."""
    if _syncing:
        return
    light = _active_gobo_light(context)
    if light is not None:
        rig.apply_preset(light, self.preset, self.image_path)


def _on_category_changed(self, context):
    """Keep the current preset when the new folder also has it; otherwise fall
    back to the folder's first preset. Browsing folders never applies one."""
    if _syncing:
        return
    items = preset_items(self, context)
    # read the raw enum number: asking for the identifier of a value the new
    # folder does not contain would only make Blender print a warning
    if self.get("preset", 0) in {item[4] for item in items}:
        return
    with _silent():
        self.preset = (items[1] if len(items) > 1 else items[0])[0]


def sync_active_preset(*_args):
    """Show the active gobo light's own preset (and folder) in the browser.
    Runs when the active object changes and on file load / add-on enable."""
    try:
        context = bpy.context
        scene, active = context.scene, context.active_object
    except AttributeError:  # restricted context while the add-on registers
        return
    settings = getattr(scene, "wilma_gobo", None) if scene else None
    light = rig.light_of(active)
    preset_id = rig.current_preset(light) if light else None
    if settings is None or not preset_id:
        return
    with _silent():
        info = presets.PRESET_BY_ID.get(preset_id)
        if info and settings.category != info[2]:
            settings.category = info[2]
        if settings.get("preset", 0) != presets.number_of(preset_id):
            settings.preset = preset_id


def _on_image_path_changed(self, context):
    """Typing or browsing a path reloads the image of the active light when it
    uses the custom image."""
    light = _active_gobo_light(context)
    if light is not None and rig.current_pattern(light) == patterns.IMAGE:
        rig.set_image(light, self.image_path)


def _target_poll(_self, ob):
    return not ob.get(PLANE_TAG)  # not the hidden gobo planes


def _on_light_target_picked(self, _context):
    """Picking a target on a light that has none yet adds the Track To
    constraint at once; from then on the panel edits the constraint itself, so
    this pointer only ever carries the pick and is cleared again."""
    light = rig.light_of(self.id_data)
    if _syncing or light is None or self.target is None:
        return
    rig.set_target(light, self.target)
    with _silent():
        self.target = None


# -- scene settings -----------------------------------------------------------------------------


def _get_haze(self):
    return atmosphere.haze_enabled(self.id_data)


def _set_haze(self, value):
    atmosphere.set_haze(self.id_data, value)


def _get_haze_density(self):
    return atmosphere.haze_density(self.id_data)


def _set_haze_density(self, value):
    atmosphere.set_haze_density(self.id_data, value)


class WG_SceneSettings(bpy.types.PropertyGroup):
    category: bpy.props.EnumProperty(
        name="Category", items=presets.CATEGORIES, update=_on_category_changed)
    preset: bpy.props.EnumProperty(
        name="Preset", items=preset_items, update=_on_preset_changed,
        description="Shadow pattern. Picking one changes the active gobo light")
    image_path: bpy.props.StringProperty(
        name="Image", subtype="FILE_PATH", update=_on_image_path_changed,
        description="Your own image. White lets light through, black blocks it")
    target: bpy.props.PointerProperty(
        name="Target", type=bpy.types.Object, poll=_target_poll,
        description="Object new gobo lights follow with a Track To constraint "
                    "(they are aimed at the 3D cursor if empty)")
    haze: bpy.props.BoolProperty(
        name="Haze", get=_get_haze, set=_set_haze,
        description="Fill the world with a thin volume so lights draw visible beams "
                    "(slower to render)")
    haze_density: bpy.props.FloatProperty(
        name="Density", min=0.0, soft_max=0.5, precision=3, step=0.1,
        get=_get_haze_density, set=_set_haze_density,
        description="How thick the haze is")


# -- per-light settings (views onto the rig) -----------------------------------------------


def _light(self):
    return rig.light_of(self.id_data)


def _custom_property(key, default):
    """Getter/setter pair for a custom property on the lamp object."""
    def get(self):
        light = _light(self)
        return float(light.get(key, default)) if light else default

    def set(self, value):
        light = _light(self)
        if light is not None:
            light[key] = value
            light.update_tag()  # re-evaluate the plane drivers

    return get, set


def _node_input(node_name, socket, default, boolean=False):
    """Getter/setter pair for an input of the Transform / Finish node of the
    light's material. Toggles are stored as 0/1 floats in the node."""
    def get(self):
        group_node = rig.node(_light(self), node_name)
        if group_node is None:
            return default
        value = group_node.inputs[socket].default_value
        return value > 0.5 if boolean else float(value)

    def set(self, value):
        group_node = rig.node(_light(self), node_name)
        if group_node is not None:
            group_node.inputs[socket].default_value = float(value) if not boolean else (
                1.0 if value else 0.0)

    return get, set


_get_distance, _set_distance = _custom_property(DISTANCE, DEFAULT_DISTANCE)
_get_size, _set_size = _custom_property(SIZE, DEFAULT_SIZE)
_get_flip, _set_flip = _node_input(N_TRANSFORM, "Flip", False, boolean=True)
_get_invert, _set_invert = _node_input(N_FINISH, "Invert", False, boolean=True)


class WG_ObjectSettings(bpy.types.PropertyGroup):
    target: bpy.props.PointerProperty(
        name="Target", type=bpy.types.Object, poll=_target_poll,
        update=_on_light_target_picked,
        description="Object this light follows, using a Track To constraint")
    flip: bpy.props.BoolProperty(
        name="Flip", get=_get_flip, set=_set_flip,
        description="Mirror the pattern left to right")
    invert: bpy.props.BoolProperty(
        name="Invert", get=_get_invert, set=_set_invert,
        description="Swap light and shadow: what was open becomes blocked and the other "
                    "way round")
    distance: bpy.props.FloatProperty(
        name="Focus Distance", subtype="DISTANCE", min=0.001, soft_max=10.0,
        get=_get_distance, set=_set_distance,
        description="Distance from the lamp to the pattern. Further away gives sharper "
                    "shadows")
    size: bpy.props.FloatProperty(
        name="Pattern Size", subtype="DISTANCE", min=0.001, soft_max=50.0,
        get=_get_size, set=_set_size,
        description="Width of the pattern plane (Sun, Area and Point lamps; Spot lamps "
                    "fit the cone automatically)")


CLASSES = (WG_SceneSettings, WG_ObjectSettings)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.wilma_gobo = bpy.props.PointerProperty(type=WG_SceneSettings)
    bpy.types.Object.wilma_gobo = bpy.props.PointerProperty(type=WG_ObjectSettings)


def unregister():
    for owner in (bpy.types.Object, bpy.types.Scene):
        if hasattr(owner, "wilma_gobo"):
            del owner.wilma_gobo
    for cls in reversed(CLASSES):
        _unregister_class(cls)
    _items_by_category.clear()


def _unregister_class(cls):
    try:
        bpy.utils.unregister_class(cls)
    except RuntimeError:  # was never registered
        pass
