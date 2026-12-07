# Plan: Bobber (bobber v1)

Looks: blocky R6 in a yellow rain hat and green waders
Personality (for writing only, never on screen): patient, honest
Lives or works: fishes the pond on Cuberton Green
Recurring: yes
First episode: C (Fishing Up Lost Things)

## Parts

- Hat: rain_hat; hair: bald; face extras: beard_block
- Torso: tshirt (#FFF1C1); shirt #FFF1C1; legs: waders (#3FA34D)
- Accessories: none
- Held: fishing_rod; mouth: small_smile

## Why it reads apart from the cast

- Signature color #FFD84D: ΔE 4.6 from the closest cast member (pip); needs 20.0+ -> TOO CLOSE
- Signature item: fishing_rod; silhouette parts beard, hat_brim, hat_crown, rod, rod_float, rod_line, wader_bib, wader_boot_l, wader_boot_r, wader_strap0, wader_strap1 -> unique

## Notes

- spec given directly

## Spec

```json
{
  "skin": "#F6C9A0",
  "shirt": "#FFF1C1",
  "legs": "waders",
  "pants": "#3FA34D",
  "hat": "rain_hat",
  "hat_color": "#FFD84D",
  "hair": "bald",
  "face_extras": [
    "beard_block"
  ],
  "face_color": "#9AA0A6",
  "held": "fishing_rod",
  "face": "small_smile",
  "signature_color": "#FFD84D",
  "signature_item": "fishing_rod",
  "id": "bobber",
  "name": "Bobber",
  "torso": "tshirt",
  "accessories": [],
  "big": 1.0
}
```

Approve with: python -m app.cuberton --approve bobber 1
