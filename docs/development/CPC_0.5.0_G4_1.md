# CPC 0.5.0 — G4.1 Directional extensions

G3.1 Draw Profile user-reported working. Large gallery retained unchanged.
This checkpoint introduces one shared layout mechanism for the six existing
Ovolo/Cavetto/Cyma fillet/fascia recipes, without changing their child counts.

New placement defaults: start -X, end +X (outward directions in packed
component-local XY, not world axes). Each side independently supports ±X,
±Y, tangent or custom angle. Custom angles measured from +X. Existing
independent lengths / Equal Fillets preserved; repeated F cycles independent
fillet dimensions during placement. Fascia length remains separate.
The core start tangent defines the canonical +X reference, matching the
legacy packed frame. Changing direction does not rotate or deform the core
relative to that frame. Hard corners allowed. The distal start is local zero.
Live edits reuse existing anchor-aware junction propagation with residual
turn correction including the preceding intrinsic tangent change. Explicit
reflection correction for XY flips. Legacy recipes without direction fields
retain tangent/tangent layout. New fields stored in existing recipe parameter
dict; no new schema number or destructive migration.

Four static PNG assets revised for opposite-facing fillets; Cyma defaults
already had opposite horizontal extensions, so their assets are unchanged.
PNG shapes constructed from corresponding analytic defaults; developer-only
offline generator updated for regeneration from actual Python geometry kernels.

Limitations: no enable/disable per end yet, no new variable topology, no
catalogue consolidation or Greek Beak/Step/Quirk Bead in this build. Existing
six packed IDs retained; generalization to all core curves deferred to new
data contract. N-panel direction controls before and after placement; no
new viewport shortcut for direction. Legacy writer/reader remains in place.
No Blender runtime tests or Python kernel execution performed here.

Verify: each of six packed tools, opposite ends and all custom directions,
unequal lengths, selected-child anchors at either end, rotation/flip, live
dimension changes, internal/external endpoint connections, Commit/Reopen/
Recommit, saved library roundtrip, old tangent recipe load, Draw Profile
and G2 regression. Pure test file tests/g4_directional_extensions.py.
