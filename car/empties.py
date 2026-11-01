"""Creates the Assetto Corsa suspension and steering empties around the 3D cursor.

Empties are rotated 90° on X like the rest of an AC car. Front is -Y, left is +X.
"""

import bpy
from math import radians
from mathutils import Matrix, Vector

# corner -> side of the car, front or rear
CORNERS: dict[str, tuple[int, int]] = {
    'LF': (1, -1),
    'RF': (-1, -1),
    'LR': (1, 1),
    'RR': (-1, 1),
}

# starting positions, meant to be moved onto the car
WHEEL_OFFSET: Vector = Vector((0.75, 1.2, 0.33))
HUB_INSET: float = 0.18
STEER_OFFSET: Vector = Vector((0, -0.45, 0.6))

AC_ROTATION: Matrix = Matrix.Rotation(radians(90), 4, 'X')


def new_empty(
    context: bpy.types.Context,
    name: str,
    location: Vector,
    parent: bpy.types.Object | None,
    created: list[str]
) -> bpy.types.Object:
    """Returns the named object, creating an empty at the location if it doesn't exist."""
    obj = bpy.data.objects.get(name)
    if obj:
        return obj

    obj = bpy.data.objects.new(name, None)
    obj.empty_display_size = 0.1
    context.collection.objects.link(obj)
    matrix: Matrix = Matrix.Translation(location) @ AC_ROTATION
    if parent:
        context.view_layer.update()
        obj.parent = parent
        matrix = parent.matrix_world.inverted() @ matrix
    obj.matrix_basis = matrix
    created.append(name)
    return obj


def corner_location(context: bpy.types.Context, side: int, end: int, inset: float = 0) -> Vector:
    """Returns the position of a corner, moved towards the center of the car by inset."""
    offset = Vector((side * (WHEEL_OFFSET.x - inset), end * WHEEL_OFFSET.y, WHEEL_OFFSET.z))
    return context.scene.cursor.location + offset


def report(created: list[str]) -> tuple[bool, str]:
    return True, f'Created {len(created)} empties.' if created else 'All empties already exist.'


def create_simple_suspension(context: bpy.types.Context) -> tuple[bool, str]:
    """Creates SUSP_ and WHEEL_ for each corner."""
    created: list[str] = []
    for corner, (side, end) in CORNERS.items():
        location: Vector = corner_location(context, side, end)
        new_empty(context, f'SUSP_{corner}', location, None, created)
        new_empty(context, f'WHEEL_{corner}', location, None, created)
    return report(created)


def create_complex_suspension(context: bpy.types.Context) -> tuple[bool, str]:
    """Creates HUB_ for each corner, with SUSP_ and WHEEL_ under it."""
    created: list[str] = []
    for corner, (side, end) in CORNERS.items():
        location: Vector = corner_location(context, side, end)
        hub = new_empty(context, f'HUB_{corner}', corner_location(context, side, end, HUB_INSET), None, created)
        new_empty(context, f'SUSP_{corner}', location, hub, created)
        new_empty(context, f'WHEEL_{corner}', location, hub, created)
    return report(created)


def create_steering(context: bpy.types.Context) -> tuple[bool, str]:
    """Creates STEER_HR and STEER_LR, under their COCKPIT_ empties if the car has them."""
    created: list[str] = []
    location: Vector = context.scene.cursor.location + STEER_OFFSET
    for lod in ('HR', 'LR'):
        new_empty(context, f'STEER_{lod}', location, bpy.data.objects.get(f'COCKPIT_{lod}'), created)
    return report(created)
