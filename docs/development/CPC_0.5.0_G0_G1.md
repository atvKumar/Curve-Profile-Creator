# CPC 0.5.0 — G0/G1 development checkpoint

Specification: CPC_0.5.0_UI_Component_Data_Architecture_Development_Spec_v1.1 (7 Dec 2026).
Baseline: master commit `af67320c3998b52fa70cbe0d7c0c91f02a2acf28`, extension 0.4.7, min Blender 5.2.
Implementation branch: `dev/0.5.0-ui`. The historical `dev/0.5.0` branch has diverged and contains assembly planning documents; leave it intact.

## Scope
G0: exact baseline identified and isolated. Baseline Blender regression execution, default geometry/recipe captures and authentic legacy schema 11/12 fixture inventory are still pending.
G1: first native UI prototype. Build/Library/Sweep tabs; all 20 existing component IDs exposed without category navigation, plus native Add/Adopt Bézier actions. Geometry-derived previews are generated in memory on registration using existing kernels; no scene object creation, external dependencies or image files. Icons show canonical default geometry, not dynamically altered dimensions. Text fallback if preview creation fails. Existing Place button and selection defaults retained. Tab preference is user-scoped with scene fallback. Old geometry/recipe/sweep operators and manifest are unchanged. The header identifies the development target; this is not a 0.5.0 release.
G2–G5: not implemented. Do not advance to schema-changing work before agreeing the new data contract. JIT and assemblies remain deferred.

## Validation
Static connector source comparison found no removed CPC operator identifiers from ui.py. No Blender executable is available in the coding environment. The following are pending in the production build:
- Install in an isolated test Blender profile; use a fresh file. Run tests/g1_palette_smoke.py after enabling the extension (see script docstring). Expected: all 20 generated previews and ID routing metadata valid.
- Check Build/Library/Sweep tabs; narrow/wide sidebar; icon readability/selection highlight/tooltips; all existing native operations remain reachable.
- Place each component and compare actual geometry, parameters and connections with 0.4.7. Test Add/Adopt Bézier, edit, Commit/Recommit, Cancel, library load/save and native edge/curve sweep. Verify no data migration or changes to geometry in this gate.
- Switch scenes, reopen file, disable/re-enable extension; ensure preferences and preview resource cleanup. Check error console.
- Capture screenshots and record Blender version, failures and feedback. G1 passes only after these checks.

No master or existing historical development branch was modified.
