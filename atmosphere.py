# SPDX-License-Identifier: GPL-3.0-or-later
"""Haze: a thin scattering volume in the world so spot lights draw beams."""

import bpy
from mathutils import Vector

from .constants import DEFAULT_HAZE_DENSITY, HAZE_NODE


def haze_node(world):
    if world is None or world.node_tree is None:
        return None
    return world.node_tree.nodes.get(HAZE_NODE)


def haze_enabled(scene):
    return haze_node(scene.world) is not None


def haze_density(scene):
    node = haze_node(scene.world)
    return node.inputs["Density"].default_value if node else DEFAULT_HAZE_DENSITY


def set_haze_density(scene, value):
    node = haze_node(scene.world)
    if node is not None:
        node.inputs["Density"].default_value = value


def set_haze(scene, enable, density=DEFAULT_HAZE_DENSITY):
    """Switch the world haze on or off. A volume of the user's own is never touched."""
    if not enable:
        node = haze_node(scene.world)
        if node is not None:
            scene.world.node_tree.nodes.remove(node)
        return
    world = scene.world
    if world is None:
        world = scene.world = bpy.data.worlds.new("World")
    if hasattr(world, "use_nodes") and not world.use_nodes:
        world.use_nodes = True
    tree = world.node_tree
    if tree.nodes.get(HAZE_NODE):
        return
    output = next((n for n in tree.nodes
                   if n.bl_idname == "ShaderNodeOutputWorld" and n.is_active_output), None)
    if output is None:
        output = tree.nodes.new("ShaderNodeOutputWorld")
    if output.inputs["Volume"].is_linked:
        return  # keep the user's own volume
    volume = tree.nodes.new("ShaderNodeVolumeScatter")
    volume.name = volume.label = HAZE_NODE
    volume.inputs["Density"].default_value = density
    volume.location = output.location + Vector((-220.0, -200.0))
    tree.links.new(volume.outputs[0], output.inputs["Volume"])
