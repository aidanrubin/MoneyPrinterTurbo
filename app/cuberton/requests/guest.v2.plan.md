# Plan: Guest (guest v2)

Looks: same blocky townsperson rig and proportions as our kit, Guest textures: grey skin, bald grey head, plain grey shirt, black pants, simple dot eyes and a small flat mouth, no hair, no accessories (an original nod to the old default newcomer look; no logos, no letters, no caps). Everyone in town is a Guest except Joe.
Personality (for writing only, never on screen): silent, bouncy, curious
Lives or works: appears each morning, gone at midnight
Recurring: yes
First episode: Everyone Is a Guest

## Parts

- Hat: none; hair: auto; face extras: none
- Torso: tshirt (#3B6FD8); shirt #3B6FD8; legs: pants (#33333A)
- Accessories: none
- Held: none; mouth: smile

## Why it reads apart from the cast

- Signature color #A3A6AB: ΔE 30.6 from the closest cast member (narrator_extra); needs 20.0+ -> OK
- Signature item: None; silhouette parts  -> shared with 

## Notes

- respec: match the research spec: grey skin, bald grey head, plain grey shirt, black pants, dot eyes, flat mouth, no cap, no badge
- spec given directly

## Spec

```json
{
  "kind": "townsperson",
  "signature_color": "#A3A6AB",
  "mouth": "flat",
  "colors": {
    "head": "#9EA2A8",
    "torso": "#A3A6AB",
    "arms": "#9EA2A8",
    "legs": "#1E1F24"
  },
  "parts": [],
  "r15": {
    "hair": "none",
    "hair_color": "#9EA2A8",
    "layer": "none",
    "shirt": "#A3A6AB",
    "skin": "#9EA2A8",
    "pants_kind": "fabric",
    "pants": "#1E1F24",
    "shoes": "#1E1F24"
  },
  "id": "guest",
  "name": "Guest",
  "hat": "none",
  "face_extras": [],
  "torso": "tshirt",
  "legs": "pants",
  "accessories": [],
  "shirt": "#3B6FD8",
  "pants": "#33333A",
  "big": 1.0,
  "signature_item": null
}
```

Approve with: python -m app.cuberton --approve guest 2
