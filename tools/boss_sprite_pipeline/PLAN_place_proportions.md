# Plan: `proportion` + `anchor` (place by sizes)

Locked 2026-11-27 with the user. Built 2026-11-28 with the decisions below; STRUCTURE_rigging.md changed first. Log and numbers:
PROCESS_rigging.md, 2026-11-28.

## Rule

One size-adapt process for limb ends and root:

1. **Base** — multiply the stick offset (all trunk axes) by `his[base] / stick[base]`.  
2. **Corrections** — for each entry, multiply **one** axis by  
   `(his[size]/his[per]) / (source[size]/source[per])`.

Same function everywhere. Callers only pass different `base` + `corrections`.  
**Not** replace an axis with another size. **Not** method enums. **Not** mixed with anchor.

**`hips`** = how wide the hips are: distance **left hip socket ↔ right hip socket** (thigh joint L–R). Across the body. Not height. Not half.

**`shoulders`** = same idea for the shoulders: distance **left ↔ right** upper-arm joints. Full width.

## Two steps (completely separate)

| Step | Does | Does not |
|---|---|---|
| **`proportion`** | base + corrections only | near/far, trunk vs limb-root |
| **`anchor`** | near trunk vs far limb-root only | any size / base / corrections |

Order when both apply: **`proportion` then `anchor`**.  
`anchor` ≠ keep_out (push/swivel).

## Shared math (`proportion` only)

```
local = stick_offset in trunk axes (across, up, forward)
local *= his[base] / stick[base]
for c in corrections:
    local[c.axis] *= (his[c.size]/his[c.per]) / (source[c.size]/source[c.per])
→ world via his trunk frame
```

## Template `human` Uses

| Use | Step | Config |
|---|---|---|
| place root | `proportion` | as the feet (`LEG`), decided 2026-11-28 |
| place hands proportion | `proportion` | `base: "arm"`, `corrections: ({"axis": "across", "size": "shoulders", "per": "arm"},)`, from between and limb |
| place hands anchor | `anchor` | near/far (`anchor_near` / `anchor_far`), bend, hand direction |
| place feet proportion | `proportion` | `LEG`: `base: "leg"`, `corrections: ({"axis": "across", "size": "hips", "per": "leg"},)`, `lift: "leg"`, from start |
| place feet anchor | `anchor` | one point (start), bend |

No single `contact` Use that does scale and anchor together.  
No public combined way.

## Code changes

1. **`STEPS`:** add **`proportion`** and **`anchor`**. Stop using mixed `contact` as the hands public path. Private helpers ok; template only calls the two steps.  
2. **`measure.sizes`:** add **`hips`**, **`shoulders`**; delete **`half_hip`**; stop using **`half_shoulder`** for this stack.  
3. **`human.widths`:** hips = both thighs; shoulders = both upper_arms (already have shoulder/arms pairs — expose full width as `shoulders`).  
4. **Delete:** feet `scale: (half_hip, leg, leg)` replace; dead `Setting("across")`; size math inside `anchor`; method enums.  
5. **Root today** is path × leg — change to **`proportion` with `base: "hips"`** (and whatever lift/floor the root way still needs without using leg as the travel scale).

## Non-goals (this plan)

- Do not bake `anchor` into `proportion`.  
- Do not drive stance with leg alone.  
- Do not drive root travel with leg.  
- Do not invent arm/leg aggregates.  
- Do not implement keep_out→mesh here.

## Decided while building (user, 2026-11-28)

- Root and feet share one sizing, leg length (`LEG`), or a planted foot slides / the body runs ahead (barb hips/leg 27 % off the
  stick's). Replaces "root: hips".
- Bend side and hand direction: set by `anchor` (the step that writes the target). Feet get an `anchor` use from one point.
- `proportion` has one setting, `spread` (user, later 2026-11-28): each corrected direction times it, 1 = as measured; per use on
  the page ("place feet proportion" spread = how far the feet sit out from the hips). `root_loc` on `human`: switch "place root"
  off (a root not placed stays at rest, as before).
- Names: widths `shoulders` (was `arms`), `hips`; `half_shoulder`, `half_hip` gone; `anchor_near`, `anchor_far`; corrections
  `{axis, size, per}`; `Limb.scaled`.
- Part `root` renamed `pelvis`; root is only the role. Files on disk untouched, read as `pelvis` (no bake goes stale).
- Built, not asked: offsets from a fixed point (feet, root) read in the first frame's trunk directions; each frame's made feet
  slide (PROCESS, Tried and dropped).
- Left: "place feet anchor" shows `near`, `far`, `top_middle` on the page; they do nothing with one point. `shoulder` (upper
  arms, else collarbones) stays beside `shoulders` for the page's ratios.

## Next issue (note only)

- **Remediate** push+swivel: use **mesh** (superior; no tubes needed there).  
- **Detect** crossing: keep **tubes | mesh** both possible.

## Done when

- Root / feet / hands `proportion` match the table above.  
- Hands `anchor` is a separate following Use.  
- One shared proportion function; keys differ by Use only.  
- User eye-check; motion locks only after grade. Status 2026-11-28: built; 25 `human` locks differ until recorded again; not graded.
