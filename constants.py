# SPDX-License-Identifier: GPL-3.0-or-later
"""Names, tags and defaults shared by every module.

The string values are stored inside .blend files (custom properties, node and
collection names), so they must stay stable between add-on versions.
"""

# -- custom properties ---------------------------------------------------------
PLANE_TAG = "wg_shadow_plane"      # object: marks the hidden gobo plane
MAT_TAG = "wg_shadow_material"     # material: marks a gobo material
DISTANCE = "wg_distance"           # light object: lamp -> plane distance (focus)
SIZE = "wg_size"                   # light object: plane width for non-spot lamps
LAMP_TYPE = "wg_lamp_type"         # plane: lamp type its drivers were built for
MAT_PATTERN = "wg_pattern"         # material / node group: pattern id
MAT_PRESET = "wg_preset"           # material: preset id last applied
GROUP_VERSION_KEY = "wg_version"   # node group: build version

# -- naming --------------------------------------------------------------------
LIGHT_PREFIX = "W_Gobo"            # W_Gobo_01, W_Gobo_02, ...
PLANE_PREFIX = "W_Pattern"         # W_Pattern_01, W_Pattern_02, ...
COLLECTION_NAME = "Wilma Gobos"
EXCLUDED_COLLECTION_NAME = "Wilma Excluded"
CONSTRAINT_NAME = "Wilma Target"
HAZE_NODE = "Wilma Haze"

# -- material node names -------------------------------------------------------
N_TRANSFORM = "Transform"
N_PATTERN = "Pattern"
N_IMAGE = "Image"
N_FINISH = "Finish"
N_IMAGE_MAPPING = "Image Mapping"

# -- defaults ------------------------------------------------------------------
SPOT_MARGIN = 1.1                  # plane is a bit wider than the cone: no light leaks
DEFAULT_ENERGY = 1500.0
DEFAULT_SPOT_SIZE_DEG = 45.0
DEFAULT_DISTANCE = 1.0
DEFAULT_SIZE = 2.0
DEFAULT_HAZE_DENSITY = 0.03
STARTING_OFFSET = (1.5, -2.5, 3.5)  # where a new light starts, relative to its target
