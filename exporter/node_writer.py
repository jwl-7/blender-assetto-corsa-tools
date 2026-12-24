import os
import re
import bpy
import bmesh
from math import radians
from typing import Any, BinaryIO, Iterator
from mathutils import Matrix, Vector
from .exporter_utils import (
    compile_name_matches,
    convert_matrix,
    convert_vector3,
    get_active_material_texture_slot,
)
from .kn5_writer import KN5Writer
from .ksanim_writer import to_ac_name
from .material_writer import MaterialWriter
from ..utils.constants import ASSETTO_CORSA_OBJECTS


NODES: str = 'nodes'

NODE_CLASS: dict[str, int] = {
    'Node': 1,
    'Mesh': 2,
    'SkinnedMesh': 3,
}

# AC object meshes are built Y up / Z forward for ksEditor (FBX keeps local axes),
# this undoes that rotation so convert_matrix gives the same node orientation.
AC_OBJECT_MESH_TO_NODE: Matrix = Matrix.Rotation(radians(-90), 4, 'X')

# turns Blender's Z up space into AC's Y up space, bones keep their own axes and only their armature is turned
BLENDER_TO_AC: Matrix = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))

SKINNED_SHADER: str = 'ksSkinnedMesh'

MAX_BONE_WEIGHTS: int = 4

NODE_SETTINGS: tuple = (
    'lodIn',
    'lodOut',
    'layer',
    'castShadows',
    'visible',
    'transparent',
    'renderable',
)


