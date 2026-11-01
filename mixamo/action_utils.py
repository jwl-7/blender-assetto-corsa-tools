import bpy
from typing import Any


def get_channelbags(action: bpy.types.Action) -> list[Any]:
    """Returns the containers of an action's groups and fcurves.

    Blender 4.4+ (layered actions) keeps them in channelbags, older versions directly on the action.
    """
    if not hasattr(action, 'layers'):
        return [action]
    return [bag for layer in action.layers for strip in layer.strips for bag in getattr(strip, 'channelbags', [])]
