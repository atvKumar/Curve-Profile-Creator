# CPC 0.5.0 G4.2.1 — Direct placement controls

User validated Compound Optical Scotia shape, requested direct keyboard control
of both XY points and tension, independent fillet placement edits and flips.

- Scotia W/H projection/height, D/F P1 X/Y, J/K P2 X/Y, L/T start/end
  tension. Direct selection during placement and E semantic editing.
  Signed and factor handlers unchanged. Switch from a mouse-adjusted field
  directly to another; typed input must first be accepted with Enter.
- Fillet recipes F start (both if linked), J end (automatically unlinks when
  value changes), Q equal toggle; newly created scene settings default to
  independent lengths. Fascia recipes F start fascia, J end fillet (H remains
  a fascia alias). G/B independently cycle start/end local direction through
  -X,+Y,+X,-Y,Tangent; Shift reverses. Custom angle remains in panel.
- Placement HUD uses separate shortcut lines, actual direction labels.
  Bind placement projection/snap and HUD to the VIEW_3D WINDOW region even
  when invoked from N-panel. Existing draw modal supplies its own region.
- Packed dimension cancel restores full captured parameter dictionary.
- Existing geometry, icons, Scotia solver and persistence unchanged.
- Quirk Bead remains pending; no catalogue changes.

Test tests/g4_direct_controls.py (pure). Blender runtime checks still required:
place from N-panel, check HUD, type all eight Scotia keys, negative X,
tension, field switch and cancel; F/J unequal lengths, Q, G/B, Shift reverse,
auto align on/off, end anchor, commit/reopen. In E, use J for end fillet when
Equal Fillets off. G/B/Q are placement shortcuts; placed directions are
edited via N-panel. No runtime Blender validation performed.
