# SPDX-License-Identifier: GPL-3.0-or-later
"""Panels (3D Viewport > Sidebar > Wilma Gobos).

    Wilma Gobos            browse presets, add lights, pick a target
      Wilma Gobos Settings   the active gobo light: on/off, focus, duplicate, remove
        Pattern              the pattern's own controls
        Placement            scale, rotation, offset, flip
        Finish               invert, strength, contrast, tint, iris
      Light                  the lamp (also for the 3-point lights)
        Beam Shape
    Haze                   volumetric beams
    Exclude from Light     objects the Wilma lights skip
    Wilma Studio
"""

import bpy

from . import icons, linking, patterns, presets, rig, thumbs
from .constants import N_FINISH, N_IMAGE, N_PATTERN, N_TRANSFORM

TAB = "Wilma Gobos"
WEBSITE = "https://wilmastudio.co"

# -- helpers ----------------------------------------------------------------------------------


def _gobo_light(context):
    return rig.light_of(context.active_object)


def _active_lamp(context):
    """The lamp object the Light panel edits: a gobo light, or any other
    Wilma light (the 3-point area lights)."""
    light = _gobo_light(context)
    if light is not None:
        return light
    ob = context.active_object
    if ob is not None and ob.type == "LIGHT" and linking.in_wilma_collection(ob):
        return ob
    return None


def draw_inputs(layout, node, skip=("Vector",)):
    """The editable controls of a node group (a pattern, the placement...)."""
    if node is None:
        return
    col = layout.column(align=True)
    for socket in node.inputs:
        if socket.name in skip or socket.is_linked or not hasattr(socket, "default_value"):
            continue
        if socket.name == "Seed":
            row = col.row(align=True)
            row.prop(socket, "default_value", text="Seed")
            row.operator("wilma_gobo.random_seed", text="", **icons.kw("dice", "FILE_REFRESH"))
        elif socket.type in {"VALUE", "INT", "RGBA"}:
            col.prop(socket, "default_value", text=socket.name)


def _draw_socket(layout, node, name, text=None, **kw):
    if node is not None and name in node.inputs:
        layout.prop(node.inputs[name], "default_value", text=text or name, **kw)


class WilmaPanel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = TAB


class GoboLightPanel(WilmaPanel):
    """Panels that need an active gobo light."""

    @classmethod
    def poll(cls, context):
        return _gobo_light(context) is not None


# -- library ------------------------------------------------------------------------------------


class WILMA_PT_library(WilmaPanel, bpy.types.Panel):
    bl_label = "Wilma Gobos"
    bl_idname = "WILMA_PT_library"
    bl_order = 0

    def draw_header(self, context):
        self.layout.label(text="", **icons.kw("library", "LIGHT"))

    def draw(self, context):
        settings = context.scene.wilma_gobo
        layout = self.layout

        col = layout.column(align=True)
        col.prop(settings, "category", text="")
        col.template_icon_view(settings, "preset", show_labels=True, scale=7.0, scale_popup=5.0)

        info = presets.PRESET_BY_ID.get(settings.preset)
        if info:
            pattern = patterns.PATTERN_BY_ID[info[3]]
            thumb = thumbs.icon(settings.preset)
            col.label(text=info[1], **({"icon_value": thumb} if thumb else {"icon": pattern.icon}))
        elif settings.preset == presets.CUSTOM_ID:
            col.label(text=presets.CUSTOM_LABEL, **icons.kw("image", "IMAGE_DATA"))

        if settings.preset == presets.CUSTOM_ID:
            layout.prop(settings, "image_path", text="")

        layout.separator(factor=0.5)
        self.draw_add_buttons(context, layout, settings)

    def draw_add_buttons(self, context, layout, settings):
        row = layout.row()
        row.scale_y = 1.5
        row.operator("wilma_gobo.add", text="Add Wilma Gobos", **icons.kw("add", "ADD"))
        layout.operator("wilma_gobo.three_point", text="Add 3-Point Lights",
                        **icons.kw("three_point", "LIGHT"))

        # Target: edits the active light (a Track To constraint, shown in the
        # Constraints tab), or the default for new lights when none is active.
        layout.separator(factor=0.5)
        light = _gobo_light(context)
        if light is None:
            layout.prop(settings, "target", text="Target", **icons.kw("target", "OBJECT_DATA"))
        else:
            constraint = rig.target_constraint(light)
            if constraint is not None:
                layout.prop(constraint, "target", text="Target", **icons.kw("target", "OBJECT_DATA"))
            else:
                layout.prop(light.wilma_gobo, "target", text="Target", **icons.kw("target", "OBJECT_DATA"))

        ob = context.active_object
        if (ob is not None and ob.type == "LIGHT" and ob.data.type == "SPOT"
                and rig.plane_of(ob) is None):
            layout.operator("wilma_gobo.attach", text="Add Gobo to Selected Light",
                            **icons.kw("add", "LIGHT"))


