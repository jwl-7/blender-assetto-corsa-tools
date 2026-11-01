"""Car tools for Assetto Corsa."""

import bpy
from . import empties


class CreateSimpleSuspension(bpy.types.Operator):
    """Create SUSP_ and WHEEL_ empties for each corner around the 3D cursor."""
    bl_idname = 'car.create_simple_suspension'
    bl_label = 'Create Simple Suspension'
    bl_options = { 'REGISTER', 'UNDO' }

    def execute(self, context: bpy.types.Context) -> set:
        success, msg = empties.create_simple_suspension(context)
        bpy.ops.ac.report_message(
            'INVOKE_DEFAULT',
            is_error=not success,
            title='Simple Suspension',
            message=msg
        )
        return { 'FINISHED' } if success else { 'CANCELLED' }


class CreateComplexSuspension(bpy.types.Operator):
    """Create HUB_ empties with SUSP_ and WHEEL_ under them around the 3D cursor."""
    bl_idname = 'car.create_complex_suspension'
    bl_label = 'Create Complex Suspension'
    bl_options = { 'REGISTER', 'UNDO' }

    def execute(self, context: bpy.types.Context) -> set:
        success, msg = empties.create_complex_suspension(context)
        bpy.ops.ac.report_message(
            'INVOKE_DEFAULT',
            is_error=not success,
            title='Complex Suspension',
            message=msg
        )
        return { 'FINISHED' } if success else { 'CANCELLED' }


class CreateSteering(bpy.types.Operator):
    """Create STEER_HR and STEER_LR empties around the 3D cursor."""
    bl_idname = 'car.create_steering'
    bl_label = 'Create Steering'
    bl_options = { 'REGISTER', 'UNDO' }

    def execute(self, context: bpy.types.Context) -> set:
        success, msg = empties.create_steering(context)
        bpy.ops.ac.report_message(
            'INVOKE_DEFAULT',
            is_error=not success,
            title='Steering',
            message=msg
        )
        return { 'FINISHED' } if success else { 'CANCELLED' }


REGISTER_CLASSES: tuple = (
    CreateSimpleSuspension,
    CreateComplexSuspension,
    CreateSteering
)
