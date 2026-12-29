# Curve Profile Creator 0.6.0 (development candidate)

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


Curve Profile Creator (CPC) is a Blender Extension for constructing, editing, committing, saving, reusing and sweeping architectural profile curves. It combines semantic architectural geometry and native Bézier editing with Blender's native bevel-object sweep.

**Compatibility:** Blender 5.2.0 or newer; the 0.5.0 production workflow was validated on Blender 5.3. The 0.5.1 candidate has automated background regression coverage; interactive supported-version and clean-install verification remain release gates.

**Data compatibility:** Recipe schema 13 (reads 11–13), .cpcprofile format 2 (reads 1–2), transform schema 1.

## 0.5.2 Dev 5a — Bézier placement

- Click or press Enter to fix placement. Drag either handle repeatedly. Shift gives fine movement and 1/2 selects the preferred handle when controls overlap. Enter confirms. Esc or right-click discards the preview.
- Bézier Profile uses 32 subdivisions for preview, viewport and render. Native committed profiles containing this component use 32 across the profile, including other spans in the same spline. Sampled output and Optimize Profile retain their own settings.
- Automated checks passed for placement events with simulated projection, live handles, cancellation, confirmation, and native resolution. Blender 4.3.2 background only. Interactive Blender 5.2/5.3 checks remain open.

## What's new in 0.5.2 Dev 4

- New **Bézier Profile** palette component: one native cubic span, two endpoints, chord and four signed handle offsets (local Start X/Y, End X/Y). No P1/P2, fillets or tension values. Scotia remains unchanged.
- During placement, use W for chord and D/F/J/K for Start X/Y and End X/Y, with live handle guides. After placement, select the component and click **Edit Handles** or search F3 for **CPC: Edit Bézier Handles**. Drag either handle freely in local XY; Shift for fine movement. For overlapping handles, 1 selects start and 2 selects end. Enter accepts, Esc restores.
- Handle-only edits keep both endpoints and endpoint-connected parts fixed; midpoint-hosted attachments follow the deformed curve as before. Standard flips, resizing and recipe persistence remain available. CPC Trim/Split uses exact cubic subdivision for the new component.

## What's new in 0.5.2 Dev 3

- Fixed F3 discovery of **CPC: Convert Curve to Profile**. Also accessible through the 3D Viewport Object menu in Object Mode; no sidebar controls added.

## What's new in 0.5.2 Dev 2

- Hidden F3 command **CPC: Convert Curve to Profile**. Import an outline as a native Blender Bézier or Poly Curve, place it at the correct physical scale in world XY, select one connected outline (Object Mode), and run the command. Commit or discard any existing CPC build first.
- Automatically reconstructs editable Lines, circular Ovolos, Cavettos and Torus components with inferred chord, depth and orientation; consecutive circular spans may be merged. Other shapes retain their original cubic handles as Custom Bézier components. Fit Sampled Arcs optionally recognizes densely tessellated circular CAD segments; disable it to retain all straight segments.
- Fit Tolerance controls the sampled fit accuracy, subject to a conservative relative error and tangent/turn checks. It is not a proof of exact analytic equivalence. Hidden original source geometry is retained and can be unhidden in the Outliner; turn off Hide Source to compare directly. Conversion creates a new connected CPC build, ready for component editing and Commit Profile.
- Works on one connected open or closed chain of selected plain curves, including multiple touching splines/objects. Does not import CAD/PDF files itself, process a whole catalogue at once, or infer compound moulding families automatically. Convert NURBS or meshes to suitable native Curve outlines first; rotate non-XY outlines into XY. Rejected or failed conversions do not replace the source.

## What's new in 0.5.2 Dev 1

- Seven application-based starter categories: Cornice & Ceiling, Skirting & Baseboard, Door & Window, Wall & Panel, Columns & Pilasters, Cabinet & Furniture, General & Custom.
- Previous starter names resolve to the new categories; their old classification is retained as a searchable tag. Existing presets and the registry are not rewritten on browsing. Custom categories remain available. The old ten starter names are compatibility aliases, not separate categories.
- Edges & Transitions and Lighting are intentionally not default categories.

## What's new in 0.5.1

- Duplicate, flip, mirror and detach individual components or open chains; use native Blender transforms to fine-tune placement.
- Set custom fillet angles while placing or editing, with precise angular adjustment.
- Hidden F3 commands: CPC: Paste Polygon Size (Shift+Alt+P) and CPC: Fit Profile to Size (Shift+Alt+F) for pasted dimensions and proportion-preserving component/profile fitting.
- Draw Profile supports click-drag Bézier handles; CPC: Insert Curve Point supports native span insertion and explicit parametric Trim/Split on supported components.
- Live read-only drafting dimensions: actual spline length, width/height rulers, verified circle radius and sweep, and junction angles. Choose Included (default), Turn or Both; choose metric, decimal or fractional imperial display. A nonzero value below fractional precision is shown as less than the smallest available fraction. Dimensions respect Blender Scene Unit Scale.
- Multi-selection summary includes each selected curve and the unrounded total spline length, with header-safe display placement.

## Highlights from 0.5.0

