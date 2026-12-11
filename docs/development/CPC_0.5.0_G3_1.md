# CPC 0.5.0 — G3.1 Open Draw Profile prototype

G2.3 large gallery reported working. User requests large-only; removed toggle
and compact gallery. Static PNGs, 19 visible components, legacy Scotia intact.

## Draw Profile
A modal operator using transient line/tangent-arc spans, existing G2 fixed
HUD, shared semantic snap resolver and grid. Frozen world XY drawing plane at
3D cursor Z for session. No scene objects, IDs or build session mutations
during drawing; one native open CUSTOM_BEZIER on Finish, using legacy
point/handle payload and CPC ownership/connection metadata. No persistent
segment types. Starts with line or existing endpoint/tangent direction.
Explicit endpoint/midpoint snaps only on first/final point persist; intermediate
snap hits are positional. Occupied endpoints are excluded from new branches.
Axis and typed chord override semantic connections where targets differ.
Typed numeric is chord length, not arc length; no rounding of typed chord.
L/A switch, X/Y axis toggle, Backspace undo, Enter finish (typed Enter accepts
the current span), Esc/RMB cancel. C closure deferred: existing serializer
rejects cyclic curves. Free handles preserve exact cubic data and deliberate
corners. Circular cubic spans approximate the analytic arc, <=90 degrees.
Existing Add/Adopt Bezier retained as fallback until Draw validated.
No new data schema, G4 or sweep changes in this checkpoint.

## Test
Run tests/g3_draw_math.py in ordinary Python. In Blender: start free/attached,
line->arc->line, both arc directions, arc->arc, typed metric/imperial chord,
X/Y, grid, endpoint/midpoint, undo, cancel, click HUD without placing points,
commit/reopen/recommit, check native handles and legacy library/sweep workflows.
First arc requires tangent; close not enabled. No Blender execution here.
