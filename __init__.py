from . import exporter, mixamo, character, track, ui
from .utils import register_recursive, unregister_recursive

# add-on metadata and version live in blender_manifest.toml

REGISTER_CLASSES = (
    exporter,
    mixamo,
    character,
    track,
    ui
)


def register():
    register_recursive(REGISTER_CLASSES)

def unregister():
    unregister_recursive(REGISTER_CLASSES)
