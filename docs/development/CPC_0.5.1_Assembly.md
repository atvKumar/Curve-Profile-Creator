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
- Fine positioning: use Blender G, axis constraints and typed distances, or
  CPC Rotate/Size and semantic controls on supported parts. Keep changes in XY.
  Native movement and existing CPC Rotation/Size gestures are not new
  transform algorithms in 0.5.1. The reflection-aware size changes preserve
  reflected handedness during subsequent edits. Native Blender cursor
  placement remains available; the experimental CPC cursor-anchor snap
  operator has been removed at the maintainer's request.
- **Fillet Angle**: during placement, F enters Start Length and F again enters
  Start Angle; J analogously enters End Length then End Angle. If the component
  also has a core F/J dimension, another press cycles to it. Mouse movement
  changes the active dimension, Shift reduces sensitivity, and typing a signed
  number in degrees then Enter accepts the angle. The initial angle is derived
  from the actual cardinal/tangent or custom direction. Editing switches just
  that end to Custom and enables it if needed; equal-length coupling is
  unchanged. Select an existing part and press E to click/drag an Angle field
  or use the same F/J cycle and typed degrees. Escape cancels the active edit.
  Angles are outward from the core in the canonical local recipe frame, not
  world rotations. Start/End Direction and Angle also remain in Manual Edit.

## Interface

Build retains all component, placement, edit, assembly and commit controls.
The Assembly section groups Duplicate, Flip, Mirror, Keep Connections,
Detach and Reconnect. Start/End use depressed buttons, with the pivot defined
by the active anchor. Reconnect remains available in Utilities when no
component is selected. Repeated shortcut explanations are moved to the
placement HUD or collapsed Placement Settings. Library and Sweep use concise
labels; shared-profile and copy-UV warnings remain visible.

## Hidden size tools

In Object Mode, F3 searches for **CPC: Paste Polygon Size** (Shift+Alt+P)
and **CPC: Fit Profile to Size** (Shift+Alt+F). Both are also accessible in
Object > CPC Size Tools, so normal Blender Menu Search can index them.
No sidebar controls are added. The shortcuts take priority within the add-on
Object Mode keymap.

- Copy a catalogue size such as `Size: 5/8″ x 13/16″.` or type it directly.
  Bare numbers mean inches; explicit mm/cm/m and inch/foot units are supported.
  Swap X/Y exchanges the dimensions; the dialog previews millimetres.
- Paste Polygon Size creates a single wire-display, non-rendering mesh quad
  from world origin towards +X/+Y, using the scene unit scale. Its vertices
  can be used by Blender's normal snapping tools.
- Fit Profile to Size opens even before selecting anything. It defaults to
  Selected Parts if construction components are selected, Current Build if
  a Build/Edit session exists with no selected parts or committed profile,
  or Committed Profile otherwise. The source is explicitly displayed in the
  dialog. Select a single axis-aligned rectangle along with the parts (in
  either selection order) or use a pasted size at the XY origin.
- Fit uniformly enlarges or reduces the source to fit inside the rectangle,
  preserving proportions and centering it. Move Only centers without resizing;
  it may exceed the rectangle. No automatic rotation or nonuniform stretch.
- Construction parts remain parametric and editable. The tool expands selected
  packed members to their entire instance, rescales semantic length parameters
  once per component, retains angles/rotation/reflection, and places the parts
  by one common XY transform without introducing Object Scale. Custom Bézier
  parts are resized in their authored curve data. Internal junctions survive.
  External junctions require selecting the entire connected group or detaching
  first; no unselected external components are silently moved. If limitations
  of semantic dimensions prevent exact fitting, the changes are rolled back.
- Committed-profile fitting remains available as a separate Source choice.
  It updates canonical placement, keeps the recipe editable and refreshes
  shared sweeps. A profile currently reopened for editing must be fitted via
  its components or committed first.
- Fit measures authored polyline and actual Bézier extrema, not handle bounds.
  Linked/shared data, nonplanar or modified curves, and non-axis-aligned
  rectangles are rejected. Normal Blender undo is supported.

## Draw Profile and point insertion (Dev 5)

Draw remains one continuous open native Bézier construction component. L
(Line), A (Tangent Arc), axis constraints, snapping, typed chord lengths,
Backspace and Enter/Esc retain their previous behavior. Press B for Bézier:
a click places a corner with chord-directed controls; press and drag to
define an incoming/outgoing pair, then release to place the anchor. The
anchor is frozen at the snapped position before dragging, and projection
of raw pointer displacement controls handle direction and magnitude. The
preview shows the curve and active handle pair. A following Bézier span
uses the previous anchor's dragged outgoing vector. Smooth dragged anchors
are stored as native ALIGNED handles when both adjacent controls remain
collinear and opposite; mode transitions that make a corner stay FREE.
Enter finishes as the existing CUSTOM_BEZIER recipe; cyclic drawing remains
deferred.

