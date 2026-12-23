# Curve Profile Creator 0.5.1

Curve Profile Creator (CPC) is a Blender Extension for constructing, editing, committing, saving, reusing and sweeping architectural profile curves. It combines semantic architectural geometry and native Bézier editing with Blender's native bevel-object sweep.

**Compatibility:** Blender 5.2.0 or newer; the 0.5.0 production workflow was validated on Blender 5.3. The 0.5.1 candidate has automated background regression coverage; interactive supported-version and clean-install verification remain release gates.

**Data compatibility:** Recipe schema 13 (reads 11–13), .cpcprofile format 2 (reads 1–2), transform schema 1.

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
