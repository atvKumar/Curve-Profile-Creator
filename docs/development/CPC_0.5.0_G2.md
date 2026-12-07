# CPC 0.5.0 — G2 development checkpoint

G1 user validation (7 Dec 2026): installation, responsive palette layout, tabs,
profile creation, Commit/Recommit and library workflow reported working.
Screenshots show solid white icon squares, not recognizable profile glyphs.

## Changes
- Palette: generated PNG previews through bpy.utils.previews.load, using a
  dark opaque background and geometry-derived strokes. A temporary directory
  is retained until unregister. The previous float-RGBA assignment is removed.
- Build tab: independent Grid, End, Tan and Mid snap controls. Grid defaults
  OFF (legacy behavior preserved), spacing defaults to 0.005 Blender units.
  The construction origin is the current 3D cursor. End includes origin.
  Existing semantic priority and pixel radius retained; grid is the fallback
  when no semantic target wins. Grid never creates a junction by itself.
  Existing rotation increment and Ctrl/Shift semantics remain unchanged.
- Shared HUD: fixed bottom-left, scaled with UI, avoids overlapping sidebar
  and toolbar, dark backing, editable field hit regions regenerated in place.
- Screen markers: endpoint square, midpoint triangle, grid diamond, tangent
  cross, origin ring/cross, active cursor crosshair. Blue thicker sampled
  placement preview for both basic and packed components, using actual children
  rather than packed endpoint proxy. Existing Blender curve data is unchanged.
- Library: shorten technical notes. Sweep: suppress self-path actions.
- Header now 0.5.0 development • G2. Manifest and extension version 0.5.0
  (supersedes the historical G0/G1 note about retaining 0.4.7).

## Acceptance checks
1. Install fresh source archive in Blender; verify 20 distinguishable geometry
   icons and two native Bezier actions, narrow/wide N-panel, tabs and selection.
2. Grid only: disable End/Tan/Mid, enable Grid, set 5 mm (metric scene with unit
   scale 1), place near positive/negative coordinates and move 3D cursor;
   verify quantization and independence from zoom. Grid OFF reproduces G1.
3. Enable semantic snap modes and verify endpoint/origin priority, tangent
   continuation, midpoint hosted attachment and grid fallback. Grid placement
   does not create an unintended semantic junction. Verify both basic and
   packed components, both anchors, numeric dimensions and rotation.
4. Select component, E to edit, click/type/drag field in bottom-left HUD;
   verify field hits, fine/snap modifiers, Esc/cancel, resizing viewport and
   toolbar/sidebar toggles. HUD must not follow mouse. Confirm no stale hit
   regions, overlays or objects after finishing, cancellation and disabling.
5. Inspect markers and blue preview for basic and packed shapes. Test in
   Top Orthographic, zoom/pan, scaled DPI and different viewport sizes.
6. Re-run G1 workflow tests, plus native sweep on separate curve and selected
   mesh edges. Preserve older recipe behavior; no schema upgrade in G2.
7. Run ordinary Python tests/g2_grid_smoke.py and Blender
   tests/g1_palette_smoke.py. Record exceptions and screenshots.

## Limits
G2 is a first implementation, not runtime validated here. HUD is stationary,
not draggable; intersections are not implemented as a new snap target.
No visible custom grid mesh is generated. No new Draw Profile tool, component
rationalization, new schema, JIT or KM engine work in this checkpoint.
