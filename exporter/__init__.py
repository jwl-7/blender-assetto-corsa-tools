import os
import bpy
from typing import Any, BinaryIO, Iterator
from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy_extras.io_utils import ExportHelper
from .exporter_utils import open_for_export, read_settings
from .kn5_writer import KN5Writer
from .texture_writer import TextureWriter
from .material_writer import MaterialWriter
from .node_writer import NodeWriter
from .ksanim_writer import KSAnimWriter, KNHWriter
from ..utils.constants import KN5_HEADER_BYTES
from ..utils import register_recursive, unregister_recursive
from ..utils.progress import run_with_progress, scale_steps


class KN5FileWriter(KN5Writer):
    def __init__(
        self,
        file: BinaryIO,
        context: bpy.types.Context,
        settings: dict[str, Any],
        filepath: str,
        warnings: list[str]
    ):
        super().__init__(file)
        self.context: bpy.types.Context = context
        self.settings: dict[str, Any] = settings
        self.warnings: list[str] = warnings
        self.filepath: str = filepath
        self.file_version: int = 5

    def write_steps(self) -> Iterator[float]:
        """Writes the file, yields the progress (0-1)."""
        self.file.write(KN5_HEADER_BYTES)
        self.write_uint(self.file_version)
        texture_writer: TextureWriter = TextureWriter(
            self.file,
            self.context,
            self.settings,
            self.filepath,
            self.warnings
        )
        yield from scale_steps(texture_writer.write_steps(), 0.0, 0.05)

        material_writer: MaterialWriter = MaterialWriter(
            self.file,
            self.context,
            self.settings,
            self.warnings
        )
        material_writer.write()

        node_writer: NodeWriter = NodeWriter(
            self.file,
            self.context,
            self.settings,
            self.warnings,
            material_writer
        )
        yield from scale_steps(node_writer.write_steps(), 0.05, 1.0)


def export_kn5_steps(context: bpy.types.Context, filepath: str) -> Iterator[float]:
    """Exports the scene to a KN5 file, returns the warnings."""
    warnings: list[str] = []
    yield 0.0
    with open_for_export(filepath) as f:
        settings: dict[str, Any] = read_settings(filepath)
        yield from KN5FileWriter(f, context, settings, filepath, warnings).write_steps()
    return warnings


def export_ksanim_steps(
    context: bpy.types.Context,
    filepath: str,
    selection_type: str,
    reverse_animation: bool,
    export_base_pos: bool,
    fix_bone_rotation: bool
) -> Iterator[float]:
    """Exports the animation (or only the base pose) to a file, returns the warnings."""
    warnings: list[str] = []
    yield 0.0
    with open_for_export(filepath) as f:
        if export_base_pos:
            KNHWriter(f, context, filepath, selection_type, fix_bone_rotation, warnings).write()
        else:
            yield from KSAnimWriter(
                f, context, filepath, selection_type, reverse_animation, fix_bone_rotation, warnings
            ).write_steps()
    return warnings


def report_success(warnings: list[str]):
    bpy.ops.ac.report_message(
        'INVOKE_DEFAULT',
        is_error=False,
        title='Exported successfully',
        message=os.linesep.join(warnings) if warnings else 'Export completed successfully.'
    )


def report_failure(error: str):
    bpy.ops.ac.report_message('INVOKE_DEFAULT', is_error=True, title='Export failed', message=error)


class ExportKN5(bpy.types.Operator, ExportHelper):
    """Export to Assetto Corsa 3D object format (.kn5)"""
    bl_idname = 'exporter.kn5'
    bl_label = 'Export KN5'
    filename_ext = '.kn5'

    def execute(self, context: bpy.types.Context) -> set:
        run_with_progress(
            context,
            f'Exporting {os.path.basename(self.filepath)}',
            export_kn5_steps(context, self.filepath),
            report_success,
            report_failure
        )
        return { 'FINISHED' }


class ExportKSAnim(bpy.types.Operator, ExportHelper):
    """Export selection to Assetto Corsa animation format (.ksanim)"""
    bl_idname = 'exporter.ksanim'
    bl_label = 'Export KSANIM'
    filename_ext = '.ksanim'
    filter_glob: StringProperty(default='*.ksanim;*.knh', options={ 'HIDDEN' })

    selection_type: EnumProperty(
        items=(
            ('use_all', 'All Objects', 'Export all visible objects'),
            ('use_selection', 'Selected Objects', 'Export selected objects'),
            ('use_pose_bones', 'Selected Bones', 'Export selected bones'),
        ),
        name='Use',
        default='use_all'
    )
    reverse_animation: BoolProperty(name='Reverse Animation', default=False)
    export_base_pos: BoolProperty(name='Export driver_base_pos.knh', default=False)
    fix_bone_rotation: BoolProperty(name='Fix bone rotation', default=True)

    def draw(self, context: bpy.types.Context):
        layout: bpy.types.UILayout = self.layout
        layout.prop(self, 'selection_type')
        layout.prop(self, 'reverse_animation')
        layout.prop(self, 'export_base_pos')
        layout.prop(self, 'fix_bone_rotation')

    def execute(self, context: bpy.types.Context) -> set:
        run_with_progress(
            context,
            f'Exporting {os.path.basename(self.filepath)}',
            export_ksanim_steps(
                context,
                self.filepath,
                self.selection_type,
                self.reverse_animation,
                self.export_base_pos,
                self.fix_bone_rotation
            ),
            report_success,
            report_failure
        )
        return { 'FINISHED' }


def menu_func(self, context: bpy.types.Context):
    """Adds Assetto Corsa options to the File > Export menu."""
    self.layout.operator(ExportKN5.bl_idname, text='Assetto Corsa 3D (.kn5)')
    self.layout.operator(ExportKSAnim.bl_idname, text='Assetto Corsa Animation (.ksanim)')


REGISTER_CLASSES: tuple = (
    ExportKN5,
    ExportKSAnim
)


def register():
    register_recursive(REGISTER_CLASSES)
    bpy.types.TOPBAR_MT_file_export.append(menu_func)


def unregister():
    bpy.types.TOPBAR_MT_file_export.remove(menu_func)
    unregister_recursive(REGISTER_CLASSES)
