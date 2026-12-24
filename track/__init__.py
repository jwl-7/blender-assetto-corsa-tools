"""Track tools for Assetto Corsa: AC objects and FBX export for ksEditor."""

import os
import bpy
from bpy.props import BoolProperty, FloatProperty, PointerProperty, StringProperty
from bpy_extras.io_utils import ExportHelper
from typing import Iterator
from . import ac_objects, fbx_exporter, texture_converter
from ..exporter import fbxini_writer
from ..utils import register_recursive, unregister_recursive
from ..utils.progress import run_with_progress, scale_steps

ADDON_PACKAGE = __package__.rpartition('.')[0]


class TrackPreferences(bpy.types.AddonPreferences):
    bl_idname = ADDON_PACKAGE

    nvtt_path: StringProperty(
        name='nvtt_export.exe',
        description='NVIDIA Texture Tools Exporter command line tool, used to convert textures to DDS',
        default=texture_converter.DEFAULT_NVTT_PATH,
        subtype='FILE_PATH')

    def draw(self, context: bpy.types.Context):
        self.layout.prop(self, 'nvtt_path')


class TrackProperties(bpy.types.PropertyGroup):
    grid_spacing: FloatProperty(
        name='Grid Spacing',
        description='Distance behind the previous grid slot / pit box',
        default=4.0,
        min=0.0,
        unit='LENGTH')
    grid_offset: FloatProperty(
        name='Grid Offset',
        description='Sideways offset between staggered grid slots',
        default=4.0,
        min=0.0,
        unit='LENGTH')
    grid_align_right: BoolProperty(
        name='Stagger Right',
        description='Stagger grid slots to the right instead of the left',
        default=False)
    pit_spacing: FloatProperty(
        name='Pit Spacing',
        description='Distance between pit boxes',
        default=8.0,
        min=0.0,
        unit='LENGTH')
    timing_width: FloatProperty(
        name='Gate Width',
        description='Distance between the left and right timing objects',
        default=12.0,
        min=0.0,
        unit='LENGTH')


def report(title: str, message: str, is_error: bool = False):
    bpy.ops.ac.report_message('INVOKE_DEFAULT', is_error=is_error, title=title, message=message)


class CreateStart(bpy.types.Operator):
    """Add the next AC_START_<n>. The first one goes at the 3D cursor, the rest stagger behind it"""
    bl_idname = 'track.create_start'
    bl_label = 'Add Start Position'
    bl_options = { 'REGISTER', 'UNDO' }

    def execute(self, context: bpy.types.Context) -> set:
        props: TrackProperties = context.scene.ac_track
        msg = ac_objects.create_start(context, props.grid_spacing, props.grid_offset, props.grid_align_right)
        self.report({ 'INFO' }, msg)
        return { 'FINISHED' }


class CreatePit(bpy.types.Operator):
    """Add the next AC_PIT_<n>. The first one goes at the 3D cursor, the rest line up behind it"""
    bl_idname = 'track.create_pit'
    bl_label = 'Add Pit Position'
    bl_options = { 'REGISTER', 'UNDO' }

    def execute(self, context: bpy.types.Context) -> set:
        msg = ac_objects.create_pit(context, context.scene.ac_track.pit_spacing)
        self.report({ 'INFO' }, msg)
        return { 'FINISHED' }


class CreateHotlap(bpy.types.Operator):
    """Add AC_HOTLAP_START_0 at the 3D cursor"""
    bl_idname = 'track.create_hotlap'
    bl_label = 'Add Hotlap Start'
    bl_options = { 'REGISTER', 'UNDO' }

    def execute(self, context: bpy.types.Context) -> set:
        msg = ac_objects.create_hotlap(context)
        self.report({ 'INFO' }, msg)
        return { 'FINISHED' }


class CreateTiming(bpy.types.Operator):
    """Add the next AC_TIME_<n>_L / _R pair centered on the 3D cursor"""
    bl_idname = 'track.create_timing'
    bl_label = 'Add Timing Gate'
    bl_options = { 'REGISTER', 'UNDO' }

    def execute(self, context: bpy.types.Context) -> set:
        msg = ac_objects.create_timing(context, context.scene.ac_track.timing_width)
        self.report({ 'INFO' }, msg)
        return { 'FINISHED' }


def export_track_steps(
    context: bpy.types.Context,
    filepath: str,
    objects: list[bpy.types.Object],
    use_selection: bool,
    write_fbx_ini: bool
) -> Iterator[float]:
    """Exports the FBX and its fbx.ini, returns the report message."""
    warnings = ac_objects.validate(objects)
    ini_msg = ''
    yield from scale_steps(fbx_exporter.export_fbx_steps(context, filepath, use_selection), 0.0, 0.95)
    if write_fbx_ini:
        ini_msg, ini_warnings = yield from scale_steps(
            fbxini_writer.write_fbx_ini_steps(filepath + '.ini', objects), 0.95, 1.0)
        warnings += ini_warnings

    lines = [f'Exported to {filepath}']
    if ini_msg:
        lines += ['', ini_msg]
    if warnings:
        lines += ['', 'Warnings:'] + [f'\t{w}' for w in warnings]
    return os.linesep.join(lines)