class NodeWriter(KN5Writer):
    def __init__(
        self,
        file: BinaryIO,
        context: bpy.types.Context,
        settings: dict[str, Any],
        warnings: list[str],
        material_writer: MaterialWriter
    ):
        super().__init__(file)
        self.context: bpy.types.Context = context
        self.settings: dict[str, Any] = settings
        self.warnings: list[str] = warnings
        self.material_writer: MaterialWriter = material_writer
        self.node_settings: list['NodeSettings'] = []
        self.ac_objects: list[re.Pattern] = []
        self.skinned_armatures: set[str] = set()
        self._init_skinned_armatures()
        self._init_assetto_corsa_objects()
        self._init_node_settings()

    def _init_node_settings(self):
        self.node_settings = []
        if NODES in self.settings:
            for node_key in self.settings[NODES]:
                self.node_settings.append(NodeSettings(self.settings, node_key))

    def _init_assetto_corsa_objects(self):
        for obj_name in ASSETTO_CORSA_OBJECTS:
            self.ac_objects.append(re.compile(f'^{obj_name}$'))

    def _init_skinned_armatures(self):
        for obj in self.context.blend_data.objects:
            armature: bpy.types.Object | None = self._get_skin_armature(obj)
            if armature and not obj.name.startswith('__'):
                self.skinned_armatures.add(armature.name)

    @staticmethod
    def _get_skin_armature(obj: bpy.types.Object) -> bpy.types.Object | None:
        """Returns the armature that deforms a mesh, None for a rigid mesh."""
        if obj.type != 'MESH':
            return None
        armature: bpy.types.Object | None = obj.find_armature()
        if not armature or armature.name.startswith('__'):
            return None
        if not any(group.name in armature.data.bones for group in obj.vertex_groups):
            return None
        return armature

    def _is_ac_object(self, name: str) -> bool:
        for regex in self.ac_objects:
            if regex.match(name):
                return True
        return False

    def write_steps(self) -> Iterator[float]:
        """Writes all nodes, yields the progress (0-1) after every object."""
        objects: list[bpy.types.Object] = sorted(self.context.blend_data.objects, key=lambda k: len(k.children))
        total: int = sum(self._object_cost(obj) for obj in objects)
        done: int = 0
        self._write_base_node(None, 'BlenderFile')
        for root in objects:
            if root.parent:
                continue
            for obj in self._write_object(root):
                done += self._object_cost(obj)
                yield done / total

    @staticmethod
    def _object_cost(obj: bpy.types.Object) -> int:
        """Rough share of the export time, most of it goes into the face corners."""
        return 20 + (len(obj.data.loops) if obj.type == 'MESH' else 0)

    def _write_object(self, obj: bpy.types.Object) -> Iterator[bpy.types.Object]:
        """Writes an object and its children, yields every object once it is written."""
        if not obj.name.startswith('__'):
            if obj.type == 'MESH' and self._is_ac_object(obj.name):
                self._write_ac_mesh_node(obj)
            elif obj.type == 'MESH':
                if obj.children:
                    raise Exception(f"A mesh cannot contain children ('{obj.name}')")
                self._write_mesh_node(obj)
            elif obj.name in self.skinned_armatures:
                self._write_armature_node(obj)
            else:
                self._write_base_node(obj, obj.name)
            yield obj
            for child in obj.children:
                yield from self._write_object(child)

    def _any_child_is_mesh(self, obj: bpy.types.Object) -> bool:
        for child in obj.children:
            if child.type in ['MESH', 'CURVE'] or self._any_child_is_mesh(child):
                return True
        return False

    def _write_base_node(self, obj: bpy.types.Object | None, node_name: str):
        node_data: dict[str, Any] = {}
        matrix: Matrix | None = None
        num_children: int = 0
        if not obj:
            matrix = Matrix()
            for obj in self.context.blend_data.objects:
                if not obj.parent and not obj.name.startswith('__'):
                    num_children += 1
        else:
            if not self._is_ac_object(obj.name) and not self._any_child_is_mesh(obj):
                msg: str = f"Unknown logical object '{obj.name}' might prevent other objects from loading.{os.linesep}"
                msg += f"\tRename it to '__{obj.name}' if you do not want to export it."
                self.warnings.append(msg)
            matrix = convert_matrix(obj.matrix_local)
            if obj.parent and obj.parent.name in self.skinned_armatures:
                matrix = BLENDER_TO_AC.inverted() @ matrix
            for child in obj.children:
                if not child.name.startswith('__'):
                    num_children += 1

        node_data['name'] = node_name
        node_data['childCount'] = num_children
        node_data['active'] = True
        node_data['transform'] = matrix
        self._write_base_node_data(node_data)

    def _write_base_node_data(self, node_data: dict[str, Any]):
        self._write_node_class('Node')
        self.write_string(node_data['name'])
        self.write_uint(node_data['childCount'])
        self.write_bool(node_data['active'])
        self.write_matrix(node_data['transform'])

    def _write_armature_node(self, obj: bpy.types.Object):
        """Writes an armature that deforms a mesh and all its bones in the rest pose."""
        root_bones: list[bpy.types.Bone] = [bone for bone in obj.data.bones if not bone.parent]
        matrix: Matrix = BLENDER_TO_AC @ obj.matrix_local
        if obj.parent and obj.parent.name in self.skinned_armatures:
            matrix = obj.matrix_local
        node_data: dict[str, Any] = {}
        node_data['name'] = obj.name
        node_data['childCount'] = len(root_bones) + sum(1 for child in obj.children if not child.name.startswith('__'))
        node_data['active'] = True
        node_data['transform'] = matrix
        self._write_base_node_data(node_data)
        for bone in root_bones:
            self._write_bone_node(bone)

    def _write_bone_node(self, bone: bpy.types.Bone):
        """Writes a bone and its children as plain nodes, with the same axes as the ksanim export."""
        node_data: dict[str, Any] = {}
        node_data['name'] = to_ac_name(bone.name)
        node_data['childCount'] = len(bone.children)
        node_data['active'] = True
        node_data['transform'] = bone.matrix_local
        if bone.parent:
            node_data['transform'] = bone.parent.matrix_local.inverted() @ bone.matrix_local
        self._write_base_node_data(node_data)
        for child in bone.children:
            self._write_bone_node(child)

    def _write_ac_mesh_node(self, obj: bpy.types.Object):
        """Writes an AC object mesh (start, pit, timing, ...) as a plain node, AC only reads its transform."""
        node_data: dict[str, Any] = {}
        node_data['name'] = obj.name
        node_data['childCount'] = sum(1 for child in obj.children if not child.name.startswith('__'))
        node_data['active'] = True
        node_data['transform'] = convert_matrix(obj.matrix_local @ AC_OBJECT_MESH_TO_NODE)
        self._write_base_node_data(node_data)

    def _write_mesh_node(self, obj: bpy.types.Object):
        divided_meshes: list['Mesh'] = self._split_object_by_materials(obj)
        divided_meshes = self._split_meshes_for_vertex_limit(divided_meshes)
        if obj.parent or len(divided_meshes) > 1:
            node_data: dict[str, Any] = {}
            node_data['name'] = obj.name
            node_data['childCount'] = len(divided_meshes)
            node_data['active'] = True
            transform_matrix: Matrix = Matrix()
            if obj.parent and obj.parent.name in self.skinned_armatures:
                transform_matrix = (BLENDER_TO_AC @ obj.parent.matrix_world).inverted()
            elif obj.parent:
                transform_matrix = convert_matrix(obj.parent.matrix_world.inverted())
            node_data['transform'] = transform_matrix
            self._write_base_node_data(node_data)
        node_properties: 'NodeExportData' = NodeExportData(obj)
        for node_setting in self.node_settings:
            node_setting.apply_settings_to_node(node_properties)
        bones: list[tuple[str, Matrix]] = self._get_bind_matrices(obj)
        if bones:
            self._check_skinned_materials(obj, divided_meshes)
        for mesh in divided_meshes:
            self._write_mesh(obj, mesh, node_properties, bones)

    def _get_bind_matrices(self, obj: bpy.types.Object) -> list[tuple[str, Matrix]]:
        """Returns the name and the inverse rest matrix of every bone, empty for a rigid mesh."""
        armature: bpy.types.Object | None = self._get_skin_armature(obj)
        if not armature:
            return []
        matrix: Matrix = BLENDER_TO_AC @ armature.matrix_world
        return [(to_ac_name(bone.name), (matrix @ bone.matrix_local).inverted()) for bone in armature.data.bones]

    def _get_skin(self, obj: bpy.types.Object, mesh: bpy.types.Mesh) -> list[tuple]:
        """Returns the weights and bone indices of every vertex, empty for a rigid mesh."""
        armature: bpy.types.Object | None = self._get_skin_armature(obj)
        if not armature:
            return []
        bone_positions: dict[str, int] = {bone.name: i for i, bone in enumerate(armature.data.bones)}
        group_bones: dict[int, int] = {
            group.index: bone_positions[group.name] for group in obj.vertex_groups if group.name in bone_positions
        }
        skin: list[tuple] = []
        unweighted: int = 0
        for vertex in mesh.vertices:
            weights: list[tuple[float, int]] = sorted(
                ((g.weight, group_bones[g.group]) for g in vertex.groups if g.group in group_bones and g.weight > 0),
                key=lambda k: -k[0]
            )[:MAX_BONE_WEIGHTS]
            if not weights:
                unweighted += 1
                weights = [(1.0, 0)]
            total: float = sum(weight for weight, _bone in weights)
            unused: int = MAX_BONE_WEIGHTS - len(weights)
            skin.append((
                *(weight / total for weight, _bone in weights), *(0.0,) * unused,
                *(float(bone) for _weight, bone in weights), *(-1.0,) * unused
            ))
        if unweighted:
            self.warnings.append(f"{unweighted} vertices of '{obj.name}' have no bone weights, they follow the first bone")
        return skin

    def _check_skinned_materials(self, obj: bpy.types.Object, meshes: list['Mesh']):
        """Warns about materials that can't draw a mesh with bones."""
        for name, position in self.material_writer.material_positions.items():
            shader: str = self.material_writer.available_materials[name].shaderName
            if shader != SKINNED_SHADER and any(mesh.material_id == position for mesh in meshes):
                self.warnings.append(f"'{obj.name}' has bones, material '{name}' needs {SKINNED_SHADER} (now {shader})")

    def _write_node_class(self, node_class: str):
        self.write_uint(NODE_CLASS[node_class])

    def _write_mesh(
        self,
        obj: bpy.types.Object,
        mesh: 'Mesh',
        node_properties: 'NodeExportData',
        bones: list[tuple[str, Matrix]]
    ):
        self._write_node_class('SkinnedMesh' if bones else 'Mesh')
        self.write_string(obj.name)
        self.write_uint(0)
        is_active: bool = True
        self.write_bool(is_active)
        self.write_bool(node_properties.castShadows)
        self.write_bool(node_properties.visible)
        self.write_bool(node_properties.transparent)
        if bones:
            self.write_uint(len(bones))
            for bone_name, bind_matrix in bones:
                self.write_string(bone_name)
                self.write_matrix(bind_matrix)
        if len(mesh.vertices) > 2**16:
            raise Exception(f"Only {2**16} vertices per mesh allowed. ('{obj.name}')")
        self.write_uint(len(mesh.vertices))
        for vertex in mesh.vertices:
            self.write_vector3(vertex.co)
            self.write_vector3(vertex.normal)
            self.write_vector2(vertex.uv)
            self.write_vector3(vertex.tangent)
            if bones:
                self.write_list(vertex.skin)
        self.write_uint(len(mesh.indices))
        for i in mesh.indices:
            self.write_ushort(i)
        if mesh.material_id is None:
            self.warnings.append(f"No material to mesh '{obj.name}' assigned")
            self.write_uint(0)
        else:
            self.write_uint(mesh.material_id)
        self.write_uint(node_properties.layer)
        self.write_float(node_properties.lodIn)
        self.write_float(node_properties.lodOut)
        if bones:
            return
        self._write_bounding_sphere(mesh.vertices)
        self.write_bool(node_properties.renderable)

    def _write_bounding_sphere(self, vertices: list['UvVertex']):
        if not vertices:
            self.write_vector3((0, 0, 0))
            self.write_float(0)
            return

        min_v: list[float] = [min(v.co[i] for v in vertices) for i in range(3)]
        max_v: list[float] = [max(v.co[i] for v in vertices) for i in range(3)]

        center: list[float] = [
            (min_v[0] + max_v[0]) / 2,
            (min_v[1] + max_v[1]) / 2,
            (min_v[2] + max_v[2]) / 2
        ]

        max_dist_sq: float = 0
        for v in vertices:
            dist_sq: float = sum((v.co[i] - center[i])**2 for i in range(3))
            if dist_sq > max_dist_sq:
                max_dist_sq = dist_sq

        radius: float = max_dist_sq**0.5

        self.write_vector3(center)
        self.write_float(radius)

    def _split_object_by_materials(self, obj: bpy.types.Object) -> list['Mesh']:
        meshes: list['Mesh'] = []
        mesh_copy: bpy.types.Mesh = obj.to_mesh()

        bm: bmesh.types.BMesh = bmesh.new()
        bm.from_mesh(mesh_copy)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.to_mesh(mesh_copy)
        bm.free()

        try:
            mesh_copy.calc_loop_triangles()
            # tangents need a UV map, meshes without one get generated UVs and any tangent along the surface
            has_uvs: bool = len(mesh_copy.uv_layers) > 0
            if has_uvs:
                mesh_copy.calc_tangents()
            mesh_vertices: list[bpy.types.MeshVertex] = mesh_copy.vertices[:]
            mesh_loops: list[bpy.types.MeshLoop] = mesh_copy.loops[:]
            mesh_triangles: list[bpy.types.MeshLoopTriangle] = mesh_copy.loop_triangles[:]
            uv_layer: bpy.types.MeshUVLoopLayer | None = mesh_copy.uv_layers.active
            skin: list[tuple] = self._get_skin(obj, mesh_copy)
            matrix: Matrix = obj.matrix_world
            # vertices are written in world space, so normals and tangents need the object's rotation too
            rotation: Matrix = matrix.to_3x3()
            normal_matrix: Matrix = rotation.inverted_safe().transposed()

            if not mesh_copy.materials:
                raise Exception(f"Object '{obj.name}' has no material assigned")

            used_materials: set[int] = set([triangle.material_index for triangle in mesh_triangles])
            for material_index in used_materials:
                if not mesh_copy.materials[material_index]:
                    raise Exception(f"Material slot {material_index} for object '{obj.name}' has no material assigned")
                material_name: str = mesh_copy.materials[material_index].name
                if material_name.startswith('__'):
                    raise Exception(f"Material '{material_name}' is ignored but is used by object '{obj.name}'")

                vertices: dict['UvVertex', int] = {}
                indices: list[int] = []
                for triangle in mesh_triangles:
                    if material_index != triangle.material_index:
                        continue
                    face_indices: list[int] = []
                    for loop_index in triangle.loops:
                        loop: bpy.types.MeshLoop = mesh_loops[loop_index]
                        local_position: Vector = matrix @ mesh_vertices[loop.vertex_index].co
                        converted_position: Vector = convert_vector3(local_position)
                        converted_normal: Vector = convert_vector3((normal_matrix @ loop.normal).normalized())
                        converted_tangent: Vector = convert_vector3((
                            rotation @ (loop.tangent if has_uvs else loop.normal.orthogonal())).normalized())

                        uv: tuple = (0, 0)
                        if uv_layer:
                            uv = uv_layer.data[loop_index].uv
                            uv = (uv[0], -uv[1])
                        else:
                            uv = self._calculate_uvs(obj, mesh_copy, material_index, local_position)

                        vertex: 'UvVertex' = UvVertex(converted_position, converted_normal, uv, converted_tangent)
                        if skin:
                            vertex.skin = skin[loop.vertex_index]
                        if vertex not in vertices:
                            new_index: int = len(vertices)
                            vertices[vertex] = new_index
                        face_indices.append(vertices[vertex])
                    indices.extend((face_indices[1], face_indices[2], face_indices[0]))
                vertices_list: list['UvVertex'] = [v for v, index in sorted(vertices.items(), key=lambda k: k[1])]
                material_id: int = self.material_writer.material_positions[material_name]
                meshes.append(Mesh(material_id, vertices_list, indices))
        finally:
            obj.to_mesh_clear()
        return meshes

    def _split_meshes_for_vertex_limit(self, divided_meshes: list['Mesh']) -> list['Mesh']:
        new_meshes: list['Mesh'] = []
        limit: int = 2**16
        for mesh in divided_meshes:
            if len(mesh.vertices) > limit:
                start_index: int = 0
                while start_index < len(mesh.indices):
                    vertex_index_mapping: dict[int, int] = {}
                    new_indices: list[int] = []
                    for i in range(start_index, len(mesh.indices), 3):
                        start_index += 3
                        face: list[int] = mesh.indices[i:i+3]
                        for face_index in face:
                            if face_index not in vertex_index_mapping:
                                new_index: int = len(vertex_index_mapping)
                                vertex_index_mapping[face_index] = new_index
                            new_indices.append(vertex_index_mapping[face_index])
                        if len(vertex_index_mapping) >= limit - 3:
                            break
                    verts: list['UvVertex'] = [mesh.vertices[v] for v, index in sorted(vertex_index_mapping.items(), key=lambda k: k[1])]
                    new_meshes.append(Mesh(mesh.material_id, verts, new_indices))
            else:
                new_meshes.append(mesh)
        return new_meshes

    def _calculate_uvs(
        self,
        obj: bpy.types.Object,
        mesh: bpy.types.Mesh,
        material_id: int,
        co: Vector
    ) -> tuple:
        size: Vector = obj.dimensions
        x: float = co[0] / (size[0] or 1.0)
        y: float = co[1] / (size[1] or 1.0)
        mat: bpy.types.Material = mesh.materials[material_id]
        texture_node: bpy.types.ShaderNodeTexImage | None = get_active_material_texture_slot(mat)
        if texture_node:
            x *= texture_node.texture_mapping.scale[0]
            y *= texture_node.texture_mapping.scale[1]
            x += texture_node.texture_mapping.translation[0]
            y += texture_node.texture_mapping.translation[1]
        return (x, y)


