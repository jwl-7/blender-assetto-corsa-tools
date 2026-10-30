"""Converts the scene's textures to DDS with the NVIDIA Texture Tools exporter (nvtt_export.exe).

Writes <image name>.dds for every image texture, <material name>.dds solid color textures for materials
without an image texture, and NULL.dds if it is missing. The names match what the fbx.ini writer lists.
"""

import os
import shutil
import subprocess
import tempfile
import bpy
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from ..exporter import fbxini_writer

DEFAULT_NVTT_PATH = r'C:\Program Files\NVIDIA Corporation\NVIDIA Texture Tools\nvtt_export.exe'
DDS_FORMAT = 'bc3'
SOLID_COLOR_SIZE = 4
MAX_WORKERS = 4


def linear_to_srgb(c: float) -> float:
    c = min(max(c, 0.0), 1.0)
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def get_base_color(material: bpy.types.Material) -> tuple[float, float, float, float]:
    """Returns the material's base color as sRGB RGBA."""
    color = tuple(material.diffuse_color)
    if material.node_tree:
        for node in material.node_tree.nodes:
            socket = node.inputs.get('Base Color') if node.type == 'BSDF_PRINCIPLED' else None
            if socket is not None:
                color = tuple(socket.default_value)
                break
    r, g, b, a = color
    return linear_to_srgb(r), linear_to_srgb(g), linear_to_srgb(b), a


def save_png(name: str, width: int, height: int, pixels: np.ndarray, path: str):
    """Saves RGBA float pixels (0-1, sRGB) as a PNG through a temporary Blender image."""
    image = bpy.data.images.new(f'__dds_{name}', width, height, alpha=True)
    try:
        image.pixels.foreach_set(pixels.ravel())
        image.filepath_raw = path
        image.file_format = 'PNG'
        image.save()
    finally:
        bpy.data.images.remove(image)


def image_source(image: bpy.types.Image, temp_dir: str) -> str:
    """Returns a file nvtt can read for the image, writing a PNG if it is packed or not on disk."""
    path = bpy.path.abspath(image.filepath) if image.filepath else ''
    if path and os.path.isfile(path) and not image.packed_file:
        return path

    width, height = image.size
    pixels = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    temp_path = os.path.join(temp_dir, os.path.splitext(fbxini_writer.dds_name(image))[0] + '.png')
    save_png(image.name, width, height, pixels, temp_path)
    return temp_path


def solid_color_source(name: str, color: tuple[float, ...], temp_dir: str) -> str:
    pixels = np.tile(np.array(color, dtype=np.float32), SOLID_COLOR_SIZE * SOLID_COLOR_SIZE)
    temp_path = os.path.join(temp_dir, os.path.splitext(name)[0] + '.png')
    save_png(name, SOLID_COLOR_SIZE, SOLID_COLOR_SIZE, pixels, temp_path)
    return temp_path


def collect_jobs(objects: list[bpy.types.Object], texture_dir: str, temp_dir: str, force: bool) -> tuple[list, int]:
    """Returns ((source, destination) jobs, skipped count) for every texture the scene's materials use."""
    jobs: dict[str, str] = {}
    skipped = 0

    for material in fbxini_writer.get_materials(objects):
        if material.name == fbxini_writer.AC_OBJECT_MATERIAL:
            continue

        nodes = fbxini_writer.get_image_texture_nodes(material)
        if not nodes:
            dest = os.path.join(texture_dir, fbxini_writer.solid_color_dds_name(material))
            jobs.setdefault(dest, solid_color_source(os.path.basename(dest), get_base_color(material), temp_dir))
            continue

        for node in nodes:
            dest = os.path.join(texture_dir, fbxini_writer.dds_name(node.image))
            if dest in jobs:
                continue
            source = image_source(node.image, temp_dir)
            if not force and os.path.exists(dest) and os.path.getmtime(dest) >= os.path.getmtime(source):
                skipped += 1
                continue
            jobs[dest] = source

    null_dest = os.path.join(texture_dir, fbxini_writer.NULL_TEXTURE)
    if not os.path.exists(null_dest):
        jobs[null_dest] = solid_color_source(fbxini_writer.NULL_TEXTURE, (0.0, 0.0, 0.0, 1.0), temp_dir)

    return [(source, dest) for dest, source in jobs.items()], skipped


def convert(nvtt_path: str, source: str, dest: str) -> str | None:
    """Converts one texture, returns an error message on failure."""
    if source.lower().endswith('.dds'):
        shutil.copyfile(source, dest)
        return None
    result = subprocess.run(
        [nvtt_path, source, '--format', DDS_FORMAT, '--output', dest],
        capture_output=True,
        text=True,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    if result.returncode != 0 or not os.path.exists(dest):
        output = (result.stderr or result.stdout).strip().splitlines()
        return f'{os.path.basename(source)}: {output[-1] if output else f"exit code {result.returncode}"}'
    return None


def convert_textures(nvtt_path: str, objects: list[bpy.types.Object], output_dir: str, force: bool) -> tuple[str, list[str]]:
    """Converts the scene's textures into <output_dir>/texture. Returns a summary message and errors."""
    if not os.path.isfile(nvtt_path):
        raise FileNotFoundError(
            f'nvtt_export.exe not found at:\n{nvtt_path}\n\n'
            'Install NVIDIA Texture Tools Exporter or set its path in the add-on preferences.')

    texture_dir = os.path.join(output_dir, 'texture')
    os.makedirs(texture_dir, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix='ac_dds_') as temp_dir:
        jobs, skipped = collect_jobs(objects, texture_dir, temp_dir, force)
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            results = list(pool.map(lambda job: convert(nvtt_path, *job), jobs))

    errors = [r for r in results if r]
    msg = f'Converted {len(jobs) - len(errors)} texture(s) to {texture_dir}'
    if skipped:
        msg += f'\nSkipped {skipped} up to date texture(s)'
    return msg, errors