- Architectural component catalogue with optional end fillets, optical Scotia, configurable steps and linked quirks.
- Native drawing, Auto Place, tangent repeat, contextual dimension editing and semantic transforms.
- Library categories, metadata, reusable editable recipes and confirmed preset overwrite.
- Native sweeps from selected mesh edges or existing curves, deterministic path extraction, 2D/3D handling, path reversal and shared/independent profile workflows.
- Independent cross-section and path resolution controls.
- Non-destructive optimized profile copies, adaptive sampling and optional component-level segment overrides for real-time topology.

## Install

Install the built extension ZIP via Blender Preferences → Get Extensions → Install from Disk. In the 3D View, open the N sidebar and choose Profile. Use a properly built extension package, not an unvalidated source archive for store submission.

## Build a profile

1. Open Build; choose a basic, constructed or architectural component.
2. Set dimensions, anchor and orientation; place components. Auto Place and tangent repetition speed up connected construction. Shift+R is the default repeat shortcut.
3. Select a component and use E or Manual Edit Selected for dimension changes. Maintain Connected Parts keeps connected endpoints together. Use the opposite Edit Anchor endpoint for Add Custom Bézier continuation.
4. Use native Bézier Edit Mode to shape freeform sections. Existing Blender Bézier sections can also be adopted.
5. Commit Profile. Preserve Bézier retains native control points and handles; sampled commit is available separately.
6. Edit Active Profile and Recommit to revise a committed parametric profile without replacing its object identity.

### Dimensions

Enable the ruler icon at the top of the Profile sidebar (or F3 → CPC: Dimensions).
Select one curve for its length and optional W/H and junction dimensions, or
select multiple curves for a list and combined length. Junction **Included**
uses the angle between adjoining rays (180° at a smooth continuation);
**Turn** uses the change of direction (0° at a smooth continuation).
**Both** shows the two supplementary sectors except where both readings
are 90°. This does not change the central sweep of a circular core.
Check Scene Properties → Units → Unit Scale if physical readings differ from
the expected model size. Switching display units never rescales geometry.

## Library

Save Profile Preset in Library. An authoritative editable CPC recipe is stored as a PARAMETRIC preset; a curve without a verified recipe is stored as STATIC. Use categories and metadata to organize reusable profiles. Confirm overwrite only when deliberately replacing the source preset. Loaded profiles and independent copies get distinct identities.

## Sweep

1. Select the profile in Sweep.
2. In mesh Edit Mode, select edges and use the sweep operation; alternatively select a separate curve in Object Mode and Apply Profile to Curve.
3. Auto mode uses 2D for horizontal coplanar mesh selections, otherwise 3D. Explicit 2D rejects nonplanar input. Original source mesh is retained.
4. Path settings include mode, caps, twist, resolution and optional Smooth by Angle. Read Selected Settings copies the selected path's settings into the panel; Apply Path Settings applies them to the path. Reverse Path reverses the sweep.
5. Selected Sweep Profile Transform affects the actual bevel profile and all its users. Make Profile Independent isolates the selected sweep before changing its profile. Convert Sweep to Mesh converts only the selected CPC sweep.

### Cross-section resolution

Profile Preview U controls the native Bézier profile's viewport evaluation; Profile Render U is the native render-resolution setting (0 follows preview). Render evaluation can differ from viewport evaluation; a bevel-dependency render-specific comparison has not been recorded. Path Resolution is separate. Both profile resolution values are shared by every sweep using that profile. Make Profile Independent first when necessary. The controls do not alter POLY vertex counts. Recommit uses the existing construction defaults.

### Optimize Profile

Use this separate section to create production geometry without modifying the editable master.

1. Select an original committed Bézier CPC profile or a sweep using it.
2. In Sweep → Optimize Profile, choose Create Optimized Copy.
3. Adjust Global Resolution (1–24). Lower values reduce complexity; higher values preserve more detail. Straight monotone components default to two endpoints.
4. Expand Component Overrides if needed. Zero inherits the global value; 1–256 specifies intentional subdivisions. A wholly straight component uses that count along its entire length; curved components use the count per cubic Bézier span. This can add topology to a long straight section for UV editing or baking.
5. Confirm to create a separate native POLY profile. Existing sweeps are not reassigned automatically. Use the new profile for new sweeps or choose it as the Bevel Object on an existing curve in Blender's Object Data Properties.
6. Select the optimized copy and choose Rebuild Optimized Copy after editing/recommitting the original. Rebuild retains the copy's object identity and own placement, and updates its consumers.

The original construction recipe, connections and existing profile geometry are not modified by the optimizer. Source links and settings persist in the .blend. Exporting an optimized copy as a library preset saves static geometry rather than the source relationship.

Maintainer testing on Blender 5.3 confirmed optimization, component-level adjustment, native bevel-object swapping and working UVs. Native generated UVs are not rewritten; exact UV equivalence for every topology/path is not guaranteed. Verify production UVs before baking/export. Stale or ambiguous source recipes are rejected rather than silently reconstructed.

## Documentation and release

- [Release notes](docs/releases/0.5.0.md)
- [Validation record](docs/validation/0.5.0.md)
- [Release build and submission checklist](docs/releases/0.5.0-build.md)
- [Changelog](CHANGELOG.md)
- [Architecture](ARCHITECTURE.md), [Design decisions](DESIGN_DECISIONS.md), [Roadmap](ROADMAP.md)
- [Historical 0.4.7 guide](docs/history/0.4.7-user-guide.md)

License: GPL-3.0-or-later. Report issues at [GitHub Issues](https://github.com/atvKumar/Curve-Profile-Creator/issues).
