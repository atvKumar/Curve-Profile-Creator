# CPC 0.5.0 — G2.2 Catalogue cleanup

Simple Scotia is a packed Cavetto wrapper (architectural_recipes.py). Classical Scotia is a distinct two-radius primitive. Hide only SIMPLE_SCOTIA from the creation palette; retain its enum, recipe, icon, editing and persistence paths until G5. Existing scene selections remain valid. The full catalogue contains 20 entries and the visible palette contains 19, plus Add/Adopt Bézier. No geometry, data schema, snapping or sweep changes.

Research candidates for G4 (not approved for implementation): Greek Beak / Hawk's Beak, three-quarter hollow/round presets, and multi-radius Scotia refinement. Quirk Bead already approved separately. References: https://theclassicalorders.com/moulding.html ; https://www.chestofbooks.com/architecture/Cyclopedia-Carpentry-Building-7-10/Greek-Mouldings.html ; https://folko.squarespace.com/blog/2021/2/15/the-three-quarter-mouldings ; https://folko.squarespace.com/blog/tag/HOLLOW . Validate current preset equivalence and legacy migration before removing internal definitions.

Test: verify 19 selectable component icons, Classical Scotia retained, old Simple Scotia load/break/recommit and G1/G2 regression. Not executed inside Blender.
