# Ice fog — same-map wrap ordeal

Status: core + combat-validation scene on `feat/ice-fog-combat`. Frostreach content still later.

Related: package `Code/ice_fog/`, shim `Code/ice_lost_fog.py`, wind lines `Code/dialogue/content/wind_whispers.json`.
Suite: `Code/PROCESS_combat_validation.md` (default in-game test). RTS `ice_fog_walk` is not the suite.

---

## Goal

Prove two **same-layout** “stuck in fog” behaviors before any Frostreach content work:

1. **Wrap mode** — defined circle; while tangled, rim exits teleport to the opposite side; escape is separate.
2. **Sequence / pads** — wrap containment plus Zelda direction sequence or ordered rim pads to escape.

Forget for this pass: dedicated pocket level, `start_map` neighbor swaps, multiplayer, pads/sequence in the combat scene, cooler fluid tint.

---

## Method

Combat validation scene (black floor, magenta walls). Not in a full combat run:

```
python combat_validation.py --scenario ice_fog
python combat_validation.py --scenario ice_fog --headless
```

From `Code/` in the `feat/ice-fog-combat` worktree. Circle `r≥240`. Dense volume fog via reusable `ice_fog.fluid_fog.FogFluidDrip` → `GpuFluidSmoke.queue_splat` (cool grey-blue palette, low curl/buoyancy; high gain so visibility is compromised). Heavy snow + high wind still forced. One `ice_ghost` attacks. Walk out of the yellow circle to wrap; wind whisper uses the conversation panel.

Fog look tuner (GPU window, on-screen menu):

```
python -m ice_fog.fluid_fog_tuner
```

Same pattern as SettingsMenu (legion_ui steel bars). M opens/closes the options panel
(hint on screen when closed). Volume rows first (Smoke volume, splat size/count, drip interval).
Up/Down select, Left/Right change. Space refill, Backspace clear, P print, Esc quit.
Fog on the left; options panel on the right.

Toy playground (not the suite):

```
pytest tests/test_ice_fog_play.py
```

---

## Exit criteria checklist

- [x] Core math + wrap mode covered by pytest (`tests/test_ice_fog_geometry.py`, `tests/test_ice_fog_ordeal.py`).
- [x] Sequence mode covered by pytest.
- [x] Pad-order escape covered by pytest.
- [x] Whisper stub / panel variant covered by pytest (`tests/test_ice_fog_whisper.py`).
- [x] Optional debug play scene (`tests/test_ice_fog_play.py`, CLI-gated).
- [x] Combat validation scene `ice_fog` (`EXTRA_SCENARIOS`; `--scenario ice_fog`).

## Next (not this pass)

- Hook into a real ice layout / Tiled region.
- Pads/sequence modes in the combat scene (keys like water_hole).
- Cold, ghosts, larger-than-screen region, minimap lie.
