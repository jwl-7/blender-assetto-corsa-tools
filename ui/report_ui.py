import bpy
from bpy.props import BoolProperty, StringProperty
from typing import ClassVar


class ReportOperator(bpy.types.Operator):
    """Operator to display results or errors in a popup."""
    bl_idname = 'ac.report_message'
    bl_label = 'Assetto Corsa report'

    is_error: BoolProperty()
    title: StringProperty()
    message: StringProperty()

    def execute(self, context: bpy.types.Context) -> set:
        if self.is_error:
            self.report({ 'WARNING' }, self.message)
        else:
            self.report({ 'INFO' }, self.message)
        return { 'FINISHED' }

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set:
        CopyClipboardButtonOperator.copied = False
        self.execute(context)
        return context.window_manager.invoke_popup(self, width=600)

    def draw(self, context: bpy.types.Context):
        if self.is_error:
            self.layout.alert = True
        row: bpy.types.UILayout = self.layout.row()
        row.alignment = 'CENTER'
        row.label(text=self.title)
        for line in self.message.splitlines():
            row = self.layout.row()
            line = line.replace('\t', ' ' * 4)
            row.label(text=line)
        row = self.layout.row()
        if CopyClipboardButtonOperator.copied:
            row.alert = False
            row.operator('ac.report_clipboard', text='Copied!', icon='CHECKMARK', depress=True).content = self.message
        else:
            row.operator('ac.report_clipboard', icon='COPYDOWN').content = self.message


class CopyClipboardButtonOperator(bpy.types.Operator):
    """Utility operator to copy report text to system clipboard."""
    bl_idname = 'ac.report_clipboard'
    bl_label = 'Copy to clipboard'

    content: StringProperty()
    copied: ClassVar[bool] = False  # shown on the button until the next report

    def execute(self, context: bpy.types.Context) -> set:
        context.window_manager.clipboard = self.content
        CopyClipboardButtonOperator.copied = True
        popup = getattr(context, 'region_popup', None)
        if popup:
            popup.tag_refresh_ui()
        self.report({ 'INFO' }, 'Copied to clipboard')
        return { 'FINISHED' }

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set:
        self.execute(context)
        return { 'FINISHED' }


REGISTER_CLASSES: tuple = (
    ReportOperator,
    CopyClipboardButtonOperator,
)
