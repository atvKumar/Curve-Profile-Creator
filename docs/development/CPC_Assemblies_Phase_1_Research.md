# CPC Assemblies • Phase 1 research notes

28 December 2026 · Dev 5a source review · Companion to the Phase 1 plan

**Recommendation.** Retain one editor, one portable assembly definition and one native multi-spline output for ordinary shared-path sweeps. Keep a record of which member owns each output spline. This lets CPC handle independent pieces, holes and guide boards even when they occupy the same space.

## The first cornice

Use two mouldings and a temporary board. Mark the wall–ceiling intersection as the assembly insertion point. Move the crown by its back endpoint onto the board. Track horizontally from the crown’s bottom edge and vertically from the board face to place the bead. Enter a small reveal. Close the crown against the board, hide guides and save the assembly. Load it into a fresh scene, change one moulding and confirm that the wall–ceiling point has stayed on the sweep path.

This example exercises the highest-value decisions together. The following recommendations are proposals for testing.

## 1. Make positioning predictable

- **Pick the moving point first.** During Move, offer Blender’s familiar Set Snap Base interaction. A moulding can be grabbed anywhere, then positioned using its actual endpoint. Changing this temporary point must leave the assembly origin unchanged.
- **Keep a reference after leaving it.** Mark up to two targets. Show temporary horizontal and vertical guides from those targets. Allow their intersection as a snap point even if there is no geometry there. Remove guides at the end of the move. No persistent constraint graph.
- **Differentiate three kinds of contact.** Label a true endpoint, the edge of a dotted box and an actual board face differently. A box corner can be in empty space. A rotated board’s face is a finite segment. Show a distinct extension guide if projecting outside it.
- **Preserve reveals.** After snapping, allow a signed distance along the chosen axis. Test moving 0.5 mm away from a target without reacquiring it. Retain the proposed screen-space pick/release thresholds as experimental values. Respect typed input even while near a snap.
- **Freeze the datum.** Capture the assembly-local point selected as the origin. A wall and ceiling intersection can lie outside the profile. Editing a member, deleting a guide or changing the bounding box must not silently move this point. Offer explicit re-picking. Show the path crosshair in Preview Output.

### Sources and limits

