import bpy


class ACPanelMixamo(bpy.types.Panel):
    """N panel for Mixamo rigging tools."""
    bl_label = 'Mixamo Tools'
    bl_idname = 'AC_PT_mixamo'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Assetto Corsa'

    def draw(self, context: bpy.types.Context):
        self.layout.operator('mixamo.fix_all', text='One-Click Mixamo Fix', icon='SHADERFX')
        self.layout.separator()
        self.layout.operator('mixamo.add_acroot', text='Add acroot Bone')
        self.layout.operator('mixamo.rename_rig_bones', text='Rename Rig Bones')
        self.layout.operator('mixamo.fix_scale', text='Fix Scale')


class ACPanelCharacter(bpy.types.Panel):
    """N panel for character tools."""
    bl_label = 'Character Tools'
    bl_idname = 'AC_PT_character'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Assetto Corsa'

    def draw(self, context: bpy.types.Context):
        self.layout.operator('character.rotate_armature', text='Add 90° rotation to armature')
        self.layout.operator('character.rotate_objects', text='Add 90° rotation to selected')
        self.layout.operator('character.fbx_ini', text='Configure Persistence File (fbx.ini)')
        self.layout.operator('character.texture_report', text='Log texture mapping')


class ACPanelCar(bpy.types.Panel):
    """N panel for car tools."""
    bl_label = 'Car Tools'
    bl_idname = 'AC_PT_car'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Assetto Corsa'

    def draw(self, context: bpy.types.Context):
        self.layout.operator('car.create_simple_suspension')
        self.layout.operator('car.create_complex_suspension')
        self.layout.operator('car.create_steering')


class ACPanelTrack(bpy.types.Panel):
    """N panel for track tools."""
    bl_label = 'Track Tools'
    bl_idname = 'AC_PT_track'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Assetto Corsa'

    def draw(self, context: bpy.types.Context):
        props = context.scene.ac_track
        layout = self.layout

        layout.label(text='AC Objects (placed at 3D cursor)')
        col = layout.column(align=True)
        col.prop(props, 'grid_spacing')
        col.prop(props, 'grid_offset')
        col.prop(props, 'grid_align_right')
        col.prop(props, 'pit_spacing')
        col.prop(props, 'timing_width')

        box = layout.box()
        box.operator('track.create_start', icon='RESTRICT_SELECT_OFF')
        box.operator('track.create_hotlap', icon='RESTRICT_SELECT_OFF')
        box.operator('track.create_pit', icon='PMARKER_ACT')
        box.operator('track.create_timing', icon='TIME')

        layout.separator()
        layout.operator('track.convert_textures_dds', icon='TEXTURE')
        layout.operator('track.export_fbx', icon='EXPORT')
        layout.operator('track.generate_fbx_ini', icon='FILE_TEXT')


class ACPanelExport(bpy.types.Panel):
    """N panel for export tools."""
    bl_label = 'Export Tools'
    bl_idname = 'AC_PT_export'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Assetto Corsa'

    def draw(self, context: bpy.types.Context):
        self.layout.operator('exporter.kn5', text='Export KN5')
        self.layout.operator('exporter.ksanim', text='Export KSANIM')


REGISTER_CLASSES: tuple = (
    ACPanelMixamo,
    ACPanelCharacter,
    ACPanelCar,
    ACPanelTrack,
    ACPanelExport
)
