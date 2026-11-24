# Rigging library: where it is and what is left (2026-11-24)

## 1. What this document is for

So that whoever reads it can carry on from exactly here, without the user explaining any of it again. Read it whole, then STRUCTURE_rigging.md. Details are in
PROCESS_rigging.md (how it works, what was tried and dropped) and PLAN_rigging_unfinished.md.

Branch `feat/anim-suite`, folder `C:\Users\Douglas\Pixel-Realm-anim-suite`, not pushed. Words in quotes are the user's (spelling corrected).

## 2. What the initiative is

"Start building a production level toolset/library for mapping animations onto my models: this means identifying the bones, mapping animations and everything in
between."

The game needs many characters, and each has to play many animations. The animations come from Kimodo, as a moving stick figure or a robot. The models are made by TRELLIS and
rigged by UniRig, and no two have the same bones or proportions. Getting one onto the other, reliably, for every character, is "a critical part of our asset generation process".

## 3. The idea behind the library

"Low level building blocks from which we do everything else, and a clear structure and classes that help us keep this organised."

**Two bodies, one language.** The stick and a character are both a body made of the same named parts (`upper_arm.L`, `shin.R`). Mapping is always one body's motion onto another body.

**Folders, each using only the ones above it:**

| Folder | What it answers |
|---|---|
| `blocks/` | the basic maths; knows nothing about bodies |
| `body/` | what is this body: its parts, sizes, limits. A type (human, demon) that "can be configured if it's long, skinny, wide" |
| `sources/` | what motion comes in, and which joint is which part |
| `rig/` | how a model becomes a working rig, step by step, each step a new version |
| `map/` | how one body's motion goes onto another: steps, templates, checks |
| `blender/` | the only place that reads and writes with Blender |
| `bake/` | run it: one clip, all, on a pod, compare two results |

**Steps** are small changes to the motion: `align copy place push swivel limit solve orient hold smooth`. They know no body parts, and they share only the working pose. **A template** puts them in order for a kind of
body. **A character** is a template plus its own differences. **Checks** measure the result and never change it. Every piece can be switched on and off.

**One example, a new model to a finished animation:**
1. TRELLIS makes the mesh; UniRig makes a skeleton and skin weights (pod).
2. `find_parts` works out which bone is which part, from the skeleton's own shape. A missing bone (a jaw) is added with `add_bone`.
3. `bind_skin` and `attach_loose_skin` fix the skin; the checks say if it is good enough. Each is a numbered rig version; a person accepts it.
4. The part sizes are measured from the skin and saved with the rig version (`body.json`).
5. A character file says: this rig, this body type, the `human` template.
6. A clip is read. `human`: line the parts up, copy the rotations, place hips, hands and feet by body size, keep the arms out of the body, bend the limbs, turn the hands.
7. The checks measure it; the bake is saved and plays on the page beside the stick.

## 4. The rules

**The library**
- The structure is agreed and is the product. STRUCTURE_rigging.md changes only with the user's ok, there first. Its rules 1 to 5 are tested on every folder.
- "Separate pieces we can switch on and off", "all aligned in how it works", "simple, clear, good naming", "clean and scalable", "without duplication".
- "Systematic checks and functions that are automatable": not measurements and tweaks by hand. Nothing hidden: "you need to be able to config bone by bone".
- General: "the whole idea of a library is to be more general than that". A rule about one part (a jaw, a collarbone) is fine only "in the interim".
- A fix is a change to a step's rule, from measured body size, for every body. No "random little tweaks that are not replicable": nothing per clip, nothing per character.
- Checks use the real models. Tubes stay in the code, not as the standard path.
- What is thrown away is written down: what was measured and why it failed (PROCESS_rigging.md, Tried and dropped). Read it before proposing anything.

**Working with the user**
- Anything not agreed, or a difficulty: stop and ask, with "context that I would have", in plain words. Never ask what they have already answered.
- A question is a question: answer it, do nothing else.
- Short, plain, the same answer each time. Check before stating. Say when something comes from notes and not from you.
- They check visually: name the clip, the character and what it is compared with. No "long sets of tests you made yourself".
- No bakes without asking. Run only the tests that cover a change; the full set once per finished piece.
- Be lean: reuse what exists.

