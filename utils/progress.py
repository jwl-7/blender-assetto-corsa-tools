"""Runs long jobs in small steps, with a visible percentage and Esc to cancel.

A job is a generator that yields its progress (0-1) and returns its result. Blender stays responsive
because the job only gets a short slice of time per timer tick.
"""

import time
import traceback
import blf
import bpy
import gpu
from gpu_extras.batch import batch_for_shader
from typing import Any, Callable, Iterator

STEP_TIME = 0.1
REDRAW_INTERVAL = 0.2

Steps = Iterator[float]


def scale_steps(steps: Steps, start: float, end: float) -> Steps:
    """Runs a job as one part of a bigger job, its 0-1 progress becomes start-end."""
    try:
        while True:
            yield start + (end - start) * next(steps)
    except StopIteration as e:
        return e.value
    finally:
        steps.close()


class ProgressDisplay:
    """Bar in the viewports, line in the status bar and a counter on the cursor, until end() is called."""

    def __init__(self, context: bpy.types.Context, title: str):
        self.window_manager: bpy.types.WindowManager = context.window_manager
        self.workspace: bpy.types.WorkSpace = context.workspace
        self.title: str = title
        self.factor: float = 0.0
        self.last_redraw: float = 0.0
        self.window_manager.progress_begin(0, 100)
        self.handler = bpy.types.SpaceView3D.draw_handler_add(self._draw, (), 'WINDOW', 'POST_PIXEL')
        self.update(0.0)

    @property
    def text(self) -> str:
        return f'{self.title}  {int(self.factor * 100)}%  (Esc to cancel)'

    def update(self, factor: float):
        self.factor = min(max(factor, 0.0), 1.0)
        now = time.monotonic()
        if now - self.last_redraw < REDRAW_INTERVAL:
            return
        self.last_redraw = now
        self.window_manager.progress_update(int(self.factor * 100))
        self.workspace.status_text_set(self.text)
        self._redraw_viewports()

    def end(self):
        bpy.types.SpaceView3D.draw_handler_remove(self.handler, 'WINDOW')
        self.window_manager.progress_end()
        self.workspace.status_text_set(None)
        self._redraw_viewports()

    def _redraw_viewports(self):
        for window in self.window_manager.windows:
            for area in window.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()

    def _draw(self):
        region = bpy.context.region
        scale = bpy.context.preferences.system.ui_scale
        blf.size(0, 15 * scale)
        pad = 12 * scale
        width = max(420 * scale, blf.dimensions(0, self.text)[0] + 2 * pad)
        height = 64 * scale
        x, y = (region.width - width) / 2, (region.height - height) / 2
        bar_width = width - 2 * pad

        gpu.state.blend_set('ALPHA')
        self._draw_rect(x, y, width, height, (0.08, 0.08, 0.08, 0.92))
        self._draw_rect(x + pad, y + pad, bar_width, pad, (0.25, 0.25, 0.25, 1.0))
        self._draw_rect(x + pad, y + pad, bar_width * self.factor, pad, (0.28, 0.55, 0.9, 1.0))
        gpu.state.blend_set('NONE')

        blf.color(0, 1.0, 1.0, 1.0, 1.0)
        blf.position(0, x + pad, y + 3 * pad, 0)
        blf.draw(0, self.text)

    @staticmethod
    def _draw_rect(x: float, y: float, width: float, height: float, color: tuple[float, ...]):
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        corners = ((x, y), (x + width, y), (x + width, y + height), (x, y + height))
        batch = batch_for_shader(shader, 'TRIS', { 'pos': corners }, indices=((0, 1, 2), (0, 2, 3)))
        shader.uniform_float('color', color)
        batch.draw(shader)


class Job:
    def __init__(self, title: str, steps: Steps, on_success: Callable[[Any], None], on_failure: Callable[[str], None]):
        self.title: str = title
        self.steps: Steps = steps
        self.on_success: Callable[[Any], None] = on_success
        self.on_failure: Callable[[str], None] = on_failure


class ProgressOperator(bpy.types.Operator):
    """Runs a job started by run_with_progress"""
    bl_idname = 'ac.progress'
    bl_label = 'Assetto Corsa progress'
    bl_options = { 'INTERNAL' }

    job: Job | None = None

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set:
        self.display = ProgressDisplay(context, self.job.title)
        self.timer = context.window_manager.event_timer_add(0.01, window=context.window)
        context.window_manager.modal_handler_add(self)
        return { 'RUNNING_MODAL' }

    def modal(self, context: bpy.types.Context, event: bpy.types.Event) -> set:
        if event.type == 'ESC' and event.value == 'PRESS':
            self.cancel(context)
            self.report({ 'WARNING' }, 'Canceled')
            return { 'CANCELLED' }
        if event.type != 'TIMER':
            # the scene must not change while the job reads it
            return { 'PASS_THROUGH' } if event.type.startswith('TIMER') else { 'RUNNING_MODAL' }

        job = self.job
        try:
            end_time = time.monotonic() + STEP_TIME
            while time.monotonic() < end_time:
                self.display.update(next(job.steps))
        except StopIteration as e:
            self._finish(context)
            job.on_success(e.value)
            return { 'FINISHED' }
        except Exception:
            error = traceback.format_exc()
            self._finish(context)
            job.on_failure(error)
            return { 'CANCELLED' }
        return { 'RUNNING_MODAL' }

    def cancel(self, context: bpy.types.Context):
        try:
            self.job.steps.close()
        finally:
            self._finish(context)

    def _finish(self, context: bpy.types.Context):
        ProgressOperator.job = None
        context.window_manager.event_timer_remove(self.timer)
        self.display.end()


def run_with_progress(
    context: bpy.types.Context,
    title: str,
    steps: Steps,
    on_success: Callable[[Any], None],
    on_failure: Callable[[str], None]
):
    """Starts a job. on_success gets its return value, on_failure the traceback. Neither is called on cancel."""
    if bpy.app.background or not context.window:
        try:
            while True:
                next(steps)
        except StopIteration as e:
            on_success(e.value)
        except Exception:
            on_failure(traceback.format_exc())
        return

    if ProgressOperator.job:
        steps.close()
        on_failure(f"'{ProgressOperator.job.title}' is still running.")
        return
    ProgressOperator.job = Job(title, steps, on_success, on_failure)
    bpy.ops.ac.progress('INVOKE_DEFAULT')


REGISTER_CLASSES: tuple = (
    ProgressOperator,
)
