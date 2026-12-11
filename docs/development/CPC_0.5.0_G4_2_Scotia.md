# CPC 0.5.0 — G4.2 Compound Optical Scotia

User requested Compound Optical instead of Greek Beak. This checkpoint
implements it ahead of the remaining G4 catalogue/Step/Quirk work.

## Construction
Existing Scotia palette entry and CLASSICAL_SCOTIA semantic ID are retained.
New creation defaults to Compound Optical; older records without scotia_mode
remain Classical, with circular/fullness modes intact. Single native Bézier
object, three cubic spans, four interpolated points. Clamped chord-length C2
spline, two unknown derivatives solved by 2x2 linear systems. Horizontal
endpoint derivatives, independent tension. No SciPy or new runtime dependency.

Defaults at H=30mm: projection=7.5mm, P1=(3.21,0.87)mm,
P2=(-2.70,26.52)mm, start/end tension .95/.75. Both X signed; Y ordered
with small height-relative minimum separation. Tensions .05–2.0.
Uniform resize scales signed coordinates but not tensions. No arbitrary
10mm Y limit. Nondegenerate but visually undesirable shapes are allowed;
sampled inflection/reversal/stationary warning, not guaranteed fairness.

## Interaction
W projection, H height, D cycles P1 X/P2 X, F cycles P1 Y/P2 Y,
L cycles start/end tension (dimensionless). Shift fine, typed numeric
and signed X supported. Both pre-placement and E semantic HUD. N-panel
controls before/after placement; no draggable viewport points yet.
Coordinates absolute component-local lengths; changing height alone may
clamp Y to fit, uniform size scales everything. Single icon retained.
Full gesture snapshots support cancel. N-panel point ordering may clamp P1.

## Persistence and test
Primitive options passed through packed recipe evaluation, create, refresh,
live update, controller serialization and restore. Missing mode defaults
Classical, no schema migration implemented yet. Native Bézier optical
construction, not three exact radii or G2 guaranteed at external junctions.
Test file tests/g4_scotia_optical.py validates internal C2, defaults, scale,
point limits and legacy layout. Blender test: placement, negative X,
zero-crossing scrub, tension entry, cancel, mode switching, connected
edits, Commit/Reopen/Recommit, library roundtrip, legacy and G3 regression.
No Blender runtime execution performed here.