class ExportTrackFBX(bpy.types.Operator, ExportHelper):
    """Export to FBX with the settings ksEditor expects for tracks"""
    bl_idname = 'track.export_fbx'
    bl_label = 'Export FBX for ksEditor'
    filename_ext = '.fbx'
    filter_glob: bpy.props.StringProperty(default='*.fbx', options={ 'HIDDEN' })

    use_selection: BoolProperty(name='Selected Objects Only', default=False)
    write_fbx_ini: BoolProperty(
        name='Write fbx.ini',
        description='Also write <name>.fbx.ini next to the FBX (existing sections keep their values)',
        default=True)

    def draw(self, context: bpy.types.Context):
        self.layout.prop(self, 'use_selection')
        self.layout.prop(self, 'write_fbx_ini')

    def execute(self, context: bpy.types.Context) -> set:
        objects = list(context.selected_objects if self.use_selection else context.scene.objects)
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        run_with_progress(
            context,
            f'Exporting {os.path.basename(self.filepath)}',
            export_track_steps(context, self.filepath, objects, self.use_selection, self.write_fbx_ini),
            lambda msg: report('Exported successfully', msg),
            lambda error: report('Export failed', error, is_error=True)
        )
        return { 'FINISHED' }


class GenerateFBXINI(bpy.types.Operator, ExportHelper):
    """Generate a ksEditor persistence file (fbx.ini) from the scene, without ksEditor"""
    bl_idname = 'track.generate_fbx_ini'
    bl_label = 'Generate fbx.ini'
    filename_ext = '.fbx.ini'
    filter_glob: bpy.props.StringProperty(default='*.ini', options={ 'HIDDEN' })

    use_selection: BoolProperty(name='Selected Objects Only', default=False)
    keep_existing: BoolProperty(
        name='Keep Existing Values',
        description='Materials and nodes already in the file keep their values, only new ones are generated',
        default=True)

    def check(self, context: bpy.types.Context) -> bool:
        # ExportHelper only strips '.ini' before adding '.fbx.ini', which gives '<name>.fbx.fbx.ini'
        name = self.filepath
        while name.lower().endswith(('.ini', '.fbx')):
            name = name[:-4]
        if not os.path.basename(name):
            return False
        filepath = name + self.filename_ext
        changed = filepath != self.filepath
        self.filepath = filepath
        return changed

    def draw(self, context: bpy.types.Context):
        self.layout.prop(self, 'use_selection')
        self.layout.prop(self, 'keep_existing')

    def execute(self, context: bpy.types.Context) -> set:
        objects = list(context.selected_objects if self.use_selection else context.scene.objects)

        def on_success(result: tuple[str, list[str]]):
            msg, warnings = result
            if warnings:
                msg += os.linesep.join(['', '', 'Warnings:'] + [f'\t{w}' for w in warnings])
            report('fbx.ini generated', msg)

        run_with_progress(
            context,
            f'Generating {os.path.basename(self.filepath)}',
            fbxini_writer.write_fbx_ini_steps(self.filepath, objects, self.keep_existing),
            on_success,
            lambda error: report('fbx.ini failed', error, is_error=True)
        )
        return { 'FINISHED' }


class ConvertTexturesDDS(bpy.types.Operator):
    """Convert the scene's textures to DDS (BC3) into a 'texture' folder, using NVIDIA Texture Tools.
Materials without an image texture get a solid color texture named after the material"""
    bl_idname = 'track.convert_textures_dds'
    bl_label = 'Convert Textures to DDS'

    directory: StringProperty(
        name='Output Folder',
        description="DDS files are written to a 'texture' folder inside this folder",
        subtype='DIR_PATH')
    use_selection: BoolProperty(name='Selected Objects Only', default=False)
    force: BoolProperty(
        name='Reconvert All',
        description='Also reconvert textures whose DDS is newer than the source image',
        default=False)

    def draw(self, context: bpy.types.Context):
        self.layout.prop(self, 'use_selection')
        self.layout.prop(self, 'force')

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set:
        if not self.directory and bpy.data.filepath:
            self.directory = os.path.dirname(bpy.data.filepath)
        context.window_manager.fileselect_add(self)
        return { 'RUNNING_MODAL' }

    def execute(self, context: bpy.types.Context) -> set:
        addon = context.preferences.addons.get(ADDON_PACKAGE)
        nvtt_path = addon.preferences.nvtt_path if addon else texture_converter.DEFAULT_NVTT_PATH
        objects = list(context.selected_objects if self.use_selection else context.scene.objects)

        def on_success(result: tuple[str, list[str]]):
            msg, errors = result
            if errors:
                msg += os.linesep.join(['', '', 'Errors:'] + [f'\t{e}' for e in errors])
            report('DDS conversion', msg, is_error=bool(errors))

        run_with_progress(
            context,
            'Converting textures to DDS',
            texture_converter.convert_textures_steps(
                bpy.path.abspath(nvtt_path), objects, bpy.path.abspath(self.directory), self.force),
            on_success,
            lambda error: report('DDS conversion failed', error, is_error=True)
        )
        return { 'FINISHED' }


REGISTER_CLASSES: tuple = (
    TrackPreferences,
    TrackProperties,
    CreateStart,
    CreatePit,
    CreateHotlap,
    CreateTiming,
    ExportTrackFBX,
    GenerateFBXINI,
    ConvertTexturesDDS,
)


def register():
    register_recursive(REGISTER_CLASSES)
    bpy.types.Scene.ac_track = PointerProperty(type=TrackProperties)


def unregister():
    del bpy.types.Scene.ac_track
    unregister_recursive(REGISTER_CLASSES)
