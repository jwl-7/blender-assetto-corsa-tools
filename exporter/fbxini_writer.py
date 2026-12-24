"""[BLENDER SCENE] -> FBX [INI]

Generates a ksEditor persistence file (fbx.ini) from the Blender scene, so ksEditor is not needed
to set up materials. Sections already in an existing fbx.ini keep their values.

Image textures are listed as <image name>.dds, materials without an image texture as <material name>.dds
(a solid color texture made by the DDS converter), and AC object materials as NULL.dds.
"""

import os
import re
import bpy
from typing import Any, Iterator
from .exporter_utils import get_texture_nodes
from ..importer.fbxini_reader import parse_ini

NULL_TEXTURE = 'NULL.dds'
AC_OBJECT_MATERIAL = 'AC_OBJECT'
EXPORTED_OBJECT_TYPES = { 'EMPTY', 'MESH', 'CURVE', 'SURFACE', 'FONT', 'META' }

# ksPerPixel values used for every track material without its own shader properties
TRACK_DEFAULT_PROPERTIES: tuple[tuple[str, float], ...] = (
    ('ksAmbient', 0.2),
    ('ksDiffuse', 0.2),
    ('ksSpecular', 0.2),
    ('ksSpecularEXP', 10.0),
    ('ksEmissive', 0.0),
    ('ksAlphaRef', 0.0),
)

TEXTURE_SLOT_ORDER: tuple[str, ...] = (
    'txDiffuse', 'txNormal', 'txMaps', 'txDetail', 'txDetailNM', 'txEmissive', 'txEnvironment'
)


def fmt(value: float) -> str:
    """Formats a float the way ksEditor writes it (0.2, 10, 0)."""
    return f'{value:g}'


def fmt_vec(values: Any) -> str:
    return ','.join(fmt(v) for v in values)


def dds_name(image: bpy.types.Image) -> str:
    """Returns the .dds file name for an image (road.png -> road.dds)."""
    name = bpy.path.basename(image.filepath) if image.filepath else image.name
    return os.path.splitext(name)[0] + '.dds'


def solid_color_dds_name(material: bpy.types.Material) -> str:
    """Returns the .dds file name of the solid color texture made for a material without image textures."""
    return re.sub(r'[\\/:*?"<>|]', '_', material.name) + '.dds'


def is_base_color_node(node: bpy.types.ShaderNodeTexImage) -> bool:
    return any(link.to_socket.name == 'Base Color' for out in node.outputs for link in out.links)


def get_image_texture_nodes(material: bpy.types.Material) -> list[bpy.types.ShaderNodeTexImage]:
    """Returns the material's image texture nodes, the one wired into Base Color first."""
    nodes = [n for n in get_texture_nodes(material) if n.image and not n.name.startswith('__')]
    nodes.sort(key=lambda n: not is_base_color_node(n))
    return nodes


def get_material_textures(material: bpy.types.Material) -> list[tuple[str, str]]:
    """Returns (slot name, texture file) pairs, one per slot, in AC slot order."""
    if material.name == AC_OBJECT_MATERIAL:
        return [('txDiffuse', NULL_TEXTURE)]

    textures: dict[str, str] = {}
    for node in get_image_texture_nodes(material):
        slot = node.assettoCorsa.shaderInputName.strip() or 'txDiffuse'
        textures.setdefault(slot, dds_name(node.image))

    if not textures:
        textures['txDiffuse'] = solid_color_dds_name(material)

    order = { name: i for i, name in enumerate(TEXTURE_SLOT_ORDER) }
    return sorted(textures.items(), key=lambda t: order.get(t[0], len(order)))


def build_material_section(material: bpy.types.Material) -> list[tuple[str, str]]:
    """Returns the key/value pairs of a [MATERIAL_<n>] section."""
    ac_mat = material.assettoCorsa
    if ac_mat.shaderProperties:
        properties = [(p.name, p.valueA, p.valueB, p.valueC, p.valueD) for p in ac_mat.shaderProperties]
    else:
        properties = [(name, value, (0, 0), (0, 0, 0), (0, 0, 0, 0)) for name, value in TRACK_DEFAULT_PROPERTIES]

    values = [
        ('NAME', material.name),
        ('SHADER', ac_mat.shaderName),
        ('ALPHABLEND', str(int(ac_mat.alphaBlendMode))),
        ('ALPHATEST', '1' if ac_mat.alphaTested else '0'),
        ('DEPTHMODE', str(int(ac_mat.depthMode))),
        ('VARCOUNT', str(len(properties))),
    ]
    for i, (name, a, b, c, d) in enumerate(properties):
        values += [
            (f'VAR_{i}_NAME', name),
            (f'VAR_{i}_FLOAT1', fmt(a)),
            (f'VAR_{i}_FLOAT2', fmt_vec(b)),
            (f'VAR_{i}_FLOAT3', fmt_vec(c)),
            (f'VAR_{i}_FLOAT4', fmt_vec(d)),
        ]

    textures = get_material_textures(material)
    values.append(('RESCOUNT', str(len(textures))))
    for i, (slot, texture) in enumerate(textures):
        values += [
            (f'RES_{i}_NAME', slot),
            (f'RES_{i}_SLOT', str(i)),
            (f'RES_{i}_TEXTURE', texture),
        ]
    return values


def node_flags(obj: bpy.types.Object) -> list[tuple[str, str]]:
    """Returns the mesh node render flags from the object's AC properties."""
    ac_obj = obj.assettoCorsa
    return [
        ('ACTIVE', '1'),
        ('PRIORITY', str(ac_obj.layer)),
        ('VISIBLE', '1' if ac_obj.visible else '0'),
        ('TRANSPARENT', '1' if ac_obj.transparent else '0'),
        ('CAST_SHADOWS', '1' if ac_obj.castShadows else '0'),
        ('LOD_IN', fmt(ac_obj.lodIn)),
        ('LOD_OUT', fmt(ac_obj.lodOut)),
        ('RENDERABLE', '1' if ac_obj.renderable else '0'),
    ]


