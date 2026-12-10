# CPC 0.5.0 — G6 candidate checklist

Baseline: frozen, maintainer-validated G5 commit `2c9bf70`. G6 is isolated; no release publication or schema migration.

## Required before release

- [ ] Install on Blender 5.2 and 5.3; enable, disable, reload and reopen a saved file.
- [ ] Run existing G1–G5 regression suite and G6 Blender smoke.
- [ ] Check Preview U changes evaluated cross-section only; Render U 0 follows preview.
- [ ] Native sweep profile selection, scale/rotation/offset, independence and Read/Apply regressions.
- [ ] Source full-precision geometry and recipe hash unchanged by Optimize; its existing sweep pointers unchanged.
- [ ] Global quality reduces complexity; straight default two endpoints, override produces requested subdivisions.
- [ ] Multiple Bézier spans, custom curves, concave/convex arcs, reversed chains and packed components.
- [ ] Rebuild copy in place after source Recommit; source and copy independent placement, copy consumers retained.
- [ ] Save/reopen blend, source link and overrides; static preset export/load; original parametric library round trip.
- [ ] Geometry Nodes Object Info / Curve to Mesh consumer comparison; native sweep caps, normals and topology.
- [ ] Compare native UV coordinates at matching cross-section junctions and path rings before/after; if UV parameterization differs, document or resolve before claiming UV-preserving output. Existing source sweeps remain unchanged.
- [ ] Run Blender extension validate/build and clean-install resulting ZIP. Publish only after maintainer approval.

## Build
From a clean checkout of the G6 branch:
```sh
blender --background --factory-startup --python-expr "import bpy; print(bpy.app.version_string)"
blender --command extension validate .
blender --command extension build --source-dir .
```

The manifest retains version 0.5.0 and minimum Blender 5.2.0. The candidate is not a stable release.

## Limitations
Committed Bézier sources only. Ambiguous/stale recipe mapping fails closed; static Bézier sources can use span overrides. Curved overrides are per cubic span. Source relationship persists in a blend, but optimized library presets are static. Native UV generation is not rewritten; topology changes may alter generated UVs. No automatic source-to-copy rebuild.
