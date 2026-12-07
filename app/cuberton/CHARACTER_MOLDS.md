# Cuberton character molds

> The R6 section below is historical. The current body is the R15 kit (`app/cuberton/blender/r15.py`).

Every Cuberton character comes from one of two molds. Both are original Blender models built from code
(`app/cuberton/blender/build_cast.py`). Nothing is imported from Roblox; the molds only follow the R6 block
proportions that viewers of this format recognize.

## Why R6

The top "In This Town" style Roblox shorts nearly all use the classic R6 body: six blocks (head, torso, two arms,
two legs) with a flat decal face. It reads instantly at phone size, every pose is a rotation of a whole block (no
bendy limbs to animate), and a viewer knows the genre in the first frame. Cuberton keeps that and gives every
character one signature color and one signature item so they read apart in a crowd (STYLE.md).

## Mold 1: R6 townsperson

Proportions (studs, from `assets/cuberton/build_spec.json` "r6"):

| Part | Size (w x d x h) | Where |
|---|---|---|
| Legs | 1 x 1 x 2 each | centres at x = +-0.5, z = 1 |
| Torso | 2 x 1 x 2 | centre z = 3 |
| Arms | 1 x 1 x 2 each | centres at x = +-1.5, z = 3 |
| Head | rounded block, radius 0.6, height 1.2 | centre z = 4.55 |
| Face | decal plane 1.05 x 0.59 on the head front | swap faces: neutral, happy, angry, shocked, sad, blink |

Rig: one bone per block (Torso, Head, Arm.L, Arm.R, Leg.L, Leg.R), so every action is block rotation.
`height` scales the whole body (kids about 0.82, gnomes 0.4).

The parts kit (`app/cuberton/kit_specs.py`) dresses the mold. Each slot takes one part name:

- hat: cap, beanie, top_hat, bucket_hat, hard_hat, chef_hat, cowboy_hat, party_hat, pointy_hat, crown, headband,
  helmet, hood, paper_hat, rain_hat, visor
- hair: short, spiky, bun, bob, long, ponytail, mohawk, afro_cube, bald
- face extras: glasses_round, glasses_square, sunglasses, beard_block, long_beard, moustache, eyepatch, freckles, blush
- torso: tshirt, shirt_collar, hoodie, jacket, striped_jacket, vest, sweater, apron, overalls, uniform, lab_coat,
  dress, robe, suit
- legs: pants, shorts, skirt, boots_block, waders
- accessory: mailbag, backpack, scarf, cape, tool_belt, bowtie, necklace, wristwatch
- held item (right hand): giant_spoon, wand, clipboard, flag, stop_sign, ice_cream_scoop, fishing_rod, building_block

## Mold 2: creature (Dice's dog rig)

A blocky four-legged body on Dice's two-bone rig (Body, Head). The spec sets the body plan:

| Field | Meaning | Dice's default |
|---|---|---|
| scale | whole creature size | 1.0 (Noodle 0.35, Old Shelly 1.5) |
| body | body block size | 0.85 x 0.85 x 0.85 |
| leg | each of 4 legs | 0.22 x 0.22 x 0.35 |
| head | head block | 0.6 x 0.6 x 0.6 |
| ears | block, wedge (pointed, cats) or none | block |
| tail | block, thin or none | block |
| paws | a second color for the feet | none |
| extras | any extra blocks (hats, wings, horns, shell, scarf) placed on Body or Head | none |

## Templates

R6 townsperson (put in `app/cuberton/requests/<id>.md`, then `python -m app.cuberton --new-character <file>`):

```
NEW CHARACTER
Name: Penny
Id: penny
Looks: blocky R6 mail carrier, navy cap and jacket with a yellow stripe
Signature item: overstuffed mail satchel
Personality: cheerful, early, unstoppable
Lives or works: delivers mail all over town
Recurring: yes
First episode: TBD
```

The plain-words Looks line is enough. For exact control, add a `Spec:` line with JSON (see
`requests/penny.md` for an R6 spec and `requests/mitts.md` for a creature spec).

## What is built (Dec 4, all version 1, waiting for --approve)

R6: Penny, Scoop, Bobber, Pell, the other narrator, Gnome, Gnome leader, plus test characters Mo, Chef Bo,
The Wizard. Creatures: Mitts, Biscuit, Noodle, Old Shelly, the other dog. Each one's folder,
`assets/cuberton/kit/characters/<id>/v1/masters/<id>/`, holds front, side, back, face previews, a lineup next to
the cast, and the .blend. The plan with the readability check is `app/cuberton/requests/<id>.plan.md`.
