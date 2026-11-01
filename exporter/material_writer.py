import os
import re
import bpy
from typing import Any, BinaryIO
from .exporter_utils import compile_name_matches, get_texture_nodes
from .kn5_writer import KN5Writer


MATERIAL_BLEND_MODE: dict[str, int] = {
    'Opaque': 0,
    'AlphaBlend': 1,
    'AlphaToCoverage': 2,
}

MATERIAL_DEPTH_MODE: dict[str, int] = {
    'DepthNormal': 0,
    'DepthNoWrite': 1,
    'DepthOff': 2,
}

AC_TEXTURE_SLOT_ID: dict[str, int] = {
    'txDiffuse': 0,
    'txNormal': 1,
    'txMaps': 2,
    'txDetail': 3,
    'txDetailNM': 4,
    'txEmissive': 5,
    'txEnvironment': 6,
}

MATERIALS: str = 'materials'
PROPERTIES: str = 'properties'
TEXTURES: str = 'textures'


class MaterialWriter(KN5Writer):
    def __init__(
        self,
        file: BinaryIO,
        context: bpy.types.Context,
        settings: dict[str, Any],
        warnings: list[str]
    ):
        super().__init__(file)

        self.available_materials: dict[str, MaterialExportData] = {}
        self.material_positions: dict[str, int] = {}
        self.material_settings: list[MaterialSettings] = []
        self.context: bpy.types.Context = context
        self.settings: dict[str, Any] = settings
        self.warnings: list[str] = warnings
        self._fill_available_materials()

    def write(self):
        """Writes all materials to the binary file."""
        self.write_int(len(self.available_materials))
        for material_name, _position in sorted(self.material_positions.items(), key=lambda k: k[1]):
            material = self.available_materials[material_name]
            self._write_material(material)

    def _write_material(self, material: 'MaterialExportData'):
        """Binary write for a single material."""
        self.write_string(material.name)
        self.write_string(material.shaderName)
        self.write_byte(material.alphaBlendMode)
        self.write_bool(material.alphaTested)
        self.write_int(material.depthMode)
        self.write_uint(len(material.shaderProperties))
        for property_name in material.shaderProperties:
            self._write_material_property(material.shaderProperties[property_name])
        self.write_uint(len(material.texture_mapping))
        fallback_slot: int = len(AC_TEXTURE_SLOT_ID)
        for mapping_name in material.texture_mapping:
            slot_id: int = AC_TEXTURE_SLOT_ID.get(mapping_name, fallback_slot)
            if mapping_name not in AC_TEXTURE_SLOT_ID:
                fallback_slot += 1
            self.write_string(mapping_name)
            self.write_uint(slot_id)
            self.write_string(material.texture_mapping[mapping_name])

    def _write_material_property(self, prop: 'ShaderProperty'):
        """Writes a shader property to binary."""
        self.write_string(prop.name)
        self.write_float(prop.valueA)
        self.write_vector2(prop.valueB)
        self.write_vector3(prop.valueC)
        self.write_vector4(prop.valueD)

    def _fill_available_materials(self):
        """Builds the dictionary of materials to be exported."""
        self.available_materials = {}
        self.material_positions = {}
        self.material_settings = []
        if MATERIALS in self.settings:
            for material_key in self.settings[MATERIALS]:
                self.material_settings.append(MaterialSettings(self.settings, self.warnings, material_key))
        position: int = 0
        for material in self.context.blend_data.materials:
            if material.users == 0:
                self.warnings.append(f"Ignoring unused material '{material.name}'")
            elif not material.name.startswith('__'):
                material_properties = MaterialExportData(material)
                for setting in self.material_settings:
                    setting.apply_settings_to_material(material_properties)
                if not material_properties.texture_mapping:
                    warning_message: str = f"No active texture for material '{material.name}' found.{os.linesep}"
                    warning_message += '\tUsing default UV scaling for objects without UV maps.'
                    self.warnings.append(warning_message)
                self.available_materials[material.name] = material_properties
                self.material_positions[material.name] = position
                position += 1