Select one authored Bézier curve in Object Mode and invoke F3 **CPC: Insert
Curve Point** or Object > CPC: Insert Curve Point. Hover the span and click
the highlighted position. Esc cancels. The operator uses screen-space
cubic distance refinement, then exact de Casteljau subdivision in local
curve space. The original centerline is unchanged (within Blender's
floating-point precision), the new control point is selected for Tab into
native Edit Mode, and radius/tilt/weight are interpolated. Adjacent native
handle types may switch to FREE to keep exact coordinates. Ordinary open
and cyclic Bézier splines and CPC custom construction parts are supported.
Committed profiles are not edited directly: reopen the profile and select
the relevant part. The Dev 6 contextual mode below supports parametric parts. Detach
hosted midpoint connections before subdivision, since their legacy
sampling-based attachment frames can change with knot distribution.
Linked/shared data, shape keys and modified curves are rejected. No
new sidebar controls or persistent recipe fields are introduced. The
attached GPL Spline extension informed gesture design only; CPC's
implementation is independent.

## Parametric Trim and Split (Dev 6)

In Object Mode select one placed component in the current Build/Edit
session. F3 > CPC: Insert Curve Point opens a contextual point picker.
For native/custom Bézier splines, the existing exact insertion behavior
is unchanged. For supported parametric parts, press T (Trim) or S
(Split), hover the curve, and click the highlighted point. Esc cancels.
No new sidebar controls or shortcuts are needed.

- Trim retains the farther endpoint and shortens the part to the picked
  point. The nearer endpoint must first be detached if connected.
- Split retains both outer endpoints, preserves their junctions, and
  creates a new tangent junction between two editable components.
  A Torus is split into two Ovolos, including its existing crown anchor.
- Line and circular Ovolo, Cavetto and Torus are supported. Circular
  pieces retain the analytic radius using chord and arc-depth parameters;
  the new cubic approximation may differ slightly from the original.
  A noncircular Fullness-mode Torus can split/trim at its crown with
  exactly equivalent quarter-conic geometry. Arbitrary noncircular
  cuts, compound profiles, optional end extensions, modified/shared
  curves and components hosting midpoint connections are rejected.
- Component identity is retained for the original/left piece; a split
  creates one new component ID. No recipe-schema change. Commit/Reopen
  retains both parametric parts. Validation occurs before replacing
  geometry; failed staging restores source data and connectivity.

## Dimensions (Dev 7)

Toggle **CPC: Dimensions** from F3, Object menu or the ruler icon at the
top of the Profile panel. Select one placed component, custom Bézier,
committed profile or native Poly/Bézier curve in Object Mode. The active
selected curve is measured; multi-selection is not aggregated. The
existing semantic placement/edit HUD temporarily takes precedence during
modal tools. Turn Dimensions off to restore the previous selected-part HUD.

- Actual authored spline length is integrated from the cubic derivative;
  it does not depend on viewport tessellation resolution. Poly closing
  segments are included. World X/Y/Z size uses actual cubic extrema,
  not control-handle bounds. An open single spline also shows endpoint
  chord and its world XY angle, planar maximum chord-normal depth and,
  where relevant, endpoint tangent angle.
- Verified circular Ovolo, Cavetto and Torus cores show analytic radius,
  central sweep (including major arcs), chord and depth. Circular length
  is radius times angle in radians, distinct from the very slightly
  different native Bézier length. End fillets are included in total
  spline length and core measurements are explicitly marked. Noncircular,
  manually modified and nonuniformly scaled cores do not claim a radius.
- Read-only labels and guide lines are transient GPU/BLF overlays, not
  saved dimension objects. The HUD retains all values when guides are
  clipped or too short for an inline label. Only the current active
  selected geometry is measured; one cached result is invalidated by
  actual spline controls, metadata or transform changes.
- Measurement units are independent of construction inputs: Scene, mm,
  cm, m, decimal inches, feet + fractional inches, or fractional inches.
  Fraction rounding can use a fixed denominator (any integer 1–256,
  including 11) or the closest reduced fraction under that maximum.
  Display rounding never changes geometry. Scene Unit Scale is respected.
