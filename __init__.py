from . import exporter, importer, mixamo, character, track, ui
from .utils import register_recursive, unregister_recursive

# add-on metadata and version live in blender_manifest.toml

REGISTER_CLASSES = (
    exporter,
    importer,
    mixamo,
    character,
    track,
    ui
)


def register():
    """Register all of the addon's classes."""
    register_recursive(REGISTER_CLASSES)

def unregister():
    """Unregister all of the addon's classes."""
    unregister_recursive(REGISTER_CLASSES)


if __name__ == '__main__':
    register()