# -- the active gobo light -------------------------------------------------------------------


class WILMA_PT_light(GoboLightPanel, bpy.types.Panel):
    bl_label = "Wilma Gobos Settings"
    bl_idname = "WILMA_PT_light"
    bl_order = 1

    def draw_header(self, context):
        self.layout.label(text="", **icons.kw("settings", "TOOL_SETTINGS"))

    def draw(self, context):
        light = _gobo_light(context)
        plane = rig.plane_of(light)
        layout = self.layout

        row = layout.row(align=True)
        row.label(text=light.name, **icons.kw("lamp", "OUTLINER_OB_LIGHT"))
        row.operator("wilma_gobo.duplicate", text="", **icons.kw("duplicate", "DUPLICATE"))
        row.operator("wilma_gobo.remove", text="", **icons.kw("remove", "X"))

        # Simple light / gobo switch: only the pattern's shadow is turned off.
        row = layout.row(align=True)
        row.scale_y = 1.2
        on = plane.visible_shadow
        row.prop(plane, "visible_shadow", text="Gobo On" if on else "Gobo Off", toggle=True,
                 **icons.kw("gobo_on" if on else "gobo_off", "SHADING_RENDERED"))

        material = rig.material_of(light)
        if material is not None and material.users > 1:
            layout.operator("wilma_gobo.make_unique", icon="LINKED")

        col = layout.column()
        col.use_property_split = True
        col.use_property_decorate = False
        col.prop(light.wilma_gobo, "distance", text="Focus")


class WILMA_PT_pattern(GoboLightPanel, bpy.types.Panel):
    bl_label = "Pattern"
    bl_idname = "WILMA_PT_pattern"
    bl_parent_id = "WILMA_PT_light"

    def draw_header(self, context):
        self.layout.label(text="", **icons.kw("pattern", "NODE_TEXTURE"))

    def draw(self, context):
        light = _gobo_light(context)
        layout = self.layout
        if rig.current_pattern(light) == patterns.IMAGE:
            image_node = rig.node(light, N_IMAGE)
            layout.template_ID(image_node, "image", new="image.new", open="image.open")
            image = image_node.image
            layout.prop(image_node, "interpolation", text="")
            if image is not None and not rig.is_placeholder(image) and image.source == "FILE":
                layout.prop(image, "filepath", text="")
        else:
            draw_inputs(layout, rig.node(light, N_PATTERN))
        layout.operator("wilma_gobo.reset", text="Reset Values", **icons.kw("reset", "LOOP_BACK"))


class WILMA_PT_placement(GoboLightPanel, bpy.types.Panel):
    bl_label = "Placement"
    bl_idname = "WILMA_PT_placement"
    bl_parent_id = "WILMA_PT_light"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", **icons.kw("placement", "ORIENTATION_GLOBAL"))

    def draw(self, context):
        light = _gobo_light(context)
        transform = rig.node(light, N_TRANSFORM)
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        col = layout.column()
        _draw_socket(col, transform, "Scale")
        _draw_socket(col, transform, "Rotation")
        _draw_socket(col, transform, "Offset X")
        _draw_socket(col, transform, "Offset Y")
        col.prop(light.wilma_gobo, "flip", text="Flip")


class WILMA_PT_finish(GoboLightPanel, bpy.types.Panel):
    bl_label = "Finish"
    bl_idname = "WILMA_PT_finish"
    bl_parent_id = "WILMA_PT_light"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", **icons.kw("finish", "SHADERFX"))

    def draw(self, context):
        light = _gobo_light(context)
        finish = rig.node(light, N_FINISH)
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        col = layout.column()
        col.prop(light.wilma_gobo, "invert", text="Invert")
        _draw_socket(col, finish, "Strength", slider=True)
        _draw_socket(col, finish, "Contrast", slider=True)
        _draw_socket(col, finish, "Tint")
        col.separator()
        _draw_socket(col, finish, "Iris", slider=True)
        _draw_socket(col, finish, "Iris Softness", text="Softness", slider=True)


# -- the lamp (same controls as the Light data tab) ---------------------------------------------


