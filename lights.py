# SPDX-License-Identifier: GPL-3.0-or-later
"""Creating lights: the gobo spot light and the quick 3-point area rig."""

import math

import bpy
from mathutils import Vector

from . import linking, rig
from .constants import (
    DEFAULT_DISTANCE,
    DEFAULT_ENERGY,
    DEFAULT_SPOT_SIZE_DEG,
    DISTANCE,
    STARTING_OFFSET,
)


def create_gobo_light(context, preset_id, target=None, image_path=""):
    """New spot light named W_Gobo_NN in the shared "Wilma Gobos" collection,
    showing a preset. With a target object the lamp follows it (Track To);
    otherwise it is aimed once at the 3D cursor. A big target pushes the lamp
    further away."""
    if target is not None:
        point = Vector(target.matrix_world.translation)
        reach = max(1.0, max(target.dimensions) / 2.0)
    else:
        point = Vector(context.scene.cursor.location)
        reach = 1.0

    name = rig.next_light_name()
    lamp = bpy.data.lights.new(name, "SPOT")
    lamp.energy = DEFAULT_ENERGY
    lamp.spot_size = math.radians(DEFAULT_SPOT_SIZE_DEG)
    lamp.spot_blend = 0.05
    lamp.shadow_soft_size = 0.0  # sharp, like a gobo projector; raise for softer shadows
    ob = bpy.data.objects.new(name, lamp)
    linking.wilma_collection(context).objects.link(ob)
    linking.link_exclude(ob, context)
    ob.location = point + Vector(STARTING_OFFSET) * reach
    rig.aim(ob, point)
    ob[DISTANCE] = DEFAULT_DISTANCE
    rig.attach(ob, preset_id, image_path)
    if target is not None:
        rig.set_target(ob, target)
    return ob


# -- 3-point lighting ---------------------------------------------------------------


# name, azimuth from the front axis (deg, + = left), elevation (deg),
# power (W, fixed), exposure (stops: carries the balance), size relative to the subject
THREE_POINT_SPECS = (
    ("Key", 45.0, 35.0, 10.0, 5.0, 1.2),
    ("Fill", -55.0, 20.0, 10.0, 3.0, 1.8),
    ("Rim", 155.0, 40.0, 10.0, 2.0, 0.7),
)


def three_point_layout(center, radius):
    """(name, location, energy, exposure, size) of a Key / Fill / Rim area-light
    trio around a subject of the given radius; the subject's front faces -Y."""
    radius = max(radius, 0.25)
    distance = max(2.0, 3.0 * radius)
    layout = []
    for name, azimuth, elevation, energy, exposure, size_factor in THREE_POINT_SPECS:
        az, el = math.radians(azimuth), math.radians(elevation)
        offset = Vector((math.sin(az) * math.cos(el),
                         -math.cos(az) * math.cos(el),
                         math.sin(el))) * distance
        layout.append((name, center + offset, energy, exposure,
                       max(0.25, radius * size_factor)))
    return layout


def create_three_point(context, subject):
    """Key, Fill and Rim area lights around ``subject``, each tracking it."""
    radius = max(max(subject.dimensions) * 0.5, 0.25) if len(subject.dimensions) else 0.25
    center = subject.matrix_world.translation.copy()
    collection = linking.wilma_collection(context)
    created = []
    for name, location, energy, exposure, size in three_point_layout(center, radius):
        lamp = bpy.data.lights.new(name, "AREA")
        lamp.energy = energy
        lamp.exposure = exposure
        lamp.size = size
        ob = bpy.data.objects.new(name, lamp)
        collection.objects.link(ob)
        linking.link_exclude(ob, context)
        ob.location = location
        rig.set_target(ob, subject)
        created.append(ob)
    return created