[Inkscape snap.h source](https://inkscape.gitlab.io/inkscape/doxygen/snap_8h_source.html) separates pre-snap feedback, free snapping and constrained snapping. [Blender 5.3 Transform Modal Map](https://docs.blender.org/manual/en/5.3/modeling/transform/modal_map.html) gives the interaction precedent for a temporary snap base. [AutoCAD object snap tracking](https://help.autodesk.com/view/ACD/2027/ENU/?guid=GUID-665DC37F-8C3E-414A-9369-72A13C0BE07A) describes tracking from acquired points. [Revit family origins](https://help.autodesk.com/cloudhelp/2024/ENU/Revit-Customize/files/GUID-5EEEBD08-97D9-4353-BF24-2D2B9BC8EF09.htm) and [DXF block base points](https://ezdxf.readthedocs.io/en/stable/blocks/block.html) support the insertion-point model.

Bier and Stone, [Snap-Dragging](https://www.cs.columbia.edu/~feiner/courses/csw4170/resources/bierStoneSIGGRAPH86.pdf), SIGGRAPH 1986, describe alignment objects for precise construction. Baudisch and colleagues, [Snap-and-go](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/CHI05-SnapAndGo.pdf), CHI 2005, address the difficulty of placing objects near an alignment. Test the problem with small architectural reveals before considering their alternative pointer behaviour.

## 2. Validate only the proposed closure

A backing line or corner can cut across a concave moulding. Preserve the authored cubic spans and check each new segment against the original and against the other returns.

1. Work in member-local coordinates. Use existing cubic extrema to reject spans whose bounds cannot meet the return. Keep screen pick distance separate from model tolerance.
2. For candidates, test the signed distance of the Bézier controls to the return’s supporting line. Controls strictly on one side exclude a crossing. Otherwise subdivide or isolate roots and verify that each contact lies on the finite return. Check tangencies and collinear overlaps explicitly.
3. Accept the intended shared endpoints. Collapse redundant zero-length returns. Highlight unintended contact, overlap or crossing. If numerically uncertain, keep the last valid outline and identify the affected return. Changing preview resolution must never change the verdict.
4. Test a tight cove, reflected profile, almost tangent return, tiny fillet, coincident endpoints, reversed spline order and a backing line through the profile. Preserve the original when closure is disabled.

Sederberg and Nishita, [Curve intersection using Bézier clipping](https://www.sciencedirect.com/science/article/pii/001044859090039F), 1990, provides the clipping reference. The [geometric intersection guide](https://bezier.readthedocs.io/en/2024.6.20/algorithms/geometric-curve-intersection.html) explains subdivision and bounds. Shewchuk’s [robust predicates](https://www.cs.cmu.edu/~quake/robust.html) address fragile orientation tests for nearly collinear points. Robust orientation by itself cannot certify a cubic intersection.

## 3. Preserve member ownership through the sweep

Record member ID, source spline index and generated return spans when assembling the output. Preserve the grouping of multiple contours from the same source. A closed outline inside another member may be an independent inlay. An inner outline belonging to the same hollow profile may be an intentional void. Geometry alone cannot decide this.

**Default** — retain separate splines in one native bevel object, with caps off for initial preview. When caps are requested, check for open, touching, intersecting or nested contours. Identify the affected members. If independent caps are needed, offer separate member sweeps in a later milestone. Do not silently merge outlines or imply that separate sweeps remove intersecting material.

### Local cap experiment

Blender 4.3.2 background, Dev 5a geometry.create_sweep_path, straight path from (0,0,0) to (0,5,0), Poly unit squares in the profile XY plane. Both 2D and 3D path settings produced the same results. Total cap area is the sum of evaluated polygon areas with absolute Y normal above 0.99, across both ends. Values are in square Blender units.

| Section layout | Combined cap area | Sum if independently capped |
| --- | ---: | ---: |
| Two unit squares, X offset 2 | 4.0 | 4.0 |
| Two unit squares sharing an edge | 3.0 | 4.0 |
| Two unit squares, X offset 0.6 | 2.4 | 4.0 |
| Unit square containing centred half-size square | 1.5 | 2.5 |
| Same nested case, inner winding reversed | 1.5 | 2.5 |

Independent totals use measured single-square controls of 2.0 and 0.5. A hollow outer square should yield 1.5 across both ends. Two independent pieces should yield 2.5. Reversing the inner direction did not change the measured cap area. For overlapping members the independent sum counts both surfaces. It is not the area of a Boolean union.

These tests measure cap area only. They do not certify manifold topology, normals, UVs or performance. Repeat on Blender 5.2 and 5.3 with actual Bézier mouldings, straight and bent paths, mirrored members and exported meshes. Keep caps disabled for open members unless explicitly supported.

[Blender Fill Curve source](https://github.com/blender/blender/blob/main/source/blender/nodes/geometry/nodes/node_geo_curve_fill.cc) evaluates curve group IDs before filling. The [5.2 node manual](https://docs.blender.org/manual/en/5.2/modeling/geometry_nodes/curve/operations/fill_curve.html) illustrates grouping. This is a design reference for a future fallback. It does not expose a grouping input on the native bevel object.

## 4. Keep library copies independent

- Save the editable definition, origin, units, guides, member placement and closure settings. Regenerate the output curve and thumbnail. Omit scene path references.
- Store repeated profile definitions once per preset, with each occurrence carrying its own ID and transform. If one member’s geometry is edited, separate its data before writing. Preserve a multi-contour member as one definition.
- Test two assemblies loaded from the same file, two uses of the same profile, a missing source library, absent thumbnails, scene unit changes and an interrupted update. Confirm that editing one occurrence leaves the other three unchanged.
- [Blender Asset Browser](https://docs.blender.org/manual/en/4.5/editors/asset_browser.html) distinguishes append, reuse and link. Default assembly loading should behave like an independent append.

## 5. Dev 5a code review

| Existing module | Decision |
| --- | --- |
| size_tools.py | Reuse analytic cubic bounds. Transform the controls before evaluating extrema in the requested frame. |
| viewport_overlay.py | Retain region-scoped overlays. Verify cancellation when the floating window closes. |
| user_profiles.py | Reuse atomic JSON writes and thumbnail replacement. Extend the profile-only file scan with type-specific readers. |
| geometry.py | Retain one native bevel reference. Keep the generated object stable on recommit. |
| profile_optimizer.py | Current optimization requires Bézier splines and source recipe matching. Do not promise assembly optimization for Poly, repeated spans or generated returns until ownership mapping is tested. |

**Readiness decision.** Proceed to a small interaction prototype only after agreeing on snap-base selection, temporary guides, the fixed insertion point and cap warnings. Leave full constraints, custom triangulation and a second sweep engine outside Phase 1. No third-party implementation was copied or dependency selected. Recheck the exact version and licence before adopting external code.
