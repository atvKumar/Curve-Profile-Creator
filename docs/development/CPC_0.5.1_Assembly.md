# CPC 0.5.1 — Component assembly

Development milestone, based on stable 0.5.0. Keep the existing release, recipe
schema 13, preset format 2 and minimum Blender version 5.2 unchanged.

## Workflow

In Build or Edit Active Profile, select a placed construction part. Shift-select
additional parts for a chain; the last active part determines the pivot. Under
Selected Part choose Edit Anchor Start or End. For packed selections, assembly
operations expand to the complete packed component and use its corresponding
group endpoint.

- **Duplicate Selected**: independent curve data, component and packed-instance
  identifiers. Internal junctions/hosted links survive; external ones are
  discarded. Copies begin in place and are selected; use G, axis constraints
  and typed distances to position them before committing.
- **Flip X/Y**: reflect the selected parts in place, about the active endpoint.
  X negates the relative X coordinate (vertical mirror line); Y negates relative
  Y (horizontal mirror line). The anchor stays fixed. If an external connection
  would move, the operation refuses rather than breaking or distorting it.
- **Mirror X/Y**: duplicate and reflect one selected open, unbranched,
  endpoint-connected chain; the chosen extremity must be a free endpoint. Join
  the reflected copy to the original at that pivot, using standard CPC junction
  metadata. No live/mirrored dependency is created. The original shape is retained.
- **Detach**: remove external links only. Reposition, then use the existing
  Reconnect Touching Endpoints when endpoints coincide.
- **Snap Anchor to Cursor**: translate a detached component or chain so its
  active endpoint coincides with the Blender 3D cursor in the construction plane.
  This is positional only; no junction is made. For CAD/imported points, select
  a vertex or curve point in native Edit Mode, place the cursor using Shift+S →
  Cursor to Selected, return to Object Mode, select the CPC part and snap its
  anchor to the cursor.
- Fine positioning: use Blender G, axis constraints and typed distances, or
  CPC Rotate/Size and semantic controls on supported parts. Keep changes in XY.

## Implementation

Reflection uses the existing authoritative component world matrix and the
persisted profile-local matrix; the negative determinant is intentional.
Semantic dimensions preserve signed scale and packed recipe turn updates
respect reflected handedness. No geometry schema or sweep engine changes.

## Validation

Run from a complete source checkout:
- `python -m unittest discover -s tests -p 'test_*.py'`
- `blender -b --factory-startup --python-exit-code 1 --python tests/g7_assembly_integration.py`
- `python tools/build_release.py --blender <path-to-blender>`

The initial candidate passes the existing 61 unit tests and 10 assembly tests
on the available Blender 4.3.2 background runtime, including mirror
Commit/Reopen/Recommit and reflected packed parameter edits. The signed
packed-turn regression fails with the old implementation and passes with the
fix. This is not supported-version certification; interactive Blender 5.2 and
5.3, normal/UV and sweep regression testing are required before release.
Check the existing profile optimization and export workflows as well.

## Follow-up

Direct interactive snap targets from a user-designated CAD reference collection
(mesh vertices and curve control points) are planned, not yet implemented.
The native cursor bridge is available now. Do not mirror closed loops or branched
networks in this milestone; no live symmetry, global reference scan, new
persistent attachment model or assembly hierarchy is introduced.
