"""Exports the scene to FBX with the settings ksEditor expects for tracks."""

import bpy
from typing import Any


def export_fbx(context: Any, filepath: str, use_selection: bool):
    """Exports to FBX for ksEditor."""
    bpy.ops.export_scene.fbx(
        filepath=filepath,
        check_existing=False,
        use_selection=use_selection,
        global_scale=0.01,
        apply_unit_scale=True,
        apply_scale_options='FBX_SCALE_ALL',
        object_types={ 'EMPTY', 'MESH', 'OTHER' },
        axis_forward='-Z',
        axis_up='Y',
        use_tspace=True,
        use_mesh_modifiers=True,
        use_mesh_modifiers_render=True,
        use_triangles=True,
        mesh_smooth_type='OFF',
        colors_type='SRGB',
    )
