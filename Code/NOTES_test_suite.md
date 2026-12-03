# Test suite: wave scene

Built on `feat/test-suite`, on main since 2026-12-03. Named only (`EXTRA_SCENARIOS`): no clock, so a full run leaves it out. Suite doc: `Code/PROCESS_test_suite.md`.

## Method

Visible, this scene only:

```text
C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private\Code\sprite_venv\Scripts\python.exe C:\Users\Douglas\Pixel-Realm-Combat-Heroes-Private\Code\test_suite.py --scenario wave
```

Ctrl+E opens the menu. Ctrl+E or Esc closes it. Arrows move the row. Enter adds, spawns, or clears. Health steps by 100 and is written onto the hero at once. Spawn uses `spawn_at`. Clear uses `remove_enemies`. `SECONDS` is unset, so the window stays. `FAST_SECONDS` is 0, so a headless run ends at once. The other scenes keep their clocks.

## Log

2026-11-21: wave menu. Fake arena, no window: keys, health from 1000000 down to 100, 20 bodies inside the open floor on all four corners, clear leaves the group list, closed line shows live health, `BasePlayer.input` returns while `wave_menu_open` is set.
