# Curve Profile Creator — Changelog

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
