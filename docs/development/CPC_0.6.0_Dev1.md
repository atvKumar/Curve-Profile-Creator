# CPC 0.6.0 Dev 1 • Assembly test guide

This private build adds Assembly beside Build, Library and Sweep. It uses the same extension ID as 0.5.2. Keep the previous installer and test in a copy of your scene. The separate sample ZIP is a library folder, not an extension.

## Try the cornice

1. Extract the example ZIP into an empty folder. In CPC Library, note your existing Library Location. Temporarily choose the extracted folder containing the .cpcassembly file. Refresh. This setting can persist between sessions. Restore your original folder after testing.
2. Choose Assemblies and load “Cornice • 2 mm reveal”. In Object Mode open Assembly → Edit Assembly. The gold crosshair is the sweep origin. The backing board is a guide.
3. Drag the lower bead. Use Transform for a precise relative X/Y move. Use Undo in the editor to undo a layout action. Preview Output hides the guide. Commit returns one bevel profile containing two independent outlines.
4. Use the existing Sweep tools on a path. Leave caps off for the first test. Editing the assembly and committing again should update that same sweep. Save to Library makes a new editable copy unless you explicitly select overwrite.
5. To start from scratch, choose New Assembly. Add Profile opens the profile picker. Pick a thumbnail, press Place Profile and click in the canvas. Repeat for the second profile. Add Board takes width and thickness in scene units.

## Controls

- Drag the outline or an anchor. Gold markers represent authored endpoints. Dotted boxes show bounds. A green marker indicates the snap target. In Dev 4, Alt bypasses automatic movement snapping. X/Y constrain a move or flip an idle selection.
- G or Move repositions the selected member. Transform supports relative distance and absolute rotation. Flip X/Y reflect around its local origin. Shift D duplicates. Delete removes the selected member while idle.
- Middle mouse pans. Wheel zooms around the pointer. Home frames the layout. N toggles the sidebar. Esc cancels an active placement. Cancel exits without committing. Ctrl Z or Undo restores a layout action.
- Close Profile offers Straight, Corner with Flip, and Backing with a local direction and depth from the bounds. Close to Board Edge samples a parallel board face. Moving the board later leaves the return in place. Open removes generated closure lines.
- Set Origin picks a fixed location. Positions are independent after snapping. Preview Output shows the eligible outlines and the crosshair. Only Commit publishes geometry. Save the Blender file after committing.

## Scope and verification

The layout canvas is a temporary orthographic drawing layer inside the existing 3D Viewport. It leaves the scene view and original presets intact. Use planar XY Bézier or Poly members. Close one open spline at a time. Assembly optimization, nested assemblies, persistent constraints and per-member materials or sweeps are outside Dev 1.

The assembly record on the committed object drives later regeneration. Direct Blender changes to the generated splines can be lost on recommit. Edits to a shared assembly affect all its sweep users. Native caps can misfill touching, overlapping or nested contours. Use Preview Output to check the cross-section and inspect caps separately.

Background tests use Blender 4.3.2. The declared interactive targets remain Blender 5.2 and 5.3. Verify drawing, sidebar focus, mouse input, popup previews, undo, N-panel layout and sweep caps there. No interactive sign-off yet.
