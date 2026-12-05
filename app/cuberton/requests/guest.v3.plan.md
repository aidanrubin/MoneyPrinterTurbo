# Plan: Guest (guest v3)

Looks: same blocky townsperson rig and proportions as our kit, Guest textures: grey skin, bald grey head, plain grey shirt, black pants, simple dot eyes and a small flat mouth, no hair, no accessories (an original nod to the old default newcomer look; no logos, no letters, no caps). Everyone in town is a Guest except Joe.
Personality (for writing only, never on screen): silent, bouncy, curious
Lives or works: appears each morning, gone at midnight
Recurring: yes
First episode: Everyone Is a Guest

## Parts

- Hat: none; hair: none; face extras: none
- Torso: tshirt (#A3A6AB); shirt #A3A6AB; legs: pants (#1E1F24)
- Accessories: none
- Held: none; mouth: flat

## Why it reads apart from the cast

- Signature color #A3A6AB: ΔE 30.6 from the closest cast member (narrator_extra); needs 20.0+ -> OK
- Signature item: None; silhouette parts  -> shared with 

## Notes

- respec: v3 respec with kit keys: grey skin, bald, grey shirt, black pants, flat mouth
- spec given directly

## Spec

```json
{
  "kind": "townsperson",
  "skin": "#9EA2A8",
  "shirt": "#A3A6AB",
  "pants": "#1E1F24",
  "hat": "none",
  "hair": "none",
  "face": "flat",
  "torso": "tshirt",
  "legs": "pants",
  "signature_color": "#A3A6AB",
  "r15": {
    "hair": "none",
    "hair_color": "#9EA2A8",
    "layer": "none",
    "shirt": "#A3A6AB",
    "pants_kind": "fabric",
    "pants": "#1E1F24",
    "shoes": "#1E1F24"
  },
  "id": "guest",
  "name": "Guest",
  "face_extras": [],
  "accessories": [],
  "big": 1.0,
  "signature_item": null
}
```

Approve with: python -m app.cuberton --approve guest 3
