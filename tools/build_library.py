# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake every Wilma node group into ``data/patterns.blend``.

Run it after changing a pattern (or GROUP_VERSION), with Blender 5.2:

    blender -b --factory-startup --python tools/build_library.py

or with the ``bpy`` Python module:

    python tools/build_library.py
"""

import importlib
import json
import os
import sys
import time
import types

os.environ["WILMA_GOBO_DEV"] = "1"  # make the add-on build groups from code

import bpy  # noqa: E402

PKG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(PKG_DIR, "data", "patterns.blend")
DEPS = os.path.join(PKG_DIR, "data", "patterns.json")


def load_patterns():
    """Import only the pattern definitions, without registering the add-on."""
    package = types.ModuleType("wilma_gobo_build")
    package.__path__ = [PKG_DIR]
    sys.modules["wilma_gobo_build"] = package
    return importlib.import_module("wilma_gobo_build.patterns")


def main():
    patterns = load_patterns()
    start = time.perf_counter()
    for name, build in patterns.all_builders().items():
        # a pattern may already exist because another one nests it
        if not patterns.is_current(bpy.data.node_groups.get(name)):
            ng = build()
            print(f"  built {name} ({len(ng.nodes)} nodes)")
    groups = patterns.all_groups()
    nested = {}
    for ng in groups:
        ng.use_fake_user = True
        inside = sorted({n.node_tree.name for n in ng.nodes
                         if n.bl_idname == "ShaderNodeGroup" and n.node_tree})
        if inside:
            nested[ng.name] = inside
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bpy.data.libraries.write(OUT, set(groups), compress=True)
    with open(DEPS, "w", encoding="utf-8") as f:
        json.dump(nested, f, indent=1, sort_keys=True)
        f.write("\n")
    size = os.path.getsize(OUT) / 1024
    print(f"Wrote {len(groups)} node groups to {OUT} "
          f"({size:.0f} KB, {time.perf_counter() - start:.1f} s)")


if __name__ == "__main__":
    main()
