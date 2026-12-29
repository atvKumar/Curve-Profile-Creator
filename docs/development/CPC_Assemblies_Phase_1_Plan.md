# CPC Assemblies • Phase 1 decisions

28 December 2026 · Proposed CPC 0.6.0 scope · Baseline 0.5.2 Dev 5a

**Goal** — A modeller can position two mouldings against a temporary board, close the backs, save the arrangement and use it in the existing Sweep tool. The basic workflow needs no setup dialog.

This revision supersedes earlier Phase 1 proposals. The companion research notes retain the experiments and alternatives. No runtime changes have been made.

## The first session

1. Choose **New Assembly**. The current viewport opens an isolated orthographic XY view. The crosshair at (0, 0) marks where the sweep path passes through the section.
2. **Add Profile** opens the existing library filtered to profiles. Pick a thumbnail, move the preview and click to place. Repeat for the next moulding.
3. Optionally **Add Board**. Enter width and thickness. Position the hatched rectangle like any other member. It is always a guide.
4. Move profiles into place. Drag a highlighted point to choose the moving anchor, or grab the body to move freely. Near a target, preview the snap. Click to accept a placement or release to finish a drag. Esc cancels the current action.
5. Only if needed, select a profile and use **Close Profile**. Check the preview. Use **Preview Output** to hide guides and see exactly what will sweep.
6. **Commit Assembly** returns to the original view with the output selected for the existing Sweep tool. **Save to Library** is a separate optional action. **Edit Assembly** reopens the scene copy.

## Decisions for the first build

| Area | Default | Available when needed |
| --- | --- | --- |
| Workspace | Current viewport, pan and zoom | Start in a manually duplicated Blender viewport |
| Sidebar | Add Profile, Add Board, Preview Output, Commit, Cancel | Show only the selected member’s relevant controls |
| Placement | Automatic endpoint and bounding-box snapping | Axis restriction, numeric move, rotate, flip, duplicate, delete, temporary snap bypass |
| Origin | Fixed crosshair at assembly zero | Set Origin by picking a point, including a board corner |
| Guides | One rectangular board type | Edit width and thickness or move the board |
| Closure | Preserve the profile as loaded | Corner, Backing or Straight for a single open Bézier or Poly outline |
| Output | One native curve with separate splines | Existing Sweep options and contextual warnings |
| Library | One browser, independent editable copies | All, Profiles and Assemblies filters |

### Interaction rules

- Draw a dotted box only for the moving member and nearby target. Show actual open endpoints distinctly. Prefer an endpoint over a coincident box point. Offer corners, edge midpoints and centre. Use actual board edges when rotated.
- Snapping positions a member once. Moving a board later never pulls a moulding with it. For a 2 mm reveal, place flush and then move 2 mm along the chosen axis. Typed movement wins over snapping.
- Origin selection is independent of the temporary grab point. Changing the layout, deleting a guide or reopening a preset must leave the origin fixed.
- Esc during an action restores the previous placement. Cancel Assembly discards the session. Restore the previous view and selection on cancellation. Confirm updates the same output object and keeps its sweep references.
- Keep all essential actions discoverable without memorising shortcuts.

### Close Profile

- **Corner** adds a right-angle return. One Flip button switches between the two routes. Preview the valid route first.
- **Backing** extends both ends to one line and connects them. Pick a parallel board edge or choose a direction and distance. Copy the line position once.
- **Straight** joins the endpoints directly. Removing the closure restores the original geometry.
- Hide closure controls for already closed profiles. Preserve multi-contour profiles as loaded. If a return crosses the moulding, highlight it and offer a useful correction such as “Return crosses the profile. Flip the corner or move the backing line.” Keep the last valid result.
- Closing the cross-section and capping the ends of a sweep are separate operations.

## Rules that stay behind the scenes

- Preserve the original presets. Store independent member geometry, available recipes, transforms, roles, order, closure settings, guide sizes, physical units and origin. Use a versioned, self-contained .cpcassembly file. Retain .cpcprofile compatibility. Reuse search, tags, categories, thumbnails and safe writes. Confirm before overwriting a preset.
- Build output in a common coordinate frame. Preserve spline ownership and intentional holes. Never weld adjacent members automatically. Exclude boards from sweep, output bounds, thumbnails, optimization input and export. A guide-only layout has no sweep output.
- Default new assembly sweeps to caps off. If the user requests caps on open, touching, overlapping or nested outlines, explain the risk before applying. Never silently change an existing sweep’s settings. Test cap behaviour on supported Blender versions before promising independent fills.
- Keep component editing, source profile editing and assembly placement separate. Preserve existing profile behaviour. Do not expose assembly optimization until generated returns and repeated members can be mapped reliably.

## First usability test

Give a modeller two profiles and the dimensions of a board. Ask them to build a cornice, create a 2 mm reveal, flip one closure, set the origin at a board corner and sweep it. Then ask them to load the saved assembly twice and move one member in one copy.

Observe where they hesitate, need a shortcut explained, accidentally move a profile, or expect a board to appear in the sweep. Fix those points before adding more tools. Verify that the second copy and source library remain untouched, the origin stays put and only decorative profiles appear in output. Repeat with the original profile files unavailable, and check cancel, undo and recommit on Blender 5.2 and 5.3.

## Deferred until a real example requires them

Automatic floating windows, a hierarchy panel, extra support shapes, tracking guides, virtual intersections, snap settings, persistent constraints, dedicated reference planes, nested assemblies, JIT component editing, internal deduplication, independent sweeps, custom cap generation and automatic curve fitting.

For implementation references and measured cap results, see CPC_Assemblies_Phase_1_Research.md.
