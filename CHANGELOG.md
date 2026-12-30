# Curve Profile Creator — Changelog

## 0.6.1 Dev 9 — 30 December 2026

- Auto Planar keeps the section uniform through planar door and window corners.
- Mesh edge sweeps drop redundant straight points. Straighten + Miter repairs existing straight-edged CPC paths.
- Matching section arrows indicate profile orientation in the viewport and assembly editor.
- Assembly navigation works without a selected member. Hover, repeated clicks and cached edge picking help with overlapping profiles.

## 0.6.0 — 30 December 2026

Build reusable architectural assemblies and sweep them along saved mesh edges. This update also adds direct viewport editing, improved snapping and a larger preset preview.

- **Assemblies.** Combine multiple profiles into one sweep section. Move, rotate, scale or flip individual members or the complete assembly. Add closure lines and use guide boards for positioning. Save the assembly to the library and reopen it for adjustments.
- **Batch sweeps.** Save named edge sets in the Blender file. Assign different profiles or assemblies to window surrounds, sills and door jambs, then sweep the checked sets together.
- **Direct editing.** Drag Bézier and component handles before confirming placement or return to a placed component. Adjust fillets, arc depth, fullness and Cyma bias. Use axis and grid snapping for precise alignment.
- **Dimensions and presets.** Inspect lengths, junction angles and overall dimensions. Browse larger thumbnails with width, height and component details. Set the library folder and display units in Blender’s add-on preferences.

Requires Blender 5.2 or newer. Guide boards stay out of sweep output. Check caps where outlines overlap and refresh saved edge sets after changing mesh topology.

## Development history

## 0.6.0 Dev 8d • Larger Library preview

The selected preset thumbnail takes 60% of the Library preview row and grows with the sidebar. Click it to browse the gallery. W and H show width and height in the selected library units. Both values sit beside the thumbnail in a compact, vertically centered column. Editable presets show the number of components, counting each packed component once. Assemblies show sweep profiles and any guide boards separately. Open and closed refer to the saved spline closure flags on the output geometry.

## 0.6.0 Dev 8c • Library display and extension preferences

Open Blender Preferences → Add-ons → Curve Profile Creator. Expand the extension to set Library Folder and Library Units. Leave the folder blank for Blender’s default extension storage. The CPC sidebar has four tabs again.

Follow Viewport uses the existing CPC dimension settings. The other options show millimetres, decimal inches, fractional inches or feet and inches across files. For fractional displays, set the denominator here. The default is 16. These settings only change the displayed measurements.

The larger thumbnail adapts to the sidebar width. The preset name picker shows larger width and height values as you highlight presets when there is room for a second column.

## 0.6.0 Dev 8b • Component handles and preset browser

V-Groove, Step and Quirk Bead now share the component edit stage. Drag the diamond to aim and resize around the anchor. Drag the groove vertex or bead crest to adjust depth. For Step, use the tread and rise midpoints. Turn Equal Steps off and click the Step number to cycle through individual steps. R rotates, S scales, Enter confirms and Esc cancels.

Fullness ranges from 0.05 to 12. The original 0.2–1.8 range retains its original cubic construction. High values use subdivided conics with matched tangents. Drag the Fullness row horizontally and use Shift for fine adjustments.

Cyma Bias ranges from 0 to 1. At either extreme only one lobe remains, so the tangent at the collapsed end can change. Use Curve Options → Bias to bring the other lobe back. The handle at the missing lobe is hidden to keep the endpoint selectable. Values within 0.00001 of a limit snap to it.

In Library click the name for a centered list with wheel scrolling and arrow-key selection. Click the thumbnail for the image browser. Width and height measure saved paths and exclude assembly guide boards. The count row uses a check for editable profiles, a curve for adopted geometry and a group for assemblies. Edit Info retains the detailed metadata. Set the shared library folder in Prefs or Blender extension preferences.

## 0.6.0 Dev 8a • Endpoint movement and curve editing

Drag the diamond in the component plane to aim and resize the free end around the edit anchor. This works with mirrored profiles and either anchor. Arc depth remains a separate control. A combined Nose & Cove resizes proportionally with its diamond. For separate changes use the width controls and, in Arc Depth mode, the gold nose and mint cove circles. Rebate has a depth handle at the middle of its floor.

