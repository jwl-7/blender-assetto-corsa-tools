"""Character, Mixamo, and Export tools for Assetto Corsa."""

import bpy
from bpy.props import StringProperty
from bpy_extras.io_utils import ImportHelper
from . import armature_rotator, ini_fixer, texture_reporter


class ArmatureRotator(bpy.types.Operator):
    """Add 90° rotation to armature while keeping same orientation."""
    bl_idname = 'character.rotate_armature'
    bl_label = 'Add 90° rotation to armature'

    def execute(self, context: bpy.types.Context) -> set:
        success, msg = armature_rotator.add_armature_rotation(context)
        bpy.ops.ac.report_message(
            'INVOKE_DEFAULT',
            is_error=not success,
            title='Armature Rotation',
            message=msg
        )
        return { 'FINISHED' } if success else { 'CANCELLED' }


class ObjectRotator(bpy.types.Operator):
    """Add 90° rotation to all selected objects while keeping same orientation."""
    bl_idname = 'character.rotate_objects'
    bl_label = 'Add 90° rotation to selected objects'
    bl_options = { 'REGISTER', 'UNDO' }

    def execute(self, context: bpy.types.Context) -> set:
        success, msg = armature_rotator.add_object_rotation(context)
        bpy.ops.ac.report_message(
            'INVOKE_DEFAULT',
            is_error=not success,
            title='Object Rotation',
            message=msg
        )
        return { 'FINISHED' } if success else { 'CANCELLED' }


class CharacterProcessFBXINI(bpy.types.Operator, ImportHelper):
    """Set texture properties in a KsEditor FBX INI persistence file."""
    bl_idname = 'character.fbx_ini'
    bl_label = 'Configure Persistence File (fbx.ini)'
    filename_ext = '.ini'
    filter_glob: StringProperty(default='*.ini', options={ 'HIDDEN' })

    def execute(self, context: bpy.types.Context) -> set:
        success, msg = ini_fixer.fix_ini(self.filepath)
        bpy.ops.ac.report_message(
            'INVOKE_DEFAULT',
            is_error=not success,
            title='Set Texture Properties',
            message=msg
        )
        return { 'FINISHED' } if success else { 'CANCELLED' }


class TextureReportOperator(bpy.types.Operator):
    """Print a mesh -> material -> texture report to the system console."""
    bl_idname = 'character.texture_report'
    bl_label = 'Print Texture Report'

    def execute(self, context: bpy.types.Context) -> set:
        report = texture_reporter.build_report()
        print('\n' + '=' * 60)
        print('  MESH -> MATERIAL -> TEXTURE REPORT')
        print('=' * 60)
        print(report)
        bpy.ops.ac.report_message(
            'INVOKE_DEFAULT',
            is_error=False,
            title='Texture Report',
            message=report
        )
        return { 'FINISHED' }


REGISTER_CLASSES: tuple = (
    ArmatureRotator,
    ObjectRotator,
    CharacterProcessFBXINI,
    TextureReportOperator
)


def register():
    for cls in REGISTER_CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(REGISTER_CLASSES):
        bpy.utils.unregister_class(cls)