## 5. Where it is now

**Works:** the structure is built exactly (74 files, none extra, 11 left for later on purpose). The old 500-line mapping script is now the ten steps and four templates: `human`, `human_ik`, `human_rot`, `demon`. The
motion and every check's numbers are the same as before on 47 locked cases. icewiz and barb are on `human`, anun0-3 on `human_ik`, the demon on `demon`; none needs differences. Templates are followed live, or a
character keeps its own values (the user's switch). On the page: mapping, the template's steps and settings, rig steps, checks, snapshots side by side.

**Built, never run:** saving a bake with the new code (in Blender's memory it was right), map all, the pod, a whole outfit, the robot and gargoyle converters on real files. The page on 8768 must be restarted; it
runs the code from before.

**Wrong or missing** (from the refactor, to clean up):
- "what is joined" is in STRUCTURE (`body_type.py`) and not built; nor is the "variant" layer (skinny, wide)
- the clip check in the code knows only arms; the skin check on characters uses a hand-written list of arm pairs
- five checks have no limit, and the test for limits passes with none; `add_bone`'s check always passes
- unused code (`Pose.motion()`), the same numbers declared in several places, check settings that can not be changed
- names of settings, functions and some classes were chosen without the user (list: PLAN_rigging_refactor.md, Made while building)
- no way to add a new character from the page

Data in the Boss folder: `body.json` for 7 rigs; 7 character files moved to templates (old ones: `character.old.json`); snapshot `pre_refactor` of 13 clips (icewiz 6, barb 7).

## 6. What we have worked out

**Is a clip valid.** Wanted: a general check that the motion itself is possible, since a bad clip spoils everything after it.
- Agreed: does the body go through itself. Any part against any other, on any body. The standing pose is checked first: touching is fine, going through is not. Attached parts too (a forearm can fold through its own upper
  arm); only the skin right at the joint is left out. Hands together are not a fault; they are listed apart. Also joints past their limit, sliding planted feet, jolts, loops that do not join.
- Learned: Kimodo's own body is on their GitHub and poses onto our clips exactly. Tubes are useless for this. How, and the trial on 254 clips: STATUS_rigging_clips.md. It works; nobody has looked at what it found.

**Proportions.** Wanted: match by the body's own measured proportions, not only height; the main joints and any part, not only hands.
- Tried: copying rotations (hands end in icewiz's face: his arms are 0.48 and his head 0.83 of the stick's); `ik`, blending limb and hip positions (arms straighten, wrists bend round each other); placing by the nearest body part (dropped).
- Built: `human`. A hand near the body is placed from the chest, scaled by shoulder width, torso and arm; a hand away from it, from its shoulder. Feet by leg length. The user graded it better than `ik`.
- Left: a foot's sideways distance still uses leg length only.

**Not going through himself.** Wanted: "a system to define how large each area of the body is so it doesn't collide".
- Built: tubes measured from his skin; `push` moves the hands out of the body and apart, `swivel` turns the elbow clear, `smooth` spreads it. Arms only. barb's `ma_combo`: 75 frames of hand through head became 0.
- Decided: the real model is the standard; tubes stay available.
- What failed on the way (wrist only, palm points, thinner tubes, wider elbow turn): PROCESS_rigging.md, Tried and dropped.

**Hands.**
- Palm by the forearm, or facing as the stick's, or a mix: built (`hand_rotation`).
- Hands that touch are a pair: placed together, at the clip's own gap scaled by arm length ("I like it too"; numbers in PLAN_rigging_unfinished.md 5). Not built; pushing hands apart was built instead.
- Standard hand shapes (fist, block, cast, grip): "I like the basic hand approach you suggest for now"; "casting needs nice accurate hand motions". Not built. Needed because Kimodo's fingers never move.

**Posture.** Wanted: a check of him against the stick, so that faults the eye sees are measured.
- Seen by the user: icewiz's block is "a bit limp"; barb in `ma_combo` "isn't fully extending", "his head kind of gets buried in his chest"; his walk "looks very sassy"; "he is a very triangular shape we are not fully accounting for; it might just be this
  kind of animation for this kind of character". `roll_side_00` looks natural on him.
- Measured: barb's head 41 degrees forward against the stick's 20 in `ma_combo`. Lead, not proven: `align` lines up the head by a Blender axis that is 37.5 degrees off the stick's head line. Nothing is fixed.

**Which skin is which part.** "We do both, and allow to clearly check / configure both": by the bone it follows, and by SAM on pictures. SAM's labels are approved by the user in the SAM suite before any size is taken. Only the first is built.

**Bones and skin.** The different ways already used are to be recovered as steps, systematic and configurable. Built: find parts, add a bone (one of three ways), move a joint, bind, smooth, attach loose skin, import. Not steps yet: the demon's (giving skin
to another bone, changing a parent), another character's skeleton. icewiz's skin was never rebound; barb's was.

**Different bodies.** "Skinny human or fat human or demon", a gargoyle, a dwarf. Sizes adapt by themselves; a different anatomy is a new type; settings do not tune themselves. Shoulders against legs today: icewiz 0.37, barb 0.53, anun1 0.61, demon 0.87.

**Robot and gargoyle.** The robot is the second source: names and converter exist, `human` refuses it (it has no neck), no clip is in the library. The gargoyle drives wings and jaw; its converted clips exist, its source file was not found on this computer (the user has one on another
laptop; notes: downloaded, `Linzhan/Objaverse-XL-Rigged-Animated`, `f3e0215859604f7c97cba7367ce27931`, licence not checked).

**Feet.** "Not a hard foot lock", but "keeping him grounded". Today: placed by leg length, with a floor height.

## 7. What is left, in order

| # | What | Why | Where it goes | How the user checks it | Done when |
|---|---|---|---|---|---|
| 1 | Save one real bake, then compare the 13 clips (ask first; scratch only) | the saving code was rewritten and has never saved | `bake/` | the compare numbers; one clip on the page | the 13 equal `pre_refactor` |
| 2 | Clip check on Kimodo's body | bad clips spoil every test | `sources/soma`, `body/` ("what is joined"), `blender/skin`, `map/checks/crossing`, `bake/all` | a few clips it calls bad and a few it calls good, by name and frame | their eye agrees; the arm-only check is gone |
| 3 | The same check on characters | one check for any body | `map/checks/crossing` | barb and icewiz clips they know | the hand-written arm list is gone |
| 4 | Clean up section 5's list; go over the made-up names with the user | it is the product | as listed | reads the names | nothing on the list |
| 5 | Posture check | faults the eye sees are not measured | `map/checks/posture` | barb `ma_combo` and walk must fail as they are | it agrees with what they saw |
| 6 | What posture finds | the point of it | a rule in `align`, `place` or `limit`, every body | before and after, several bodies | barb better, nobody worse |
| 7 | Add a new character from the page | to use it on anything | page, `rig/` | adds one without code | a rigged model plays a clip |
| 8 | New bodies: a skinny one, one like the wizard, one wider than barb (anun1 is wider and rigged) | the test of the whole idea | nothing new | the same valid clips on each | no hand work, no per-character numbers |
| 9 | Robot clips, then the gargoyle | the other sources | `sources/`, `place` without a neck | side by side with the source | they map |
| 10 | Hands: the pair rule, then hand shapes | limp blocks and casts | a step each | shield and cast clips | a block looks like a block |
| 11 | SAM labels beside skin | better sizes; UniRig's mistakes | `body/label/from_sam` | approves the labels first | both selectable, compared |
| 12 | The pod part, run once; then the whole library | scale | `bake/pod`, `bake/all` | the worst numbers on the page | every human has every valid clip |

The rest waits: variants, joint limits enforced, the missing rig steps, the mage's skin, rebaking only what changed, foot grounding.

## 8. Questions for the user

1. When is a clip "bad": anything going through at all, or only deeper than some amount? Blocked, or only marked?
2. A calf pressing on a thigh in a crouch, a forearm on its upper arm: a fault, or normal?
3. The skinny one and the wizard-sized one: which models, and from where?