- Shape-key and NURBS curves are not measured; modifiers, bevel, and
  generated/evaluated surfaces are not included. Only original spline
  centerlines are measured. The two supplied GPL measurement extensions
  were references for interactions and annotations, not source copied
  into CPC.

## Exterior dimension callouts (Dev 8)

The active curve gets one compact on-object length callout, anchored to
a point on its actual visible spline. Circular cores add radius and
central sweep; noncircular curves may show endpoint tangent angle (not
a circular sweep). Chord, depth, circular approximation vs ideal length
comparisons, and X/Y extents are no longer displayed for curved
components. Straight components show length and chord orientation;
X/Y/Z remain available in the compact fallback readout.

The outside-placement heuristic traverses actual coincident endpoint
junctions and hosted attachments within the active selection's session.
Only visible connected parts contribute obstacle paths. Detached
components do not contribute solely because their endpoints coincide.
Projected sampled paths form a conservative exterior envelope; candidate
label positions test the available viewport, path clearance, and
leader crossings. The nearest clear exterior position is preferred.
When the exterior is outside the viewport, a clear internal location
may be used. When no clear callout fits, the HUD always retains the
selected spline length. No curve reconstruction or new scene objects.
Annotation samples are only for placement; the measurement continues
using adaptive cubic integration.

## Optional measurements, stable placement and selection totals (Dev 9)

When Dimensions is enabled the Profile header exposes two small toggles,
both off by default: W/H and Junctions. W/H gives true world X/Y curve
extents (and Z if nonplanar). Junctions gives the unsigned tangent turn,
with 0° for a smooth continuation, 90° for a right-angle join and 180°
for reversal. It measures actual transformed endpoint tangents at
coincident CPC endpoint junctions and internal turns between semantic
end fillets and their adjoining core. The reported angle is invariant
under rigid rotation/reflection. At a hosted interior point, the host
has two possible travel directions, so report the smaller angle between
the tangent lines (0–90°) using the existing sampled host frame. Branch
angles at a common endpoint are listed; detached components are omitted.

With multiple Bézier/Poly curve objects selected the overlay docks a
compact list to the upper-right, showing each measured component's
original spline length and the combined total. The total sums unrounded
native curve measurements, then formats once in the selected units.
Unsupported curves are counted separately and do not contribute.
Optional W/H and junction details may appear within the list. Very long
lists are clipped to available viewport rows with an explicit omission
count; the total still includes all supported selected curves. A bounded
per-object measurement cache retains results across redraws and
invalidates on transform/control/recipe changes.

Initial placement favours the upper-right where the exterior permits.
A clear accepted label follows the selected projected anchor at its
previous screen-relative offset, using less clearance to retain than to
choose a position. Obstructions invalidate it; tight views dock the
label at the upper-right and require extra clearance to return to
inline placement. This hysteresis reduces zoom-time side switching
without animating a label through the profile. No permanent annotations
or new geometry schema. Interactive visual performance on Blender 5.3
remains a maintainer validation step.

## Graphical drafting dimensions (Dev 10)

W/H again uses parallel ruler lines anchored to the selected curve's true
world-axis bounding extents, with witness lines, ticks and unit text.
A previous clear side/offset is retained through zoom; candidate sides
are rejected if their main dimension line or label interferes with
visible connected paths. Zero-sized axes have no ruler. Nonzero Z
remains a numeric readout where needed.

Junctions now uses an angular arc anchored at each actual junction or
internal fillet boundary, between projected incoming/outgoing tangent
rays. Degree values use the same actual world tangent turn as Dev 9
(smooth = 0 degrees), not a perspective-distorted angle; at zero
degrees use a tick and adjacent label. Multiple guides reserve each
other's text rectangles. The primary curve-length callout also avoids
those rectangles. If a guide cannot fit, the affected value falls back
to its numeric readout rather than disappearing. On multi-selection,
keep the compact list and total; do not draw a ruler/arc for each member.

Top-right cards reserve at least a nominal 64 UI-scaled pixel top
inset (limited for tiny regions) and additionally avoid any actual
overlapping header/tool-header region, so the multi-selection total
is not drawn underneath Blender's menu. Guides clip to the same safe
viewport. GPU drawing batches each angular polyline.

## Point-release precision and angular conventions

The reported fractional display issue was reproduced on a 30 mm chord
Ovolo with a custom end extension and a reflected/rotated matrix.
At a scene Unit Scale of 0.0254, nonzero measured world values of
0.0526982 BU width, 0.0196708 BU height, and 0.0212452 BU core radius
previously formatted as 1/16", 0", and 0" respectively. At an even smaller
scene scale, the old decimal and native Scene formats also underflowed to
zero. The actual spline bounds and radius remained nonzero and unchanged.
The original screenshot does not establish the user's actual Unit Scale;
the reproduction demonstrates the formatting failure without assuming
that the user's source scene is configured identically.

