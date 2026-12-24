"""Exports the scene to FBX with the settings ksEditor expects for tracks.

Blender's FBX exporter is a single long call, so it runs in a second Blender in the background, on a
temporary copy of the scene. This file is also the script that runs there.
"""

import os
import subprocess
import sys
import tempfile
import threading
import time
import types
import bpy
from collections import deque
from typing import Any, Callable, Iterator

PROGRESS_PREFIX = 'AC_PROGRESS '
ERROR_LINES = 30


def export_fbx(filepath: str, use_selection: bool):
    """Exports to FBX for ksEditor."""
    bpy.ops.export_scene.fbx(
        filepath=filepath,
        check_existing=False,
        use_selection=use_selection,
        global_scale=0.01,
        apply_unit_scale=True,
        apply_scale_options='FBX_SCALE_ALL',
        object_types={ 'EMPTY', 'MESH', 'OTHER' },
        axis_forward='-Z',
        axis_up='Y',
        use_tspace=True,
        use_mesh_modifiers=True,
        use_mesh_modifiers_render=True,
        use_triangles=True,
        mesh_smooth_type='OFF',
        colors_type='SRGB',
    )


def export_fbx_steps(context: bpy.types.Context, filepath: str, use_selection: bool) -> Iterator[float]:
    """Exports to FBX for ksEditor, yields the progress (0-1). An existing file is only replaced on success."""
    yield 0.0
    temp_path = filepath + '.tmp'
    with tempfile.TemporaryDirectory(prefix='ac_fbx_', ignore_cleanup_errors=True) as temp_dir:
        blend_path = os.path.join(temp_dir, 'scene.blend')
        bpy.ops.wm.save_as_mainfile(filepath=blend_path, copy=True, compress=False)
        yield 0.05

        command = [bpy.app.binary_path, '--background', '--factory-startup']
        if context.preferences.filepaths.use_scripts_auto_execute:
            command.append('--enable-autoexec')
        command += [
            blend_path, '--python-exit-code', '1', '--python', os.path.abspath(__file__), '--',
            temp_path, str(int(use_selection)), context.scene.name, context.view_layer.name,
        ]
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding='utf-8',
            errors='replace',
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        progress = [0.05]
        output: deque[str] = deque(maxlen=ERROR_LINES)
        reader = threading.Thread(target=_read_output, args=(process, progress, output), daemon=True)
        reader.start()
        try:
            while reader.is_alive():
                yield progress[0]
                time.sleep(0.02)
            if process.wait() != 0 or not os.path.exists(temp_path):
                raise RuntimeError('Blender FBX export failed:\n' + ''.join(output))
            os.replace(temp_path, filepath)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            if os.path.exists(temp_path):
                os.remove(temp_path)


def _read_output(process: subprocess.Popen, progress: list[float], output: deque[str]):
    for line in process.stdout:
        if line.startswith(PROGRESS_PREFIX):
            progress[0] = float(line[len(PROGRESS_PREFIX):])
        else:
            output.append(line)


def _print_progress(factor: float):
    print(f'{PROGRESS_PREFIX}{factor:.3f}', flush=True)


def _hook_progress():
    """Makes Blender's FBX exporter print its progress. The shares are measured on a track with 2.6M triangles."""
    from io_scene_fbx import encode_bin, export_fbx_bin

    counts = { 'meshes': 0, 'arrays': 0, 'compressed': 0 }

    def wrap(owner: Any, name: str, before: Callable | None = None, after: Callable | None = None):
        original = getattr(owner, name)

        def wrapper(*args, **kwargs):
            if before:
                before(*args)
            result = original(*args, **kwargs)
            if after:
                after(*args)
            return result
        setattr(owner, name, wrapper)

    def objects_start(_root, scene_data):
        counts['total'] = max(1, len(scene_data.data_meshes))
        _print_progress(0.35)

    def mesh_done(*_args):
        counts['meshes'] += 1
        _print_progress(0.35 + 0.35 * min(1.0, counts['meshes'] / counts['total']))

    def array_added(*_args):
        counts['arrays'] += 1

    def compress(data: Any, *args) -> bytes:
        result = zlib.compress(data, *args)
        counts['compressed'] += 1
        # the arrays are compressed on other threads, most of them after the last mesh
        if counts['meshes'] >= counts.get('total', 1) and counts['compressed'] % 50 == 0:
            _print_progress(0.7 + 0.25 * min(1.0, counts['compressed'] / max(1, counts['arrays'])))
        return result

    zlib = encode_bin.zlib
    wrap(export_fbx_bin, 'fbx_objects_elements', before=objects_start)
    wrap(export_fbx_bin, 'fbx_data_mesh_elements', after=mesh_done)
    wrap(encode_bin, 'write', before=lambda *_args: _print_progress(0.95))
    wrap(encode_bin.MultiThreadedTaskConsumer, '_schedule_task', before=array_added)
    encode_bin.zlib = types.SimpleNamespace(compress=compress)


def _background_main():
    filepath, use_selection, scene_name, view_layer_name = sys.argv[sys.argv.index('--') + 1:]
    window = bpy.context.window
    window.scene = bpy.data.scenes[scene_name]
    window.view_layer = window.scene.view_layers[view_layer_name]
    _print_progress(0.15)
    try:
        _hook_progress()
    except (ImportError, AttributeError) as e:
        print(f'No detailed FBX progress in this Blender version: {e}')
    export_fbx(filepath, use_selection == '1')


if __name__ == '__main__':
    _background_main()
