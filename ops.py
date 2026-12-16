# SPDX-License-Identifier: GPL-3.0-or-later
"""Operators."""

import random

import bpy

from . import lights, linking, presets, rig


def _gobo_light(context):
    return rig.light_of(context.active_object)


def _subject(context):
    """The object a quick setup is built around: the active object if it is
    selected, otherwise the first selected object."""
    selected = context.selected_objects
    if not selected:
        return None
    active = context.active_object
    return active if active in selected else selected[0]


def _ensure_object_mode(context):
    if context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def _select_only(context, objects):
    for ob in context.selected_objects:
        ob.select_set(False)
    for ob in objects:
        ob.select_set(True)
    context.view_layer.objects.active = objects[0]


class GoboLightPoll:
    @classmethod
    def poll(cls, context):
        return _gobo_light(context) is not None


class WG_OT_add(bpy.types.Operator):
    bl_idname = "wilma_gobo.add"
    bl_label = "Add Wilma Gobos"
    bl_description = ("Add a spot light that casts the chosen pattern, aimed at the Target "
                      "object, which it then follows (or at the 3D cursor if there is none)")
    bl_options = {"REGISTER", "UNDO"}

    preset: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        _ensure_object_mode(context)
        settings = context.scene.wilma_gobo
        preset = self.preset or settings.preset
        if preset != presets.CUSTOM_ID and preset not in presets.PRESET_BY_ID:
            self.report({"ERROR"}, f"Unknown preset: {preset!r}")
            return {"CANCELLED"}
        ob = lights.create_gobo_light(context, preset, settings.target, settings.image_path)
        if preset == presets.CUSTOM_ID and settings.image_path:
            image = rig.node(ob, "Image").image
            if rig.is_placeholder(image):
                self.report({"WARNING"}, f"Could not load image: {settings.image_path}")
        _select_only(context, [ob])
        return {"FINISHED"}


class WG_OT_three_point(bpy.types.Operator):
    bl_idname = "wilma_gobo.three_point"
    bl_label = "Add 3-Point Lights"
    bl_description = ("Quick three-point lighting around the selected object: Key, Fill and "
                      "Rim area lights that track it")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return bool(context.selected_objects)

    def execute(self, context):
        _ensure_object_mode(context)
        subject = _subject(context)
        if subject is None:
            self.report({"WARNING"}, "Select an object to light first")
            return {"CANCELLED"}
        _select_only(context, lights.create_three_point(context, subject))
        return {"FINISHED"}


class WG_OT_attach(bpy.types.Operator):
    bl_idname = "wilma_gobo.attach"
    bl_label = "Add Gobo to Spot Light"
    bl_description = "Give the selected spot lights a gobo pattern"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return any(o.type == "LIGHT" and o.data.type == "SPOT" for o in context.selected_objects)

    def execute(self, context):
        settings = context.scene.wilma_gobo
        for ob in context.selected_objects:
            if ob.type == "LIGHT" and ob.data.type == "SPOT" and rig.plane_of(ob) is None:
                rig.attach(ob, settings.preset, settings.image_path)
                if settings.target is not None:
                    rig.set_target(ob, settings.target)
        return {"FINISHED"}


class WG_OT_apply_preset(GoboLightPoll, bpy.types.Operator):
    bl_idname = "wilma_gobo.apply_preset"
    bl_label = "Apply Preset"
    bl_description = "Set the active gobo light's pattern and settings to a preset"
    bl_options = {"REGISTER", "UNDO"}

    preset: bpy.props.StringProperty(options={"HIDDEN"})

    def execute(self, context):
        if self.preset != presets.CUSTOM_ID and self.preset not in presets.PRESET_BY_ID:
            self.report({"ERROR"}, f"Unknown preset: {self.preset!r}")
            return {"CANCELLED"}
        rig.apply_preset(_gobo_light(context), self.preset, context.scene.wilma_gobo.image_path)
        return {"FINISHED"}


class WG_OT_duplicate(GoboLightPoll, bpy.types.Operator):
    bl_idname = "wilma_gobo.duplicate"
    bl_label = "Duplicate Gobo Light"
    bl_description = "Duplicate the light together with its own copy of the gobo pattern"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        _select_only(context, [rig.clone(_gobo_light(context))])
        return {"FINISHED"}


class WG_OT_remove(GoboLightPoll, bpy.types.Operator):
    bl_idname = "wilma_gobo.remove"
    bl_label = "Remove Gobo"
    bl_description = "Delete the shadow pattern and keep the lamp"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        light = _gobo_light(context)
        rig.detach(light)
        _select_only(context, [light])
        return {"FINISHED"}


class WG_OT_random_seed(bpy.types.Operator):
    bl_idname = "wilma_gobo.random_seed"
    bl_label = "Random Seed"
    bl_description = "Pick a new random variation of the pattern"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        pattern = rig.node(_gobo_light(context), "Pattern")
        return pattern is not None and not pattern.mute and "Seed" in pattern.inputs

    def execute(self, context):
        pattern = rig.node(_gobo_light(context), "Pattern")
        pattern.inputs["Seed"].default_value = float(random.randint(0, 999))
        return {"FINISHED"}


class WG_OT_reset(GoboLightPoll, bpy.types.Operator):
    bl_idname = "wilma_gobo.reset"
    bl_label = "Reset Pattern"
    bl_description = "Set the pattern, placement and finish back to their defaults"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        light = _gobo_light(context)
        rig.set_pattern(light, rig.current_pattern(light))
        rig.reset_look(light)
        return {"FINISHED"}


class WG_OT_make_unique(GoboLightPoll, bpy.types.Operator):
    bl_idname = "wilma_gobo.make_unique"
    bl_label = "Make Unique"
    bl_description = ("This pattern is shared with other lights (e.g. after duplicating). "
                      "Give this light its own copy")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        rig.make_unique(_gobo_light(context))
        return {"FINISHED"}


class WG_OT_exclude_add(bpy.types.Operator):
    bl_idname = "wilma_gobo.exclude_add"
    bl_label = "Add to Exclude"
    bl_description = ("Put the selected objects on the exclude list: no Wilma light will "
                      "illuminate them. Objects can also be dragged into the 'Wilma Excluded' "
                      "collection in the Outliner")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return any(linking.can_exclude(o) for o in context.selected_objects)

    def execute(self, context):
        added = sum(linking.add_exclude(ob, context) for ob in context.selected_objects)
        if not added:
            self.report({"WARNING"}, "Select objects to exclude first")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Excluded {added} object(s) from all Wilma lights")
        return {"FINISHED"}


class WG_OT_exclude_remove(bpy.types.Operator):
    bl_idname = "wilma_gobo.exclude_remove"
    bl_label = "Remove from Exclude"
    bl_description = "Take this object off the exclude list; Wilma lights illuminate it again"
    bl_options = {"REGISTER", "UNDO"}

    object_name: bpy.props.StringProperty(options={"HIDDEN"})

    def execute(self, context):
        ob = bpy.data.objects.get(self.object_name)
        return {"FINISHED"} if linking.remove_exclude(ob) else {"CANCELLED"}


CLASSES = (WG_OT_add, WG_OT_three_point, WG_OT_attach, WG_OT_apply_preset, WG_OT_duplicate,
           WG_OT_remove, WG_OT_random_seed, WG_OT_reset, WG_OT_make_unique,
           WG_OT_exclude_add, WG_OT_exclude_remove)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:  # was never registered
            pass
