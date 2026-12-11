"""Packaged CPC component icons. No runtime geometry evaluation or rasterization."""
from pathlib import Path

import bpy.utils.previews

from . import architectural_recipes, constructed_shapes, semantic_paths
from .properties import PARAMETRIC_PART_ITEMS

_ICON_DIR = Path(__file__).resolve().parent / "icons"
_previews = None

CATALOGUE = tuple(
    (group, ident, label, description)
    for group, entries in (
        ("BASIC", PARAMETRIC_PART_ITEMS),
        ("CONSTRUCTED", constructed_shapes.CONSTRUCTED_SHAPE_ITEMS),
        ("ARCH", architectural_recipes.ARCHITECTURAL_COMPONENT_ITEMS),
    )
    for ident, label, description in entries
)
_BY_ID = {entry[1]: entry for entry in CATALOGUE}

# Retain all legacy IDs for existing scenes and recipes; hide redundant tools
# from new component selection until the G5 migration is implemented.
LEGACY_HIDDEN = frozenset({
    "OVOLO","CAVETTO","CYMA_RECTA","CYMA_REVERSA","TORUS",
    "OVOLO_FILLETS","CAVETTO_FILLETS","CYMA_RECTA_FILLETS","CYMA_REVERSA_FILLETS",
    "FASCIA_OVOLO_FILLET","FASCIA_CAVETTO_FILLET","SIMPLE_SCOTIA",
    "SINGLE_STEP","DOUBLE_STEP",
})
_REPLACEMENTS = {old:new for new,old in semantic_paths.WRAPPED.items()}
LEGACY_HIDDEN = LEGACY_HIDDEN | frozenset(_REPLACEMENTS)
VISIBLE_CATALOGUE = tuple(_BY_ID[_REPLACEMENTS.get(item[1],item[1])]
    for item in CATALOGUE if item[1] not in _REPLACEMENTS.values()
    and (item[1] not in LEGACY_HIDDEN or item[1] in _REPLACEMENTS))


def entry(component_id):
    return _BY_ID.get(component_id)



def asset_path(component_id):
    if component_id not in _BY_ID:
        raise ValueError(f"Unknown CPC component: {component_id}")
    return _ICON_DIR / (semantic_paths.WRAPPED.get(component_id,component_id) + ".png")


def icon_id(component_id):
    if _previews is None:
        return 0
    preview = _previews.get(component_id)
    return preview.icon_id if preview is not None else 0



def register():
    global _previews
    unregister()
    try:
        _previews = bpy.utils.previews.new()
    except Exception as exc:
        print(f"[CPC] Component previews unavailable: {exc}")
        return
    for _, ident, _, _ in CATALOGUE:
        try:
            path = asset_path(ident)
            if not path.is_file():
                raise FileNotFoundError(path)
            _previews.load(ident, str(path), 'IMAGE')
        except Exception as exc:
            if ident in _previews:
                del _previews[ident]
            print(f"[CPC] Palette icon {ident}: {exc}; using text fallback")


def unregister():
    global _previews
    if _previews is not None:
        bpy.utils.previews.remove(_previews)
        _previews = None