When editing a placed component, select Curve Options beside Manual Edit, choose the corresponding row during E editing, or double-click the selected component. The curve section opens expanded on re-entry. The active preview uses 32 samples per span. Cyma retains its proportions when a drag would collapse a dimension onto the fixed end's axis.

During handle editing press R to rotate or S to scale and move horizontally. Click to keep adjusting or press Enter to finish. Shift slows changes and Ctrl snaps. The lower-left Rotate and Scale rows also support horizontal dragging in the component editor. Bézier uses the R and S keys. Esc discards this edit session. These tools affect single-path components in Build.

## 0.6.0 Dev 8 • Combined Dev 6–8

### Edit a component

Click once to place a Line, Chamfer, Ovolo, Cavetto, Torus, Cyma Recta, Cyma Reversa or Scotia from the current single-path catalogue. Drag the cyan diamond to resize along the component's permitted dimensions. Gold circles adjust curvature, transition or bias according to the construction mode. Optical Scotia exposes P1 and P2. Release to continue editing. Enter confirms, Esc or right-click cancels. Pressing Enter directly during initial placement skips the new stage. Turn off Adjust after placement in Build for one-click placement. The existing Bézier tool keeps its two-handle confirmation step.

Double-click the selected component in Object Mode or choose Edit Handles in its component settings. For a saved preset, use Edit Active Profile to expose its parts first. Older packed components retain their existing parameter editor.

### Fillets and curve options

Click Start fillet or End fillet in the lower-left panel or use U and I. Drag a square to change the length and angle together. Dragging one fillet unlinks its length from the other. At an attached placement end the square moves to the inner joint to keep the snapped point fixed.

Expand Curve Options to see applicable controls. Click Mode to switch constructions and Shape for circle or ellipse in Fullness mode. Drag the numeric rows horizontally, holding Shift for precision. A change of construction method can change the endpoints. Esc restores the pre-edit state.

### Snap

Axes aligns X and Y independently to existing construction endpoints. Dotted lines indicate alignments. Grid uses the cursor as origin. Set Spacing and Divisions under Grid. A 5 mm grid divided by 5 gives 1 mm increments. Ctrl forces grid movement, Shift + Ctrl uses one tenth of that interval and Alt bypasses snapping. Shift alone slows handle drags. Grid increments also apply to Ctrl-dragging Bézier handles and Ctrl-moving assembly members. Axis guides are positional aids. Explicit endpoint placement still creates junctions.

## 0.6.0 Dev 5a • Component size after reopening

CPC removes scale drift of up to 20 parts per million from orthogonal component frames when reading and writing recipes. The size tool accepts the same small deviations on existing parts. Reflections and translations are retained. Larger Blender Object Scale changes still require correction. Existing presets can be loaded directly.

## 0.6.0 Dev 5 • Assembly dimension labels

Width sits below the horizontal measurement line and height sits to the left of the vertical line. Both labels stay horizontal. They move with the assembly and can switch sides to avoid clipping. If neither side has room, the value appears under Units in the Assembly sidebar. The ruler toggle controls both labels.

## 0.6.0 Dev 4 • Assembly transforms and overall size

Select a member and drag the gold R circle to rotate or the green S square to scale uniformly. Release to confirm. Alternatively press R or S, move the mouse or type a relative angle in degrees or a scale factor, then press Enter. Esc or right-click cancels. Transform also accepts an absolute angle and a relative scale.

- A toggles Whole Assembly. A single member rotates, flips and scales about its current bounding-box centre. Whole Assembly includes guide boards and uses the fixed sweep origin. G moves the selection without moving that origin.
- X and Y flip across the chosen coordinate, including during initial placement. During a move or drag they constrain movement. Delete removes a single member. Ctrl Z undoes an action.
- Shift gives one-tenth sensitivity. Ctrl snaps rotation to CPC Rotation Snap, scale to 0.1 steps and movement to CPC Grid Spacing. Shift + Ctrl uses one-tenth steps. Alt bypasses automatic movement snapping. This replaces the old Ctrl bypass during movement.
- The ruler toggle beside the assembly name controls overall W/H. Measurements follow CPC dimension units and fractional settings. The output includes closure lines and excludes guide boards. Selected member dimensions appear in the sidebar.
- Background checks use simulated input. Verify the new viewport controls visually in Blender 5.2 or 5.3.


