# CPC 0.5.0 — G2.1 Static icon assets

User validation of G2: snapping, floating HUD and drawing markers work; previous icons load but appear too small inside their buttons.

## Changes
- Twenty 128×128 PNGs in `icons/`, named by current component ID.
- Canonical default geometry reconstructed from the existing primitive, biarc, constructed-shape and recipe layout formulas, normalized to a 116 px maximum span (90.625% of canvas). 11.2 px antialiased stroke, opaque #303030 background and #f0f0f0 foreground; no drawn border.
- Runtime `component_palette.py` only loads static files through Blender previews. No temporary directory, rasterization, geometry sampling or icon writes at startup. Blender still decodes files and creates previews once per registration.
- Offline developer-only generator uses CPC's actual pure geometry kernels and can regenerate the assets when the catalogue changes. It was prepared from the former runtime generator; actual kernel execution and regenerated-image comparison remain to be done in the user's checkout. The initial static assets use equivalent default mathematical constructions rather than the Python kernels executed in this environment.
- Reduced button scale from 1.6 to 1.3 on both axes; native operator icon pixel size is controlled by Blender. Source resolution alone does not increase on-screen icon size. Confirm in narrow/wide N-panel.
- Two native Bézier action icons retained until G3. G4 additions not yet included. Simple Scotia and Cavetto intentionally have identical normalized shapes.
- All G2 geometry, snapping, HUD, library, persistence and sweep code unchanged.

## Verify
Install pinned checkpoint; header G2.1. Check all 20 icons, two Bézier actions, selected highlight, responsive grid, tooltip readability, missing asset fallback and re-enable cleanup. Re-run tests/g1_palette_smoke.py and previously validated workflows. No Blender runtime validation here.

## Catalogue

![LINE](../../icons/LINE.png) ![OVOLO](../../icons/OVOLO.png) ![CAVETTO](../../icons/CAVETTO.png) ![TORUS](../../icons/TORUS.png) ![CYMA_RECTA](../../icons/CYMA_RECTA.png) ![CYMA_REVERSA](../../icons/CYMA_REVERSA.png) ![CHAMFER](../../icons/CHAMFER.png) ![V_GROOVE](../../icons/V_GROOVE.png) ![REBATE](../../icons/REBATE.png) ![SINGLE_STEP](../../icons/SINGLE_STEP.png) ![DOUBLE_STEP](../../icons/DOUBLE_STEP.png) ![OVOLO_FILLETS](../../icons/OVOLO_FILLETS.png) ![CAVETTO_FILLETS](../../icons/CAVETTO_FILLETS.png) ![CYMA_RECTA_FILLETS](../../icons/CYMA_RECTA_FILLETS.png) ![CYMA_REVERSA_FILLETS](../../icons/CYMA_REVERSA_FILLETS.png) ![FASCIA_OVOLO_FILLET](../../icons/FASCIA_OVOLO_FILLET.png) ![FASCIA_CAVETTO_FILLET](../../icons/FASCIA_CAVETTO_FILLET.png) ![NOSE_COVE](../../icons/NOSE_COVE.png) ![SIMPLE_SCOTIA](../../icons/SIMPLE_SCOTIA.png) ![CLASSICAL_SCOTIA](../../icons/CLASSICAL_SCOTIA.png)

