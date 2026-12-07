# Plan: Scoop (scoop v1)

Looks: blocky R6 in a pastel pink apron and white paper hat
Personality (for writing only, never on screen): patient, listens hard
Lives or works: drives the ice cream truck
Recurring: yes
First episode: C (The Quiet Ice Cream Truck)

## Parts

- Hat: paper_hat; hair: bun; face extras: none
- Torso: apron (#FFD3E0); shirt #FFFFFF; legs: pants (#FFD3E0)
- Accessories: none
- Held: ice_cream_scoop; mouth: small_smile

## Why it reads apart from the cast

- Signature color #FFD3E0: ΔE 34.7 from the closest cast member (narrator_extra); needs 20.0+ -> OK
- Signature item: ice_cream_scoop; silhouette parts apron, apron_skirt, bun, paper_hat, paper_hat_ridge, scoop_bowl, scoop_handle -> unique

## Notes

- spec given directly

## Spec

```json
{
  "skin": "#FFB38A",
  "shirt": "#FFFFFF",
  "torso": "apron",
  "torso_color": "#FFD3E0",
  "pants": "#FFD3E0",
  "hat": "paper_hat",
  "hat_color": "#FFFFFF",
  "hair": "bun",
  "hair_color": "#3A2A20",
  "held": "ice_cream_scoop",
  "face": "small_smile",
  "signature_color": "#FFD3E0",
  "signature_item": "ice_cream_scoop",
  "id": "scoop",
  "name": "Scoop",
  "face_extras": [],
  "legs": "pants",
  "accessories": [],
  "big": 1.0
}
```

Approve with: python -m app.cuberton --approve scoop 1
