# Plan: Mo (mo v1)

Looks: tall, orange beanie, green hoodie, sneakers
Personality (for writing only, never on screen): counts everything out loud, never finishes
Lives or works: the corner
Recurring: yes
First episode: test

## Parts

- Hat: beanie; hair: auto; face extras: none
- Torso: hoodie (#3FA34D); shirt #3FA34D; legs: pants (#33333A)
- Accessories: none
- Held: clipboard; mouth: smile

## Why it reads apart from the cast

- Signature color #3FA34D: ΔE 10.0 from the closest cast member (fern); needs 20.0+ -> TOO CLOSE
- Signature item: clipboard; silhouette parts beanie, beanie_pom, clipboard, hood_back, pocket -> unique

## Notes

- none

## Spec

```json
{
  "id": "mo",
  "name": "Mo",
  "shirt": "#3FA34D",
  "skin": "#E8B08A",
  "pants": "#33333A",
  "hat": "beanie",
  "hat_color": "#FF8C1A",
  "hair": null,
  "hair_color": "#5C3A21",
  "face_extras": [],
  "face_color": null,
  "torso": "hoodie",
  "torso_color": "#3FA34D",
  "legs": "pants",
  "accessories": [],
  "accessory_color": "#8B5A3C",
  "held": "clipboard",
  "big": 1.0,
  "trim": null,
  "height": 1.0,
  "face": "smile",
  "signature_color": "#3FA34D",
  "signature_item": "clipboard"
}
```

Approve with: python -m app.cuberton --approve mo 1
