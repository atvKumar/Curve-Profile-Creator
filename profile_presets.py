"""Pure data helpers for CPC user profile presets.

This module deliberately has no Blender dependency. CPC 0.4.0+ uses it for the
portable ``.cpcprofile`` JSON contract, deterministic geometry hashing and
identity remapping when one reusable PARAMETRIC preset is instantiated more
than once.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import uuid
from typing import Iterable, Mapping


PRESET_FORMAT = "CPC_PROFILE"
PRESET_FORMAT_VERSION = 2
SUPPORTED_PRESET_FORMATS = (1,2)
CURRENT_RECIPE_SCHEMA = 13
PROFILE_TYPE_PARAMETRIC = "PARAMETRIC"
PROFILE_TYPE_STATIC = "STATIC"
MIN_PARAMETRIC_RECIPE_SCHEMA = 11


class PresetFormatError(ValueError):
    pass


def canonical_json_bytes(value) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def stable_digest(value) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def safe_stem(name: str, fallback: str = "profile") -> str:
    text = str(name or "").strip()
    text = re.sub(r"[\\/:*?\"<>|]+", "_", text)
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"[^0-9A-Za-z._-]+", "_", text)
    text = text.strip("._-")
    return (text or fallback)[:96]


def new_preset_id() -> str:
    return f"preset-{uuid.uuid4()}"


def _new_component_id() -> str:
    return f"cpc-{uuid.uuid4()}"


def _new_junction_id() -> str:
    return f"junction-{uuid.uuid4()}"


def _new_arch_instance_id() -> str:
    return f"arch-{uuid.uuid4()}"


def remap_recipe_identities(records: Iterable[Mapping]) -> list[dict]:
    """Clone a reusable recipe with fresh per-instance identities.

    Component IDs, endpoint junction IDs, hosted attachment host IDs and packed
    Architectural/Constructed instance IDs are remapped consistently. Recipe
    *type* identifiers such as ``OVOLO_FILLETS`` remain unchanged.
    """
    source_records = [copy.deepcopy(dict(record)) for record in records]

    component_map = {}
    junction_map = {}
    arch_instance_map = {}

    for record in source_records:
        old = str(record.get("id", "") or "").strip()
        if old:
            component_map.setdefault(old, _new_component_id())
        junctions = record.get("junctions")
        if isinstance(junctions, dict):
            for key in ("start", "end"):
                old_junction = str(junctions.get(key, "") or "").strip()
                if old_junction:
                    junction_map.setdefault(old_junction, _new_junction_id())
        arch = record.get("architectural_component")
        if isinstance(arch, dict):
            old_instance = str(arch.get("instance_id", "") or "").strip()
            if old_instance:
                arch_instance_map.setdefault(old_instance, _new_arch_instance_id())

    for record in source_records:
        old = str(record.get("id", "") or "").strip()
        if old:
            record["id"] = component_map[old]

        junctions = record.get("junctions")
        if isinstance(junctions, dict):
            for key in ("start", "end"):
                old_junction = str(junctions.get(key, "") or "").strip()
                if old_junction in junction_map:
                    junctions[key] = junction_map[old_junction]

        hosted = record.get("hosted_attachments")
        if isinstance(hosted, dict):
            for endpoint in ("start", "end"):
                attachment = hosted.get(endpoint)
                if not isinstance(attachment, dict):
                    continue
                host_id = str(attachment.get("host_component_id", "") or "").strip()
                if host_id in component_map:
                    attachment["host_component_id"] = component_map[host_id]

        arch = record.get("architectural_component")
        if isinstance(arch, dict):
            old_instance = str(arch.get("instance_id", "") or "").strip()
            if old_instance in arch_instance_map:
                arch["instance_id"] = arch_instance_map[old_instance]

    return source_records


def migrate_recipe_records(records, schema_version):
    """Lossless in-memory adapter for schemas 11/12. No source writeback."""
    version=int(schema_version)
    if not MIN_PARAMETRIC_RECIPE_SCHEMA<=version<=CURRENT_RECIPE_SCHEMA:
        raise PresetFormatError(f"Unsupported recipe schema {version}; supported 11–13")
    if not isinstance(records,list):
        raise PresetFormatError("Recipe records must be a list")
    result=copy.deepcopy(records)
    seen=set()
    for record in result:
        if not isinstance(record,dict):
            raise PresetFormatError("Invalid recipe record")
        typ=str(record.get("component_type") or ("CUSTOM_BEZIER" if record.get("custom_bezier") else "PARAMETRIC")).upper()
        if typ not in ("PARAMETRIC","CUSTOM_BEZIER"):
            raise PresetFormatError("Unknown component type: "+typ)
        record["component_type"]=typ
        record.setdefault("geometry_authority","NATIVE_BEZIER" if typ=="CUSTOM_BEZIER" else "SEMANTIC")
        record.setdefault("endpoint_roles",{"start":"START","end":"END"})
        record.setdefault("traversal","START_TO_END")
        record.setdefault("local_origin","COMPONENT_FRAME")
        ident=str(record.get("id","") or "").strip()
        if not ident:
            if version==CURRENT_RECIPE_SCHEMA:
                raise PresetFormatError("Current recipe missing component ID")
            ident=_new_component_id()
            record["id"]=ident
        if ident in seen: raise PresetFormatError("Duplicate component ID: "+ident)
        seen.add(ident)
        matrix=record.get("matrix_profile")
        if not isinstance(matrix,(list,tuple)) or len(matrix)!=4 or any(not isinstance(row,(list,tuple)) or len(row)!=4 for row in matrix):
            raise PresetFormatError("Invalid component matrix")
        if not all(math.isfinite(float(x)) for row in matrix for x in row):
            raise PresetFormatError("Non-finite component matrix")
        record.setdefault("anchor_index",0)
        record.setdefault("sequence",0)
        record.setdefault("part_rotation",0.)
        if typ=="PARAMETRIC":
            if not record.get("primitive_id"): raise PresetFormatError("Missing primitive ID")
            if record.get("parameters") is not None and not isinstance(record["parameters"],dict):
                raise PresetFormatError("Invalid semantic parameters")
            if record.get("primitive_id")=="SEMANTIC_PATH":
                params=record.get("parameters",{})
                if not params.get("path_kind"):
                    raise PresetFormatError("Missing semantic path kind")
                arch=record.get("architectural_component")
                if isinstance(arch,dict):
                    # One authority for new single-path generators. Old packed
                    # multi-member recipes keep their independent child data.
                    arch.pop("parameters",None)
                    arch["parameter_source"]="COMPONENT"
        else:
            custom=record.get("custom_bezier")
            if not isinstance(custom,dict) or custom.get("spline_type")!="BEZIER" or custom.get("cyclic",False) or int(custom.get("version",1))!=1:
                raise PresetFormatError("Unsupported native Bezier payload")
            points=custom.get("points")
            if not isinstance(points,list) or len(points)<2:
                raise PresetFormatError("Invalid native Bezier points")
            for point in points:
                for key in ("co","handle_left","handle_right"):
                    vec=point.get(key)
                    if not isinstance(vec,(list,tuple)) or len(vec)!=3 or not all(math.isfinite(float(x)) for x in vec):
                        raise PresetFormatError("Invalid native Bezier coordinate")
                for key in ("handle_left_type","handle_right_type"):
                    if point.get(key,"FREE") not in {"FREE","VECTOR","ALIGNED","AUTO"}:
                        raise PresetFormatError("Invalid native Bezier handle type")
    return result


def preset_provenance(document):
    """Optional metadata, independent of the recipe and geometry schema."""
    raw = document.get("provenance")
    raw = raw if isinstance(raw, Mapping) else {}
    try:
        revision = max(1, int(raw.get("revision", 1)))
    except (ValueError, TypeError, OverflowError):
        revision = 1
    return {"revision": revision, "derived_from": str(raw.get("derived_from") or "").strip()}


def library_metadata_snapshot(document):
    """Small self-contained snapshot; never carry a path or geometry dependency."""
    classification = document.get("classification")
    classification = classification if isinstance(classification, Mapping) else {}
    source = document.get("source")
    source = source if isinstance(source, Mapping) else {}
    tags = classification.get("tags", [])
    if isinstance(tags, str):
        tags = [tag.strip() for tag in tags.replace(";", ",").split(",") if tag.strip()]
    elif not isinstance(tags, (list, tuple)):
        tags = []
    return {
        "preset_id": str(document.get("id") or "").strip(),
        "name": str(document.get("name") or ""),
        "description": str(document.get("description") or ""),
        "category": str(classification.get("category") or ""),
        "tags": [str(tag) for tag in tags],
        **{"source_"+key: str(source.get(key) or "") for key in ("collection","reference","url","license")},
        **preset_provenance(document),
        "digest": stable_digest(document),
    }


def next_preset_identity(snapshot=None, *, overwrite_document=None):
    """Return a new identity and provenance, or retain an explicitly replaced ID."""
    snapshot = snapshot if isinstance(snapshot, Mapping) else {}
    if overwrite_document is not None:
        identity = str(overwrite_document.get("id") or "").strip()
        if not identity or identity != str(snapshot.get("preset_id") or "").strip():
            raise PresetFormatError("Overwrite source identity does not match")
        previous = preset_provenance(overwrite_document)
        provenance = {"revision": previous["revision"]+1}
        if previous["derived_from"]:
            provenance["derived_from"] = previous["derived_from"]
        return identity, provenance
    identity = str(snapshot.get("preset_id") or "").strip()
    provenance = {"revision": 1}
    if identity:
        previous = preset_provenance({"provenance":snapshot})
        provenance = {"revision": previous["revision"]+1, "derived_from":identity}
    return new_preset_id(), provenance


def validate_preset_document(data: Mapping) -> dict:
    if not isinstance(data, Mapping):
        raise PresetFormatError("Preset root must be a JSON object")
    result = dict(data)
    if result.get("format") != PRESET_FORMAT:
        raise PresetFormatError("Not a Curve Profile Creator preset")
    version = int(result.get("format_version", 0))
    if version not in SUPPORTED_PRESET_FORMATS:
        raise PresetFormatError(f"Unsupported CPC preset format version {version}")
    profile_type = str(result.get("profile_type", "") or "").upper()
    if profile_type not in {PROFILE_TYPE_PARAMETRIC, PROFILE_TYPE_STATIC}:
        raise PresetFormatError("Preset profile_type must be PARAMETRIC or STATIC")
    if not isinstance(result.get("geometry"), Mapping):
        raise PresetFormatError("Preset has no geometry snapshot")
    if profile_type == PROFILE_TYPE_PARAMETRIC:
        recipe = result.get("recipe")
        if not isinstance(recipe, Mapping) or not isinstance(recipe.get("records"), list):
            raise PresetFormatError("PARAMETRIC preset has no reusable CPC recipe")
        schema_version = int(recipe.get("schema_version", 0))
        migrate_recipe_records(recipe["records"],schema_version)
        for record in recipe["records"]:
            if not isinstance(record, Mapping):
                raise PresetFormatError("PARAMETRIC recipe record must be a JSON object")

            component_type = str(record.get("component_type", "") or "").strip().upper()
            if component_type == "CUSTOM_BEZIER":
                custom = record.get("custom_bezier")
                if not isinstance(custom, Mapping):
                    raise PresetFormatError("CUSTOM_BEZIER recipe record has no Bézier payload")
                if str(custom.get("spline_type", "") or "").upper() != "BEZIER":
                    raise PresetFormatError("CUSTOM_BEZIER recipe payload is not Bézier")
                points = custom.get("points")
                if not isinstance(points, list) or len(points) < 2:
                    raise PresetFormatError("CUSTOM_BEZIER recipe has fewer than two control points")
            elif not str(record.get("primitive_id", "") or "").strip():
                raise PresetFormatError("PARAMETRIC recipe record has no primitive_id")

            if record.get("matrix_profile") is None:
                raise PresetFormatError("PARAMETRIC recipe record has no matrix_profile")
    return result