Continue to measure authored world geometry, convert to physical metres
using Scene Unit Scale once, and format only the final display. When
fractional rounding yields zero for a real positive dimension, show
`< 1/denominator"` instead. Decimal modes retain normal precision except
when that would round to zero; then show three significant digits.
Native Scene formatting falls back to precise metric/inch formatting
when it would otherwise show zero. True zeros stay zero.

The new angle mode defaults to Included: the incoming ray is reversed
back into the adjoining component and the sweep is 180° minus the
unsigned tangent turn. Turn preserves the old reading; Both shows the
two supplementary sectors unless they display the same 90° value.
For a 139.14° turn, the actual included arc reads 40.86°. Hosted joints
retain their acute tangent-line turn convention; the supplementary
sector uses that same canonical ray pair. Central circular sweep is
unchanged. Internal corners are also measured for semantic and native
Bezier/Poly splines, including cyclic ones, while smooth subdivisions
(turns no greater than 0.1°) are omitted. Explicit fillet and connected
endpoint readings are kept even at smooth joins. Separate splines are
never treated as joined.

Validation includes all 13 visible components, each with and without
fillets, at identity, rotated/reflected uniform scale, and nonuniform
scale (78 actual generated component configurations). Independent dense
Bernstein samples check true length and extents. A six-component
connected line/ovolo/cavetto/torus/cyma/step profile checks known
angles of 0°, 45°, 139.14°, 90° and 15°, their supplementary sectors,
projected angle-guide planning, and total length after rigid reflection.
A closed poly and custom native Bezier multi-spline fixture checks
corner discovery and prevents spurious cross-spline angles.

## Implementation

Reflection uses the existing authoritative component world matrix and the
persisted profile-local matrix; the negative determinant is intentional.
Semantic dimensions preserve signed scale and packed recipe turn updates
respect reflected handedness. No geometry schema or sweep engine changes.

## Validation

Run from a complete source checkout:
- `python -m unittest discover -s tests -p 'test_*.py'`
- `blender -b --factory-startup --python-exit-code 1 --python tests/g7_assembly_integration.py`
- `blender -b --factory-startup --python-exit-code 1 --python tests/g8_size_integration.py`
- `python tests/g3_draw_math.py`
- `blender -b --factory-startup --python-exit-code 1 --python tests/g9_bezier_integration.py`
- `blender -b --factory-startup --python-exit-code 1 --python tests/g10_parametric_trim_split.py`
- `blender -b --factory-startup --python-exit-code 1 --python tests/g11_dimensions_integration.py`
- `python tools/build_release.py --blender <path-to-blender>`

The revised candidate passes the 65 unit tests, 8 direct-control and
directional-recipe tests, 14 assembly/angle/UI tests, 19 size-tool integration tests, six draw-math tests,
eight native Bézier integration tests, eight parametric Trim/Split tests, twenty-six Dimensions tests, and fourteen exterior-placement/drafting unit tests
on the available Blender 4.3.2 background runtime, including mirror
Commit/Reopen/Recommit and reflected packed parameter edits. The signed
packed-turn regression fails with the old implementation and passes with the
fix. This is not supported-version certification; interactive Blender 5.2 and
5.3, normal/UV and sweep regression testing are required before release.
Check the existing profile optimization and export workflows as well.

Point-release candidate verification: 191 unique automated tests passed
on the available Blender 4.3.2 runtime, plus validation/build/validation
of the packaged ZIP. Loaded the extracted package for older installed
extension smoke probes: G5 sweep pipeline passed; G6 optimization
copy isolation, override, rebuild, placement and native resolution
passed. G1's `UILayout.template_icon` assertion is unavailable on
this older runtime, and G6's UV comparison reported 6 shared positions,
2 mismatches (22 to 36 vertices). Repeating both probes against the
unmodified Dev 10 ZIP gave identical results; these are not new
observed regressions, nor evidence of supported-version UV equivalence.
Required manual validation remains on Blender 5.2/5.3.

## Follow-up

Direct interactive snap targets from a user-designated CAD reference collection
(mesh vertices and curve control points) are planned, not yet implemented.
Direct reference snapping remains deferred. Do not mirror closed loops or branched
networks in this milestone; no live symmetry, global reference scan, new
persistent attachment model or assembly hierarchy is introduced.
