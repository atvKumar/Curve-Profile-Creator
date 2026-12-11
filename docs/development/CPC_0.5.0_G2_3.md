# CPC 0.5.0 — G2.3 Native large preview gallery

User reports G2.2 still shows excessive borders and very small icons. The
packaged images are already 128×128, tightly framed. Native operator icon_value
does not expose a separate scaling parameter. Changing scale_x/scale_y
increases the button dimensions, not the standard-size icon.

Reference: Blender 5.3 UILayout API:
https://docs.blender.org/api/5.3/bpy.types.UILayout.html
template_icon(icon_value, scale=...) displays a large image but is display-only.

## Changes
- Build tab defaults to Large mode, a responsive native gallery of 19
  template_icon previews at scale 2.6 (approx. 52 UI units in pixels at 1x,
  actual size depends on UI scale and layout).
- Each image has a compact named selection button immediately below it.
  Click that button to select; image itself is not a control. Active
  selection uses the existing depressed state and existing operator tooltip.
- Large toggle OFF returns to the compact directly clickable icon grid,
  without the previous 1.3x button scaling.
- Add/Adopt Bézier moved to a compact labeled row in both modes.
- Existing static PNG assets and preview lifecycle unchanged. No geometry,
  recipe, migration, snapping, viewport overlay, library or sweep changes.
- Simple Scotia remains hidden but legacy definitions retained.

## Test
Check header G2.3. Test both Large modes at narrow and wide N-panel sizes;
confirm larger visible glyphs, compact selection buttons, all 19 entries and
two Bézier actions, selection highlighting, missing-preview fallback,
placement, and previously validated G2 workflows. Blender runtime tests pending.