## 0.6.0 Dev 3 • Batch sweep

- In Object or Mesh Edit Mode, select the source mesh and open Sweep → Saved Edges. Existing Dev 2 sets and newly saved sets start checked. All and None control batch inclusion. Each row has its own profile or assembly picker. Checks and assignments persist with the mesh object in the .blend.
- For a mixed batch, choose each row’s section and click Sweep All or Sweep Checked. For a common section, choose Profile / Assembly above the list and press Assign + Sweep. Assign alone changes checked assignments without making geometry.
- Each checked set creates a new path object using the current path settings. Disconnected runs in one set remain separate splines on that path. Repeating the batch creates additional sweeps. The buttons above the batch controls still apply to the highlighted row.
- The active source mesh stays selected. Verify the current vertex numbering after topology edits. Uncheck any invalid sets or fix them before running. Assembly caps still need inspection when outlines overlap. Live UI testing on Blender 5.2 and 5.3 is pending.


## 0.6.0 Dev 2 • Repeat sweeps and saved edge sets

- Sweep → Select Mesh Edges enters Edit Mode. Choose a Profile / Assembly and use Sweep Selected Edges. Stay in Edit Mode is on by default. The selection stays available. Select different edges for the next sweep or change the section to reuse the same edges. Turn off Stay in Edit Mode to select the generated path instead. Back to Source Edges returns from a Dev 2 sweep.
- Save Edge Set stores a named selection on the active mesh object in the .blend. Assigned accepts a profile or assembly. Select recalls the edges and assignment. New Sweep uses the saved set directly, including from Object Mode. The refresh button replaces the stored selection. The trash button removes only the set.
- Each new sweep keeps its own path. Reassigning the set affects future sweeps. Editing a shared profile still affects all its users. Sets store vertex pairs and mesh counts. Re-save them after topology changes or reindexing. Hidden and missing edges are rejected. A mesh with renumbered but identical connectivity can require manual correction.
- The library browser now checks type, search, category and folder before returning cached items. Loading profiles or assemblies in Mesh Edit Mode preserves mesh focus. Assembly presets use .cpcassembly. The sample library contains one assembly and two standalone .cpcprofile mouldings.
- Automation runs in background Blender 4.3.2. Interactive 5.2 and 5.3 verification remains open.


## 0.6.0 Dev 1 • Private assembly build

- In Object Mode choose Assembly → New Assembly. Add Profile, Place Profile and click to position each moulding. Add Board creates a guide. Close Profile adds reversible returns. Set Origin places the path crosshair. Preview Output hides guides.
- Commit creates one native multi-spline sweep profile. Recommit keeps existing sweep references. Caps may misfill touching or overlapping outlines. Assembly optimization is deferred.
- Use Library → Assemblies to load a self-contained .cpcassembly. Assembly → Edit Assembly reopens it. Save to Library creates a new preset by default. Existing .cpcprofile files retain their format.
- Background checks only. Test the interactive canvas on Blender 5.2 and 5.3 before production use. The developer checkpoint includes docs/development/CPC_0.6.0_Dev1.md.


## 0.5.2 Dev 5a

- Reduce Bézier Profile subdivisions from 64 to 32. Prioritize assemblies ahead of fitting and recognition.

## 0.5.2 Dev 5 — Bézier placement

- Click or press Enter to fix placement. Drag either handle repeatedly. Shift gives fine movement and 1/2 selects the preferred handle when controls overlap. Enter confirms. Esc or right-click discards the preview.
- Bézier Profile uses 64 subdivisions for preview, viewport and render. Native committed profiles containing this component use 64 across the profile, including other spans in the same spline. Sampled output and Optimize Profile retain their own settings.
- Automated checks passed for placement events with simulated projection, live handles, cancellation, confirmation, and native resolution. Blender 4.3.2 background only. Interactive Blender 5.2/5.3 checks remain open.

## 0.5.2 Dev 4 — Free Bézier component

- Add a separate native two-endpoint cubic Bézier Profile with signed local XY offsets and live handle guides. Leave Scotia unchanged.
- Edit Handles from the selected component or F3; drag, Shift fine, Enter confirm, Esc restore. Keep endpoint-connected parts fixed for handle-only edits.
- Exact de Casteljau Trim/Split, signed uniform scaling and normal profile recipe persistence.

