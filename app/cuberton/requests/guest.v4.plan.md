# Plan: Guest (guest v4)

Looks: same blocky townsperson rig and proportions as our kit, Guest textures: grey skin, bald grey head, plain grey shirt, black pants, simple dot eyes and a small flat mouth, no hair, no accessories (an original nod to the old default newcomer look; no logos, no letters, no caps). Everyone in town is a Guest except Joe.
Personality (for writing only, never on screen): silent, bouncy, curious
Lives or works: appears each morning, gone at midnight
Recurring: yes
First episode: Everyone Is a Guest

## Parts

- Hat: none; hair: none; face extras: none
- Torso: tshirt (#8E9298); shirt #8E9298; legs: pants (#1E1F24)
- Accessories: none
- Held: none; mouth: flat

## Why it reads apart from the cast

- Signature color #8E9298: ΔE 32.5 from the closest cast member (narrator_extra); needs 20.0+ -> OK
- Signature item: None; silhouette parts  -> shared with 

## Notes

- respec: v4 reviewer fixes: more contrast (skin #B4B8BE, shirt #8E9298)
- spec given directly

## Spec

```json
{
  "kind": "townsperson",
  "skin": "#B4B8BE",
  "shirt": "#8E9298",
  "pants": "#1E1F24",
  "hat": "none",
  "hair": "none",
  "face": "flat",
  "torso": "tshirt",
  "legs": "pants",
  "signature_color": "#8E9298",
  "r15": {
    "hair": "none",
    "hair_color": "#B4B8BE",
    "layer": "none",
    "shirt": "#8E9298",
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

Approve with: python -m app.cuberton --approve guest 4