def used_material_count(obj: bpy.types.Object) -> int:
    """Returns how many distinct materials the object's faces use (FBX merges slots sharing a material)."""
    if obj.type != 'MESH':
        return 1
    used = { poly.material_index for poly in obj.data.polygons }
    slots = obj.material_slots
    return max(1, len({ slots[i].material.name for i in used if i < len(slots) and slots[i].material }))


def is_exported(obj: bpy.types.Object) -> bool:
    return obj.type in EXPORTED_OBJECT_TYPES and not obj.name.startswith('__')


def get_materials(objects: list[bpy.types.Object]) -> list[bpy.types.Material]:
    """Returns the unique materials used by the exported objects, in scene order."""
    materials: dict[str, bpy.types.Material] = {}
    for obj in objects:
        if obj.type != 'MESH' or not is_exported(obj):
            continue
        for slot in obj.material_slots:
            if slot.material and not slot.material.name.startswith('__'):
                materials.setdefault(slot.material.name, slot.material)
    return list(materials.values())


def build_node_sections_steps(fbx_name: str, objects: list[bpy.types.Object]) -> Iterator[float]:
    """Returns the [model_FBX: ...] sections as (name, values), named the way ksEditor names FBX nodes."""
    exported = { obj.name for obj in objects if is_exported(obj) }
    sections = [(f'model_FBX: {fbx_name}', [('ACTIVE', '1'), ('PRIORITY', '0')])]

    def walk(obj: bpy.types.Object, parent_path: str) -> Iterator[None]:
        path = f'{parent_path}_{obj.name}'
        sections.append((f'model_FBX: {path}', [('ACTIVE', '1'), ('PRIORITY', str(obj.assettoCorsa.layer))]))
        if obj.type != 'EMPTY':
            mesh_path = f'{path}_{obj.name}'
            count = used_material_count(obj)
            if count == 1:
                sections.append((f'model_FBX: {mesh_path}', node_flags(obj)))
            else:
                for i in range(count):
                    sections.append((f'model_FBX: {mesh_path}_SUB{i}', node_flags(obj)))
        yield
        for child in sorted(obj.children, key=lambda c: c.name):
            if child.name in exported:
                yield from walk(child, path)

    roots = [obj for obj in objects if obj.name in exported and (not obj.parent or obj.parent.name not in exported)]
    done = 0
    for obj in sorted(roots, key=lambda o: o.name):
        for _ in walk(obj, fbx_name):
            done += 1
            yield done / len(exported)
    return sections


def read_existing(filepath: str) -> tuple[dict[str, list[tuple[str, str]]], dict[str, list[tuple[str, str]]]]:
    """Reads an existing fbx.ini into (materials by NAME, nodes by section name), keeping key order."""
    materials: dict[str, list[tuple[str, str]]] = {}
    nodes: dict[str, list[tuple[str, str]]] = {}
    if not os.path.exists(filepath):
        return materials, nodes

    for name, values in parse_ini(filepath).items():
        if name.startswith('model_FBX'):
            nodes[name] = list(values.items())
        elif name.startswith('MATERIAL_') and name != 'MATERIAL_LIST':
            materials[name] = list(values.items())

    by_name = { dict(values).get('NAME', key): values for key, values in materials.items() }
    return by_name, nodes


def write_fbx_ini_steps(
    filepath: str,
    objects: list[bpy.types.Object],
    keep_existing: bool = True
) -> Iterator[float]:
    """Writes the fbx.ini, yields the progress (0-1). Returns a summary message and warnings."""
    yield 0.0
    base = os.path.basename(filepath)
    fbx_name = base[:-4] if base.lower().endswith('.fbx.ini') else os.path.splitext(base)[0] + '.fbx'

    existing_materials, existing_nodes = read_existing(filepath) if keep_existing else ({}, {})
    materials = get_materials(objects)
    nodes = yield from build_node_sections_steps(fbx_name, objects)
    warnings: list[str] = []
    kept = 0

    lines = ['[HEADER]', 'VERSION=3', '', '[MATERIAL_LIST]', f'COUNT={len(materials)}', '']
    for i, material in enumerate(materials):
        values = existing_materials.get(material.name)
        if values:
            kept += 1
        else:
            values = build_material_section(material)
        lines.append(f'[MATERIAL_{i}]')
        lines += [f'{k}={v}' for k, v in values]
        lines.append('')

    for name, values in nodes:
        if name in existing_nodes:
            values = existing_nodes[name]
            kept += 1
        lines.append(f'[{name}]')
        lines += [f'{k}={v}' for k, v in values]
        lines.append('')

    with open(filepath, 'w', encoding='utf-8', newline='\r\n') as f:
        f.write('\n'.join(lines))

    texture_dir = os.path.join(os.path.dirname(filepath), 'texture')
    textures = {
        texture
        for material in materials
        for key, texture in (existing_materials.get(material.name) or build_material_section(material))
        if key.endswith('_TEXTURE')
    }
    for texture in sorted(textures):
        if not os.path.exists(os.path.join(texture_dir, texture)):
            warnings.append(f'{texture} not found in texture folder')

    msg = f'Wrote {filepath}\nMaterials: {len(materials)}\nNodes: {len(nodes)}'
    if keep_existing and kept:
        msg += f'\nKept existing values for {kept} section(s)'
    return msg, warnings