## 0.5.2 Dev 3 — F3 conversion command discovery

- Register Convert Curve to Profile in the 3D View Object menu so F3 Menu Search discovers it. Keep it searchable in Object Mode even without a valid source selection and report selection errors when invoked. No changes to conversion geometry.

## 0.5.2 Dev 2 — Parametric curve conversion

- F3 CPC: Convert Curve to Profile recognizes native Bézier and Poly curves in world XY as Lines, Ovolos, Cavettos and Torus components, with chord/depth and orientation inferred from the geometry.
- Conservative sampled fit and tangent/turn checks, optional sampled-polyline arc detection, exact Custom Bézier fallback, endpoint stitching, preserved open/closed construction junctions and normal recipe persistence.
- Retains the imported source (hidden by default); refuses disconnected/branching, nonplanar or unsupported sources and active CPC builds; transactional rollback on conversion failure. No additional sidebar controls, import dependency, schema or library format changes.

## 0.5.2 Dev 1 — Simplified profile library

- Replace ten starter categories with seven application-based defaults.
- Group legacy Casing / Architrave and Door / Window Trim under Door & Window.
- Group Chair Rail, Picture Rail and Panel Moulding under Wall & Panel.
- Broaden Classical Orders to Columns & Pilasters and simplify remaining names.
- Resolve the old category names in memory and retain their terms as searchable tags. Existing preset files, IDs, geometry, recipes, thumbnails and registry contents are untouched on refresh. New saves and explicit metadata edits use the canonical category names. Preserve custom categories and registry subsets.
- No Edges & Transitions or Lighting default; no modelling, dimensions, preset or recipe schema changes.

## 0.5.1 — Component assembly and precision drafting

- Duplicate selected CPC components independently; expand packed components and retain internal junctions.
- Flip X/Y at the active Edit Anchor, or Mirror X/Y to create and join a reflected open chain.
- Explicit Detach; use native Blender transforms for fine positioning. Cursor-anchor snapping removed after maintainer feedback.
- Preserve reflected component dimensions and constructed recipe orientation during subsequent edits.
- Live Start/End Fillet Angle fields during placement and semantic edit; F/J cycle from length to angle. Exact signed degrees, mouse fine adjustment, and independent directions.
- Minimal UI: concise labels and HUD, consolidated assembly/connectivity controls, placement hints under Placement Settings, important warnings retained.
- Hidden Object Mode tools: Paste Polygon Size (Shift+Alt+P) builds an XY reference quad from clipboard dimensions with optional X/Y swap; Fit Profile to Size (Shift+Alt+F) centers or uniformly fits selected construction components, the current Build/Edit session, or a committed profile to a pasted size or selected rectangle. Construction fitting resizes semantic dimensions while retaining internal junctions, fillet angles and signed Object Scale. Both commands are discoverable via F3 and Object > CPC Size Tools; Object Mode shortcuts are registered with priority.
- Draw Profile adds B (Bézier): click anchors or click-drag symmetric handles with live previews, alongside unchanged L (Line) and A (Tangent Arc) modes. Hidden F3 CPC: Insert Curve Point splits authored Bézier spans exactly, preserving curve shape and custom component persistence.
- Contextual Insert Curve Point (Dev 6): on placed parametric Line, Ovolo, Cavetto and Torus, explicitly choose T Trim or S Split. Trim requires the nearer endpoint to be detached; Split retains outer connections and creates an editable tangent junction (Torus to two Ovolos). Circular arcs preserve analytic radius; noncircular Torus crown splitting preserves its authored quarter-conics. No new sidebar controls.
- Dev 7: live read-only Dimensions for the active Bézier/Poly curve. World X/Y/Z extents, actual spline length, chord/depth, chord direction and endpoint tangent angle; verified circular CPC cores also show analytic radius, central sweep and circular length. Transient dimension lines; Scene, metric, decimal inches, fractional inches and architectural units with fixed/custom or nearest simple fraction.
- Dev 8: direct spline-length callouts replace curved-component X/Y, chord and depth labels. Circular curves retain radius and sweep; straight parts show actual length and angle. Attached CPC neighbours inform outside placement; projected path collision checks and viewport-aware fallback preserve readability without scene annotations.
- Dev 9: optional W/H and relative junction-angle readouts, including integrated fillets and hosted joints. Multiple selected curves show a component list and unrounded total spline length. Upper-right-biased annotation placement retains a legal previous location using clearance hysteresis and docks the readout when space is tight.
- Dev 10: optional W/H are ruler lines with extension ticks and inline units; optional junction turns use projected tangent arcs (zero-angle ticks). Sticky guide placement and clearance-aware fallback preserve readability. Upper-right single/multi-selection cards reserve a header-safe top margin.
- Final point-update candidate: nonzero measurements are no longer displayed as zero. Fractional dimensions below the chosen rounding precision indicate the smallest available fraction; decimal and Scene modes use additional significant digits when necessary. Scene Unit Scale is applied once to world measurements. Junction angles offer Included (default), Turn, or Both, with actual supplementary tangent rays, duplicate right angles suppressed, and internal corner angles on stepped, grooved, compound and native curves. Smooth cubic subdivisions are not labelled as corners; explicit fillet and connected-endpoint angles remain available.
- Development milestone: direct external reference snapping and supported-version validation pending.