class ShaderProperty:
    def __init__(self, name: str):
        self.name: str = name
        self.valueA: float = 0.0
        self.valueB: tuple[float, float] = (0.0, 0.0)
        self.valueC: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self.valueD: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)

    def fill(self, prop: 'ShaderPropertyItem'):
        """Fills property values from a Blender property group."""
        self.valueA = prop.valueA
        self.valueB = prop.valueB
        self.valueC = prop.valueC
        self.valueD = prop.valueD


class MaterialExportData:
    def __init__(self, material: bpy.types.Material):
        self.name: str = material.name
        ac_mat = material.assettoCorsa
        self.shaderName: str = ac_mat.shaderName
        self.alphaBlendMode: int = int(ac_mat.alphaBlendMode)
        self.alphaTested: bool = ac_mat.alphaTested
        self.depthMode: int = int(ac_mat.depthMode)
        self.shaderProperties: dict[str, ShaderProperty] = self.copy_shader_properties(material)
        self.texture_mapping: dict[str, str] = self._generate_texture_mapping(material)

    def copy_shader_properties(self, material: bpy.types.Material) -> dict[str, ShaderProperty]:
        """Copies shader properties from Blender to internal storage."""
        ac_mat = material.assettoCorsa
        properties: dict[str, ShaderProperty] = {}
        for shader_property in ac_mat.shaderProperties:
            new_property = ShaderProperty(shader_property.name)
            new_property.fill(shader_property)
            properties[shader_property.name] = new_property

        if not properties and ac_mat.shaderName == 'ksPerPixel':
            new_property = ShaderProperty('ksDiffuse')
            new_property.valueA = 0.4
            properties[new_property.name] = new_property
            new_property = ShaderProperty('ksAmbient')
            new_property.valueA = 0.4
            properties[new_property.name] = new_property
        return properties

    def _generate_texture_mapping(self, material: bpy.types.Material) -> dict[str, str]:
        """Maps shader input names to image names."""
        mapping: dict[str, str] = {}
        texture_nodes = get_texture_nodes(material)
        for texture_node in texture_nodes:
            if not texture_node.image:
                continue
            if texture_node.image.name.startswith('__'):
                continue
            shader_input: str = texture_node.assettoCorsa.shaderInputName
            if not shader_input or not shader_input.strip():
                continue
            mapping[shader_input] = texture_node.image.name
        return mapping


class MaterialSettings:
    def __init__(
        self,
        settings: dict[str, Any],
        warnings: list[str],
        material_settings_key: str
    ):
        self.data: dict[str, Any] = settings[MATERIALS][material_settings_key]
        self.warnings: list[str] = warnings
        self.name_matches: list[re.Pattern] = compile_name_matches(material_settings_key)

    def apply_settings_to_material(self, material: MaterialExportData):
        """Applies fbx.ini settings to a material, empty and zero values keep the Blender value."""
        if not any(regex.match(material.name) for regex in self.name_matches):
            return
        data: dict[str, Any] = self.data

        if data.get('shaderName'):
            material.shaderName = data['shaderName']
        if MATERIAL_BLEND_MODE.get(data.get('alphaBlendMode')):
            material.alphaBlendMode = MATERIAL_BLEND_MODE[data['alphaBlendMode']]
        if data.get('alphaTested'):
            material.alphaTested = data['alphaTested']
        if MATERIAL_DEPTH_MODE.get(data.get('depthMode')):
            material.depthMode = MATERIAL_DEPTH_MODE[data['depthMode']]

        properties: dict[str, Any] = data.get(PROPERTIES, {})
        if properties:
            material.shaderProperties.clear()
        for property_name, values in properties.items():
            shader_property = ShaderProperty(property_name)
            material.shaderProperties[property_name] = shader_property
            for value_name in ('valueA', 'valueB', 'valueC', 'valueD'):
                if values.get(value_name):
                    setattr(shader_property, value_name, values[value_name])

        textures: dict[str, Any] = data.get(TEXTURES, {})
        if textures:
            material.texture_mapping.clear()
        for mapping_name, texture in textures.items():
            texture_name: str = texture['textureName']
            if not texture_name:
                msg: str = f"Ignoring texture mapping '{texture_name}' for material '{material.name}' without texture name"
                self.warnings.append(msg)
            else:
                material.texture_mapping[mapping_name] = texture_name
