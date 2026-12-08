# CPC 0.5.0 — G4.3 Integrated development checkpoint

G4.2.1 validated by user. This checkpoint combines Quirk Bead, generalized Step,
catalogue rationalization, and versioned recipe migration.

## New generators
All new tools produce one native open Bezier spline, preserving a single
component ID and external start/end junctions when span count changes.
Existing packed instances remain editable in their original topology.
The new paths expose endpoints and hosted midpoint, not a separate snap
endpoint at every internal span. Individual legacy members are not merged.

Five core profiles replace visible basic+packed duplicates (Ovolo, Cavetto,
Cyma Recta/Reversa, Torus). Optional independently enabled start/end
extensions, F/J length, G/B direction, Shift reverses, U/I toggle, Q equal.
Scotia and Nose/Cove retain their existing construction and controls.
Extensions are in original core local axes; a large length is a fascia.

Step: count 1–64, equal or per-step tread/rise, selected index,
N count, K index, W/H dimensions, Q equal, M nose type (Shift reverse),
D/F nose projection/depth. Every riser has the selected nosing, including
the last. Per-step dimension overrides are retained by index. Nosing
projection/depth are capped at 45% tread and 90% rise per step for clearance.
Modes None/Square/Half Round/Ovolo. Nosing dimensions common across steps.

Quirk Bead: W chord, D projection, F/J start recess width/depth,
H/T end width/depth, M cycles Both/Start/End/None. Uses circular chord-depth
kernel; deep major arcs possible. Default 20mm chord, 10mm projection,
3mm quirk width and 2mm depth on each side.

## Data contract
Recipe schema 13; portable format 2, reads 1/2 and recipes 11–13. Record type,
geometry authority, endpoint roles, traversal and component frame explicit.
Migration deep copies records, preserves old IDs/params/matrices/junctions,
does not collapse old assemblies. New SEMANTIC_PATH stores one parameter
authority in record.parameters, controller derives its state on restore.
No file write on load. New Save or explicit Commit/Recommit writes current
schema. Unknown newer formats/schemas rejected. Existing .blend cannot
be made safe to open in old CPC; retain backups. Reopen stages replacements
before retiring old objects for ordinary reconstruction warnings.
No generic transaction/assembly solver, no cyclic custom Bezier.
No real legacy 11/12 fixtures verified in this environment.

## Test
tests/g4_integrated.py: pure geometry and migration regression.
Install Blender 5.3, verify icons, new profiles with/without extensions,
all Step/Bead modes, unequal steps, resize, signed transforms, anchor,
external junctions, Commit/Reopen/Recommit, Cancel, Save New/Load,
legacy packed and native curve recipes. G3 and sweep regressions.
Blender runtime and legacy fixture regression remain unexecuted.

Consolidated quarter/half-round cores retain Circle/Ellipse selection in
Fullness mode. G/B also enables the selected extension when it was off.
The legacy directional test exercises only legacy packed IDs; the new
single-object topology has its own integrated regression suite.

## G4.3.1 — Complete step terminations
The Step generator now traverses each riser before its upper tread.
N steps produce N full rises and N full upper treads; no ground-level
leading tread or trailing vertical riser. All four nosing modes retain
their nominal rise/run endpoints. The first nose may project beyond the
start riser towards the lower level. Unequal-step nose projection is also
limited by the preceding tread. Total nominal endpoint displacement is
unchanged. Existing G4.3 STEP_PROFILE trial records regenerate with the
corrected shape on reopen; legacy SINGLE_STEP and DOUBLE_STEP unchanged.
Committed geometry remains untouched until explicit recommit.

## G4.3.2 — Equal Quirks
New creation settings default to Equal Quirks on. Missing saved flag means
off for backwards compatibility; existing asymmetric shapes remain unchanged.
Q toggles during placement and E semantic editing. Enabling equality adopts
start width/depth at both ends; F/J then adjust the pair. Disabling equality
retains the current equal dimensions, then H/T edit the end independently.
The N-panel exposes the same checkbox and shared/independent dimensions.
Semantic normalization enforces the constraint, and the existing path
parameter persistence and uniform resize include it; no schema bump.
Regression checks cover legacy, toggle, linked edits, resize, and routing.