## 0.5.0 — Release preparation (feature-frozen)

- Consolidated 13-component catalogue, universal optional end fillets, optical Scotia, generalized steps and linked quirks.
- Native profile drawing, stable semantic HUD, manual edits, Auto Place and tangent repetition.
- Recipe schema 13 / preset format 2, legacy readers, library metadata inheritance and confirmed overwrite.
- Deterministic selected-edge paths with topology-based closure, safe planar validation and local path origin.
- Explicit path settings, native path reversal, shared/independent profile workflows and selected-only mesh conversion.
- G5: safe modifier ownership reads and selected-sweep profile transform targeting, validated by the maintainer in Blender 5.3.
- G6: native profile Preview/Render U in Sweep; preserve valid recipe authority after intentional resolution changes.
- Standalone Optimize Profile: adaptive global sampling, fixed component overrides (including straight lines), separate linked production copy and explicit rebuild.
- Original recipe schema 13, preset format 2, Commit/Recommit and native sweep engine remain unchanged.
- Maintainer production testing on Blender 5.3 confirmed the G6 cross-section and optimized-copy workflow, individual component segment adjustments, profile swapping and working UVs. Render U retained unchanged.
- Feature freeze at G6 `f165044`. Clean package validation, minimum-version smoke and publication remain release gates. See `docs/validation/0.5.0.md`.


## Curve Profile Creator — 0.4.7

### Custom Bézier Creation

- Adds **Add Custom Bézier** for direct CPC → native Blender Bézier continuation.
- Creates a native two-point Bézier seed from the endpoint opposite the selected CPC part's Edit Anchor.
- Places P0 on the CPC continuation endpoint and uses it as the custom section local origin.
- Places P1 along the source endpoint's outward tangent.
- Initializes both points with explicit collinear Blender **ALIGNED** handles.
- Enters native Blender Edit Mode when context permits so the user can immediately reshape/extrude the custom section.
- Keeps ALIGNED as a creation default only; Commit/Recommit preserves the actual later-edited handle coordinates and types.
- Prevents silent endpoint branching when the chosen continuation endpoint is already semantically connected downstream.
- Retains **Adopt Selected Blender Bézier** and reuses the same `CUSTOM_BEZIER` persistence model introduced in 0.4.6.
- Validated CPC → Bézier → CPC chaining, Edit Anchor reversal, downstream CPC continuation, Maintain Connected, Commit/Edit/Recommit and User Profile compatibility.
- Automated source gate: **55/55 tests passed**.

## Curve Profile Creator — 0.4.6

### Native Blender Bézier Integration

- Adds **Adopt Selected Blender Bézier** for bringing an existing native Blender Bézier Curve into a CPC construction chain.
- Stores native control-point coordinates, left/right handles, Blender handle types, radius, tilt, soft-body weight and spline resolution in the CPC recipe.
- Uses the first Bézier point as the custom section local origin and the last point as the exit anchor.
- Preserves native freeform editability across Commit → Edit Active Profile → Recommit.
- Integrates custom sections with CPC endpoint junctions, Maintain Connected and connected Move/Rotate behaviour.
- Preserves the user-drawn curve during adoption by rebasing the Curve datablock rigidly rather than moving constrained handles individually.
- Supports Free, Vector, Aligned, Auto and Auto Clamped native Blender handle types.
- Updates PARAMETRIC preset validation so `CUSTOM_BEZIER` recipe members remain indexable after library refresh/restart without requiring a CPC `primitive_id`.
- Retains `.cpcprofile` v1, recipe schema 11+ and transform schema 1.
- Existing 0.4.4 User Profiles remain compatible.

