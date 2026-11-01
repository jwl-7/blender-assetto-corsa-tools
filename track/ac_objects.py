"""Creates Assetto Corsa logical track objects (start grid, pits, hotlap start, timing gates).

AC objects are small triangle meshes rotated 90° on X, so local Z points forward and local Y points up
(the Z forward / Y up orientation ksEditor expects). The triangle tip points in the driving direction.
"""

import re
import bpy
from math import radians
from mathutils import Matrix, Vector

AC_COLLECTION_NAME = 'AC_OBJECTS'
AC_MATERIAL_NAME = 'AC_OBJECT'
AC_OBJ_PREFIX = {
    'START':  'AC_START',
    'HOTLAP': 'AC_HOTLAP_START',
    'PIT':    'AC_PIT',
    'TIME':   'AC_TIME',
}

# 3D cursor orientation (Z up) -> AC object orientation (Y up, Z forward)
CURSOR_TO_AC_OBJECT = Matrix.Rotation(radians(90), 4, 'X')

# local axes of an AC object
BACKWARD = Vector((0, 0, -1))
LEFT = Vector((1, 0, 0))

# triangle with its tip along local +Z and its face normal along local +Y (up)
TRIANGLE_VERTS = ((0.5, 0, 0), (-0.5, 0, 0), (0, 0, 2))


def get_collection(context: bpy.types.Context) -> bpy.types.Collection:
    """Returns the AC objects collection, creating it if needed."""
    collection = bpy.data.collections.get(AC_COLLECTION_NAME)
    if collection is None:
        collection = bpy.data.collections.new(AC_COLLECTION_NAME)
    if collection.name not in context.scene.collection.children:
        context.scene.collection.children.link(collection)
    return collection


def get_numbered(prefix: str, suffix: str = '') -> dict[int, bpy.types.Object]:
    """Returns existing objects named <prefix>_<n><suffix> keyed by n."""
    pattern = re.compile(rf'^{prefix}_(\d+){suffix}$')
    found = {}
    for obj in bpy.data.objects:
        m = pattern.match(obj.name)
        if m:
            found[int(m.group(1))] = obj
    return found


def get_material() -> bpy.types.Material:
    """Returns the shared red AC object material, creating it if needed."""
    mat = bpy.data.materials.get(AC_MATERIAL_NAME)
    if mat is None:
        mat = bpy.data.materials.new(AC_MATERIAL_NAME)
        mat.diffuse_color = (0.8, 0, 0, 1)
    return mat


def new_ac_object(context: bpy.types.Context, name: str, matrix: Matrix) -> bpy.types.Object:
    """Creates an AC object triangle with the given world matrix."""
    mesh = bpy.data.meshes.new(f'{name}_Mesh')
    mesh.from_pydata(TRIANGLE_VERTS, [], [(0, 1, 2)])
    mesh.update()
    mesh.materials.append(get_material())

    obj = bpy.data.objects.new(name, mesh)
    obj.matrix_world = matrix
    get_collection(context).objects.link(obj)
    return obj


def select_only(context: bpy.types.Context, objects: list[bpy.types.Object]):
    """Selects the given objects and makes the last one active."""
    for obj in context.selected_objects:
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    context.view_layer.objects.active = objects[-1]


def offset_matrix(matrix: Matrix, local_offset: Vector) -> Matrix:
    """Moves a matrix along its own local axes, ignoring its scale."""
    loc, rot, _ = matrix.decompose()
    return Matrix.Translation(loc + rot @ local_offset) @ rot.to_matrix().to_4x4()


def cursor_matrix(context: bpy.types.Context) -> Matrix:
    """Returns the 3D cursor location and rotation as an AC object matrix."""
    return context.scene.cursor.matrix @ CURSOR_TO_AC_OBJECT


def create_start(context: bpy.types.Context, spacing: float, offset: float, align_right: bool) -> str:
    """Adds the next AC_START_<n>, staggered behind the previous grid slot."""
    prefix = AC_OBJ_PREFIX['START']
    existing = get_numbered(prefix)
    if not existing:
        index, matrix = 0, cursor_matrix(context)
    else:
        last = max(existing)
        index = last + 1
        side = offset if index % 2 else -offset
        if align_right:
            side = -side
        matrix = offset_matrix(existing[last].matrix_world, BACKWARD * spacing + LEFT * side)

    obj = new_ac_object(context, f'{prefix}_{index}', matrix)
    select_only(context, [obj])
    return f'Created {obj.name}'


def create_pit(context: bpy.types.Context, spacing: float) -> str:
    """Adds the next AC_PIT_<n>, in a line behind the previous pit box."""
    prefix = AC_OBJ_PREFIX['PIT']
    existing = get_numbered(prefix)
    if not existing:
        index, matrix = 0, cursor_matrix(context)
    else:
        last = max(existing)
        index = last + 1
        matrix = offset_matrix(existing[last].matrix_world, BACKWARD * spacing)

    obj = new_ac_object(context, f'{prefix}_{index}', matrix)
    select_only(context, [obj])
    return f'Created {obj.name}'


def create_hotlap(context: bpy.types.Context) -> str:
    """Adds AC_HOTLAP_START_0 at the 3D cursor. AC only uses one hotlap start."""
    name = f"{AC_OBJ_PREFIX['HOTLAP']}_0"
    obj = bpy.data.objects.get(name)
    if obj:
        select_only(context, [obj])
        return f'{name} already exists, selected it.'

    obj = new_ac_object(context, name, cursor_matrix(context))
    select_only(context, [obj])
    return f'Created {name}'


def create_timing(context: bpy.types.Context, width: float) -> str:
    """Adds the next AC_TIME_<n>_L / AC_TIME_<n>_R gate pair centered on the 3D cursor."""
    prefix = AC_OBJ_PREFIX['TIME']
    existing = set(get_numbered(prefix, '_L')) | set(get_numbered(prefix, '_R'))
    index = max(existing) + 1 if existing else 0

    center = cursor_matrix(context)
    obj_l = new_ac_object(context, f'{prefix}_{index}_L', offset_matrix(center, LEFT * (width / 2)))
    obj_r = new_ac_object(context, f'{prefix}_{index}_R', offset_matrix(center, LEFT * (-width / 2)))
    select_only(context, [obj_l, obj_r])
    return f'Created {obj_l.name} and {obj_r.name}'


def validate(objects: list[bpy.types.Object]) -> list[str]:
    """Returns warnings about missing or incomplete AC objects among the given objects."""
    names = { obj.name for obj in objects }
    warnings = []

    if not any(re.match(rf"^{AC_OBJ_PREFIX['START']}_\d+$", n) for n in names):
        warnings.append('No AC_START_<n> objects. AC needs at least AC_START_0.')
    if not any(re.match(rf"^{AC_OBJ_PREFIX['PIT']}_\d+$", n) for n in names):
        warnings.append('No AC_PIT_<n> objects. AC needs at least AC_PIT_0.')
    if f"{AC_OBJ_PREFIX['HOTLAP']}_0" not in names:
        warnings.append('No AC_HOTLAP_START_0 object.')

    timing = { m.group(1, 2) for n in names if (m := re.match(rf"^{AC_OBJ_PREFIX['TIME']}_(\d+)_(L|R)$", n)) }
    for index in sorted({ i for i, _ in timing }, key=int):
        for side in ('L', 'R'):
            if (index, side) not in timing:
                warnings.append(f"Timing gate {index} is missing AC_TIME_{index}_{side}.")

    return warnings