## G4.3.3 — Library metadata and provenance
Load and successful Save retain a JSON metadata snapshot on the completed
profile object, not the selected library item. Recommit retains the object.
Save dialog inherits description, classification, tags and source fields;
explicit blank values remain blank. Earlier scene objects with only a preset
ID resolve a unique matching library document where available. No source
geometry dependency and no change to recipe schema 13 or preset format 2.
New presets have revision 1; Save New generates a fresh ID, increments the
source revision, and records the immediate source ID in provenance. Following
successful Save the scene snapshot advances to the new preset. Overwrite is
opt-in with explicit confirmation, matches the source ID and file content,
keeps its ID, original creation timestamp and parent provenance, increments
revision, and regenerates the thumbnail. Stale, missing, or ambiguous sources
cannot be overwritten. Source files are not modified by Load or Recommit.
The existing metadata-only Edit Info operation keeps geometry and provenance.
Tests: tests/g4_library_metadata.py (pure helper); Blender runtime check load
KB244, change filter, edit/recommit, Save New, reload and save a further revision;
verify metadata and identity. Test explicit clearing and confirmed overwrite,
missing/stale source rejection, static profile and new unsourced profile.

## G4.3.4 — Stable selected HUD and manual editing
The selected semantic HUD now reserves a fixed 400 UI-scaled pixel width
(clamped to available viewport space), keeps a permanent status row while
editing, and derives disjoint full-row hit targets from the render layout.
Hover changes only highlight state; background clicks are consumed in E mode.
Placement HUD retains its existing adaptive layout. Native manual component
parameters are available through Manual Edit Selected at the top of Build
(and the clearly named selected component disclosure). Popup edits are live
and use existing RNA callbacks; exit E before opening it. No recipe, preset,
or geometry changes. Runtime check: hover each row repeatedly, type varying
lengths, scrub, cancel, resize viewport, and manually edit line, Scotia,
Step and Quirk Bead with connected parts and the chosen edit anchor.

## G4.4 — Construction workflow acceleration
Auto Place is an opt-in persistent add-on preference; selecting a catalogue
button starts the existing modal, while Off preserves selection/configuration.
The manual Place Component button remains. Repeat Along Tangent (default
Shift+R; Space, Shift+Space or None in preferences) operates only on a selected
successfully placed parametric CPC component in the active Build session,
not on preview, custom Bézier or committed profile objects. Each invocation
copies independent native curve data and semantic properties for the whole
component, including packed children; generates fresh component/instance IDs;
recreates internal junctions; and aligns the original placement entry tangent
with the previous outgoing tangent by one rigid XY transform. It joins the
endpoints, preserves handedness and selects the new controller. The placement
entry marker is distinct from the edit anchor and is local to construction
objects (not stored in portable recipe records). Reopened profiles can append
new placements and repeat them. A connected exit is rejected; dangling IDs
from Delete Last can be reused. No automatic closure or intersection detection.
No schema or preset change. Each repeat is an undoable operator. Test native
Line, arc, flipped/reversed anchors, packed multi-part components, edited
parameters, repeated presses, occupied exit, undo and non-CPC shortcuts.

## G4.4.1 — Universal outer fillets
All thirteen visible component types now support one shared optional start/end
extension wrapper. Newly placed Line, Chamfer, V-Groove, Rebate, Nose+Cove and
Scotia use new semantic path IDs, reusing legacy analytic core geometry and
icons. Chamfer is a plain diagonal core with its historical pair of horizontal
fillets enabled on catalogue selection; the sides can now be independent.
Old multi-child recipe IDs remain editable and are not silently converted.
Existing Step and Quirk Bead paths accept optional outer lines (default off).
U/I toggle ends; F/J edit length (cycle a repeated key to the original core
field); G/B cycle directions, Shift reverses; Q links outer lengths; Shift+Q
links internal steps/quirks. The same extension actions work in E edit mode.
Native manual controls use the same parameter authority. No preset/recipe
format bump, but older builds do not understand the six new path IDs.
