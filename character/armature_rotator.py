import bpy
from math import radians


def add_armature_rotation(context: bpy.types.Context) -> tuple[bool, str]:
    """Corrects armature orientation using the rotation 'sandwich' method."""
    obj = context.active_object

    if not obj or obj.type != 'ARMATURE':
        return False, 'No armature found or selected.'

    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    context.view_layer.objects.active = obj

    obj.rotation_euler[0] -= radians(90)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    obj.rotation_euler[0] += radians(90)

    return True, 'Added 90° rotation to armature.'


def add_object_rotation(context: bpy.types.Context) -> tuple[bool, str]:
    """Adds 90° X rotation to all selected objects using the same 'sandwich' method."""
    objects = list(context.selected_objects)

    if not objects:
        return False, 'No objects selected.'

    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    for obj in objects:
        obj.rotation_euler[0] -= radians(90)

    try:
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    except RuntimeError as e:
        for obj in objects:
            obj.rotation_euler[0] += radians(90)
        return False, f'Could not apply rotation:\n{e}'

    for obj in objects:
        obj.rotation_euler[0] += radians(90)

    return True, f'Added 90° rotation to {len(objects)} object(s).'