class NodeExportData:
    def __init__(self, node: bpy.types.Object):
        ac_node: bpy.types.Object = node.assettoCorsa
        self.name: str = node.name
        self.lodIn: float = ac_node.lodIn
        self.lodOut: float = ac_node.lodOut
        self.layer: int = ac_node.layer
        self.castShadows: bool = ac_node.castShadows
        self.visible: bool = ac_node.visible
        self.transparent: bool = ac_node.transparent
        self.renderable: bool = ac_node.renderable


class NodeSettings:
    def __init__(
        self,
        settings: dict[str, Any],
        node_settings_key: str
    ):
        self.data: dict[str, Any] = settings[NODES][node_settings_key]
        self.name_matches: list[re.Pattern] = compile_name_matches(node_settings_key)

    def apply_settings_to_node(self, node: NodeExportData):
        if not any(regex.match(node.name) for regex in self.name_matches):
            return
        for setting in NODE_SETTINGS:
            if self.data.get(setting) is not None:
                setattr(node, setting, self.data[setting])


class UvVertex:
    def __init__(self, co: Vector, normal: Vector, uv: tuple, tangent: Vector):
        self.co: Vector = co
        self.normal: Vector = normal
        self.uv: tuple = uv
        self.tangent: Vector = tangent
        # weights and bone indices of a skinned mesh
        self.skin: tuple = ()
        self.hash: int | None = None

    def __hash__(self) -> int:
        if not self.hash:
            self.hash = hash(
                hash(self.co[0]) ^
                hash(self.co[1]) ^
                hash(self.co[2]) ^
                hash(self.normal[0]) ^
                hash(self.normal[1]) ^
                hash(self.normal[2]) ^
                hash(self.uv[0]) ^
                hash(self.uv[1]) ^
                hash(self.tangent[0]) ^
                hash(self.tangent[1]) ^
                hash(self.tangent[2])
            )
        return self.hash

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, UvVertex):
            return False
        if self.co[0] != other.co[0] or self.co[1] != other.co[1] or self.co[2] != other.co[2]:
            return False
        if self.normal[0] != other.normal[0] or self.normal[1] != other.normal[1] or self.normal[2] != other.normal[2]:
            return False
        if self.uv[0] != other.uv[0] or self.uv[1] != other.uv[1]:
            return False
        if (self.tangent[0] != other.tangent[0]
                or self.tangent[1] != other.tangent[1]
                or self.tangent[2] != other.tangent[2]):
            return False
        return self.skin == other.skin


class Mesh:
    def __init__(
        self,
        material_id: int,
        vertices: list[UvVertex],
        indices: list[int]
    ):
        self.material_id: int = material_id
        self.vertices: list[UvVertex] = vertices
        self.indices: list[int] = indices