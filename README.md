# Curve Profile Creator 0.6.1 Dev 9

Create architectural mouldings in Blender, arrange profiles into reusable assemblies and sweep them along mesh edges or curves. CPC preserves editable construction data so you can revise the section after placement.

**Blender 5.2 or newer** · GPL-3.0-or-later · Development build

## Testing door and window trim

For a new sweep from mesh edges, choose Auto Planar. Select the two jambs and the head. Leave the bottom open. CPC uses a 2D path in the wall plane, with Vector handles at the turns. Points along straight runs are removed from the generated curve only. Nonplanar runs still use 3D.

For an existing straight-edged CPC sweep, select it in Object Mode and choose Sweep → Straighten + Miter. This rebuilds the path through its control points. Avoid using it on intentional arcs. Custom radii, tilt and taper must be reset first. Inspect the facing after conversion, especially on closed paths.

With Viewport Guides enabled, the Assembly and Sweep tabs show gold +X and mint +Y at the start of a selected planar sweep. Match them to the arrows at the assembly origin. A circle with a dot points toward you and a cross points away.

Open Edit Assembly from its sweep, active profile or the only assembly in the scene. Pan with the middle mouse button or drag empty canvas space. Hover to highlight and click repeatedly to cycle overlapping members. With nothing selected, G, R and S act on the member under the pointer, or the whole assembly over empty space.

## From a profile to a window surround

1. In **Build**, place the components of a casing. Drag the viewport handles, use Shift for fine movement or Ctrl for grid snapping, and press Enter to confirm. Commit the profile.
2. In **Assembly**, choose **New Assembly**, add the casing and place a second profile beside it. Use G, R and S to move, rotate and scale. Press A to switch between the selected member and the whole assembly. Set the sweep origin and preview the output. Guide boards help with alignment and stay out of the sweep.
3. Commit the assembly to create one native multi-spline section. Save it in **Library** for reuse. Recommit after editing to update linked sweeps. Check caps where outlines touch or overlap.
4. In **Sweep**, save the sides and top of a window as one edge set and the sill as another. Assign the assembly to the surround and a separate profile to the sill. Use **Sweep Checked** to create both paths. Refresh saved edge sets after changing mesh topology.

## Editing and snapping

Use **Edit Handles** or **Curve Options** on a placed component. Drag a handle to adjust the shape. Enter confirms and Esc cancels. Bézier profiles use 32 subdivisions. Fullness ranges from 0.05 to 12. At either end of the Cyma bias range, one lobe disappears. Move Bias back toward the middle to restore it.

For an existing connected planar outline, use F3 and search for **CPC: Convert Curve to Profile**. This works on native Bézier or poly curves. Review the reconstructed parts before committing.

## Install

Install the built extension ZIP via Blender Preferences → Get Extensions → Install from Disk. In the 3D View, open the N sidebar and choose Profile. Use the installable extension ZIP. GitHub source archives include development files.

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

Use the profile and assembly filters to browse saved sections. The preview shows width, height, closure and the component or member count. In **Preferences → Add-ons → Curve Profile Creator**, choose a shared library folder and display units. Leave the folder blank for default storage. Display units do not resize the model.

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

- Development build
- [0.5.0 validation record](docs/validation/0.5.0.md)
- [0.5.0 build and submission checklist](docs/releases/0.5.0-build.md)
- [Changelog](CHANGELOG.md)
- [Architecture](ARCHITECTURE.md), [Design decisions](DESIGN_DECISIONS.md), [Roadmap](ROADMAP.md)
- [Historical 0.4.7 guide](docs/history/0.4.7-user-guide.md)

License: GPL-3.0-or-later. Report issues at [GitHub Issues](https://github.com/atvKumar/Curve-Profile-Creator/issues).