class WILMA_PT_lamp(WilmaPanel, bpy.types.Panel):
    bl_label = "Light"
    bl_idname = "WILMA_PT_lamp"
    bl_order = 2
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return _active_lamp(context) is not None

    def draw_header(self, context):
        self.layout.label(text="", **icons.kw("lamp", "OUTLINER_DATA_LIGHT"))

    def draw(self, context):
        ob = _active_lamp(context)
        lamp = ob.data
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False

        if lamp.type != "SPOT" and rig.plane_of(ob) is not None:
            col = layout.column()
            col.alert = True
            col.prop(lamp, "type", text="Type")
            col.prop(ob.wilma_gobo, "size", text="Pattern Size")

        col = layout.column()
        if lamp.use_temperature:
            col.prop(lamp, "temperature", text="Temperature")
        else:
            col.prop(lamp, "color", text="Color")
        col.prop(lamp, "use_temperature", text="Use Temperature")
        col.separator()
        col.prop(lamp, "energy", text="Power")
        col.prop(lamp, "exposure", text="Exposure")
        col.separator()
        if lamp.type == "AREA":
            col.prop(lamp, "size", text="Size")
        else:
            col.prop(lamp, "shadow_soft_size", text="Radius")
        if lamp.type != "AREA":
            col.prop(lamp, "use_soft_falloff", text="Soft Falloff")
        col.separator()
        col.prop(lamp, "normalize", text="Normalize")
        col.prop(lamp, "use_custom_distance", text="Custom Distance")
        if lamp.use_custom_distance:
            col.prop(lamp, "cutoff_distance", text="Distance")


class WILMA_PT_lamp_beam(WilmaPanel, bpy.types.Panel):
    bl_label = "Beam Shape"
    bl_idname = "WILMA_PT_lamp_beam"
    bl_parent_id = "WILMA_PT_lamp"

    def draw_header(self, context):
        self.layout.label(text="", **icons.kw("beam", "LIGHT_SPOT"))

    @classmethod
    def poll(cls, context):
        ob = _active_lamp(context)
        return ob is not None and ob.data.type == "SPOT"

    def draw(self, context):
        lamp = _active_lamp(context).data
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        col = layout.column()
        col.prop(lamp, "spot_size", text="Spot Size")
        col.prop(lamp, "spot_blend", text="Blend", slider=True)
        col.prop(lamp, "show_cone", text="Show Cone")


# -- scene: haze and exclude list --------------------------------------------------------------


class WILMA_PT_haze(WilmaPanel, bpy.types.Panel):
    bl_label = "Haze"
    bl_idname = "WILMA_PT_haze"
    bl_order = 3
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        row = self.layout.row(align=True)
        row.label(text="", **icons.kw("haze", "VOLUME_DATA"))
        row.prop(context.scene.wilma_gobo, "haze", text="")

    def draw(self, context):
        settings = context.scene.wilma_gobo
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        col = layout.column()
        col.active = settings.haze
        col.prop(settings, "haze_density", text="Density")


class WILMA_PT_exclude(WilmaPanel, bpy.types.Panel):
    bl_label = "Exclude from Light"
    bl_idname = "WILMA_PT_exclude"
    bl_order = 4
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return linking.has_wilma_setup()

    def draw_header(self, context):
        self.layout.label(text="", **icons.kw("exclude", "RESTRICT_RENDER_OFF"))

    def draw(self, context):
        layout = self.layout
        row = layout.row()
        row.scale_y = 1.1
        row.operator("wilma_gobo.exclude_add", text="Add Selected", **icons.kw("add", "ADD"))
        excluded = linking.excluded_objects()
        if not excluded:
            return
        col = layout.box().column(align=True)
        for ob in excluded:
            row = col.row(align=True)
            row.label(text=ob.name, icon="OBJECT_DATA")
            row.operator("wilma_gobo.exclude_remove", text="", **icons.kw("remove", "X")).object_name = ob.name


class WILMA_PT_website(WilmaPanel, bpy.types.Panel):
    bl_label = "Wilma Studio"
    bl_idname = "WILMA_PT_website"
    bl_order = 5
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", **icons.kw("studio", "URL"))

    def draw(self, context):
        self.layout.operator("wm.url_open", text="wilmastudio.co", **icons.kw("studio", "URL")).url = WEBSITE


CLASSES = (WILMA_PT_library, WILMA_PT_light, WILMA_PT_pattern, WILMA_PT_placement,
           WILMA_PT_finish, WILMA_PT_lamp, WILMA_PT_lamp_beam, WILMA_PT_haze,
           WILMA_PT_exclude, WILMA_PT_website)


def draw_add_menu(self, _context):
    self.layout.operator("wilma_gobo.add", text="Wilma Gobos", **icons.kw("library", "LIGHT"))


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.VIEW3D_MT_light_add.append(draw_add_menu)


def unregister():
    try:
        bpy.types.VIEW3D_MT_light_add.remove(draw_add_menu)
    except ValueError:  # was never added
        pass
    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:  # was never registered
            pass
