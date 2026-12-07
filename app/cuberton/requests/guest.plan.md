# Plan: Guest (guest v1)

Looks: an old-school Roblox-era "Guest" townsperson: plain black cap, plain black tee with a small blank white chest badge, dark grey pants, black shoes, light skin, default smile. Generic on purpose (no logos, no catalog items). Everyone in town is a Guest except Joe.
Personality (for writing only, never on screen): blank, polite, does whatever the crowd does
Lives or works: everywhere; the whole town
Recurring: yes
First episode: Everyone Is a Guest (except me)

## Parts

- Hat: none; hair: auto; face extras: none
- Torso: tshirt (#3B6FD8); shirt #3B6FD8; legs: pants (#33333A)
- Accessories: none
- Held: none; mouth: smile

## Why it reads apart from the cast

- Signature color #1E1F24: ΔE 65.2 from the closest cast member (narrator_extra); needs 20.0+ -> OK
- Signature item: None; silhouette parts  -> shared with 

## Notes

- spec given directly

## Spec

```json
{
  "kind": "townsperson",
  "signature_color": "#1E1F24",
  "mouth": "smile",
  "colors": {
    "head": "#F2D3B3",
    "torso": "#1E1F24",
    "arms": "#1E1F24",
    "legs": "#4A4D55"
  },
  "parts": [
    {
      "name": "cap",
      "shape": "box",
      "size": [
        1.3,
        1.3,
        0.35
      ],
      "color": "#15161A",
      "anchor": "head_top",
      "bone": "Head"
    },
    {
      "name": "brim",
      "shape": "box",
      "size": [
        1.3,
        0.5,
        0.08
      ],
      "color": "#15161A",
      "anchor": "head_top",
      "offset": [
        0,
        -0.85,
        0
      ],
      "bone": "Head"
    },
    {
      "name": "badge",
      "shape": "box",
      "size": [
        0.42,
        0.05,
        0.42
      ],
      "color": "#F4F4F4",
      "anchor": "torso_front",
      "offset": [
        0.0,
        0.0,
        0.3
      ],
      "bone": "Torso"
    }
  ],
  "r15": {
    "hair": "buzz",
    "hair_color": "#3B2A1E",
    "layer": "none",
    "shirt": "#1E1F24",
    "pants_kind": "fabric",
    "pants": "#4A4D55",
    "shoes": "#15161A"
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

Approve with: python -m app.cuberton --approve guest 1
