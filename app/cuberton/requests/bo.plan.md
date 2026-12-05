# Plan: Chef Bo (bo v1)

Looks: chef hat, white apron, round
Personality (for writing only, never on screen): tastes everything twice
Lives or works: the diner
Recurring: yes
First episode: test

## Parts

- Hat: chef_hat; hair: auto; face extras: none
- Torso: apron (#FFFFFF); shirt #FFFFFF; legs: pants (#33333A)
- Accessories: none
- Held: giant_spoon; mouth: smile

## Why it reads apart from the cast

- Signature color #FFFFFF: ΔE 41.6 from the closest cast member (narrator_extra); needs 20.0+ -> OK
- Signature item: giant_spoon; silhouette parts apron, apron_skirt, chef_band, chef_puff, spoon_bowl, spoon_handle -> unique

## Notes

- none

## Spec

```json
{
  "id": "bo",
  "name": "Chef Bo",
  "shirt": "#FFFFFF",
  "skin": "#E8B08A",
  "pants": "#33333A",
  "hat": "chef_hat",
  "hat_color": "#FFFFFF",
  "hair": null,
  "hair_color": "#5C3A21",
  "face_extras": [],
  "face_color": null,
  "torso": "apron",
  "torso_color": "#FFFFFF",
  "legs": "pants",
  "accessories": [],
  "accessory_color": "#8B5A3C",
  "held": "giant_spoon",
  "big": 1.0,
  "trim": null,
  "height": 1.0,
  "face": "smile",
  "signature_color": "#FFFFFF",
  "signature_item": "giant_spoon"
}
```

Approve with: python -m app.cuberton --approve bo 1
