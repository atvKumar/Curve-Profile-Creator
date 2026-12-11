# CPC 0.5.0 — G5 release candidate checklist

## G5.1 Audit
Existing native bevel-object sweep, caps, twist, smoothing and profile transforms retained.
Prior issues: nondeterministic cycle starts, closure inferred from coordinate proximity,
forced 2D flattening, linked curve datablock side effects, global creation fields with live
callbacks, conversion acting on all selected objects.

## G5.2–G5.3 implementation
- Deterministic edge traversal with explicit cyclic flags. Branches split; no edge duplication.
- Local origin for numerical stability; horizontal plane elevation retained.
- Reject degenerate/non-finite segments and forced 2D nonplanar input before creating curves.
- Existing curve Auto respects dimensions; explicit 2D checks local control points and handles.
- Native bevel path data isolated on apply; native Reverse Path acts on one path's splines.
- Shared profile remains default. Independent copy remaps recipe IDs and clears library source
  identity; no implicit duplication. Use Sweep Profile selects the actual bevel authority.
- Read Selected Settings / Apply Path Settings separate creation defaults from live path changes.
- Convert only selected CPC sweep. No new sweep engine, GN dependency or recipe format change.

## G5.4 validation matrix (pending Blender runtime)
Run pure tests using Python, then install on Blender 5.2 and 5.3.
- Open straight/angled chains; cyclic rectangle; branch; multiple disjoint chains; coincident
  but topologically open ends; zero length rejection; horizontal ceiling; vertical/tilted
  Auto 3D and explicit 2D rejection; transformed source mesh; original mesh unchanged.
- Existing Bézier/poly/NURBS paths; linked datablock isolation; nonplanar 2D rejection;
  Reverse Path including cyclic and multiple splines; undo; native vector handles.
- Caps 2D/3D; twist; resolution; Smooth by Angle present/missing; no modifier stacking;
  Read/Apply settings; only CPC-owned smoothing removed; unrelated objects unchanged.
- Shared bevel users update together after profile transform/recommit; independent copy isolates
  selected sweep, has new profile/component/junction IDs, saves as new, survives save/reopen.
- All 13 components; extensions on/off; legacy schema 11/12/13 and format 1/2;
  reversed placement; tangent repeat; E and manual; cancel/undo; KB244 roundtrip;
  confirmed overwrite/stale rejection; full commit/load/reopen/recommit/sweep sequence.
- Convert a single selected sweep with other objects selected; verify source and other sweep unchanged.
- Inspect evaluated mesh normals, corners and caps; no custom miter or collision solver promised.
- Run tests/test_*.py and tests/g*.py as appropriate (some require Blender context).

## G5.5 release gate
Manifest remains version 0.5.0, min Blender 5.2. Build a Blender extension ZIP using
Blender's extension build command, validate the package, install cleanly on both versions,
then tag/publish only after test results are recorded. GitHub source archives are development
packages, not proof of validation or publication. No release tag or store upload yet.

## Recorded checks
- Pure path kernel and test files matched the committed Git blob hashes when run locally.
- Five unit tests passed. Exhaustive enumeration of 32,768 simple undirected graphs on six vertices passed exact edge coverage and deterministic traversal.
- Added `tests/g5_blender_integration.py` for a disposable empty Blender scene with CPC enabled. It exercises mesh extraction, closure, linked data isolation, settings, independent profiles, reverse direction, planar rejection and selected-only conversion. This script has not been executed in Blender yet.