## Curve Profile Creator — 0.4.4

### Transform and Connectivity

- Adds one canonical complete-profile placement state for Offset X/Y, Rotation, Flip X/Y and Uniform Scale.
- Makes equivalent placement-time and post-placement transforms resolve to the same final geometry.
- Routes supported Blender `G`, `R` and `S` interactions through CPC semantic placement or construction dimensions instead of leaving raw object transforms as a second authority.
- Adds semantic component Size through placement wheel, Blender `S`, selected-part panel and viewport HUD.
- Keeps resized CPC construction components normalized at Object Scale `1,1,1`.
- Adds shared Rotation/Size pointer modifiers: Shift fine control, Ctrl snapping and Shift+Ctrl fine snapping; typed values remain exact.
- Adds committed-profile HUD Rotation and Uniform Scale controls using the canonical placement setter.
- Adds explicit **Reconnect Touching Endpoints** for metadata-only CPC junction repair.
- Persists custom User Profile library paths through CPC preferences and initializes `cpc_library.json` immediately for a newly activated library root.
- Makes 2D Sweep Caps authoritative over Fill Mode: Caps OFF uses None, Caps ON uses Both, with live updates.
- Retains Blender-supported 3D bevel-cap behaviour without forcing 2D Fill Mode identifiers.
- Preserves `.cpcprofile` format v1, recipe schema 11+, transform schema 1, PARAMETRIC/STATIC compatibility, packed restoration, profile normalization and Sweep bevel linkage.
- Release archives exclude tests, planning documents, bytecode, Git metadata and nested ZIP files.
- Automated release gate: **52/52 tests passed**.
- Production validation: CRN-4000 through CRN-4004 passed the 0.4.4 transform/connectivity matrix.

## Curve Profile Creator — 0.4.3

### User Profile Library Classification and Indexed Browsing

- Adds user-managed **Category** filtering above the existing User Profile dropdown/thumbnail selector.
- Adds **[ + ]** category creation and **Manage** category rename.
- Adds optional `cpc_library.json` library configuration so empty, custom and renamed categories persist independently of preset files.
- Keeps starter architectural categories as editable defaults rather than a fixed taxonomy.
- Adds **global Search across all categories**; while Search contains text, Category is temporarily ignored.
- Adds optional `.cpcprofile` metadata for category, tags and source provenance while retaining preset format v1.
- Adds **Edit Info** for metadata-only updates without changing geometry, recipe, matrices, preset ID or preview geometry.
- Separates the metadata index from preview loading so only the current filtered result set loads PNG icons.
- Existing 0.4.0–0.4.2 presets remain valid and appear under `Uncategorized` until classified.
- Keeps PNG thumbnail generation.
- **Edit Active Profile** prefers the directly selected committed CPC profile and synchronizes the Active Profile pointer automatically.
- Starting profile editing activates viewport draw handlers lazily when Viewport Guides is enabled.
- No intended modelling, transform, connectivity, Commit/Recommit or Sweep behaviour changes.

## Curve Profile Creator — 0.4.2

### First Extensions Platform Release

- Adds packaging and storage support for the hosted Blender Extensions platform.
- Moves the default User Profiles library to extension-managed user storage.
- Adds the public GitHub Issues URL through the manifest `support` field.
- Defers viewport draw-handler creation until CPC viewport interaction is explicitly used.
- Removes automatic migration from earlier private-development profile locations.
- Updates manifest metadata and permission descriptions for platform requirements.
- No intended geometry, editing, preset-format or Sweep behaviour changes from validated 0.4.1.

## Curve Profile Creator — 0.4.1

### Frozen Baseline Cleanup

- Declares 0.4.0 the persistence floor and removes older migration/compatibility machinery.
- Retains recipe schema 11+, preset format v1, normalized Matrix transforms, User Profiles and validated modelling behaviour.
