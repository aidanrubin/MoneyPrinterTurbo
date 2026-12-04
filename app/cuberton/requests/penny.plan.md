# Plan: Penny (penny v1)

Looks: blocky R6 mail carrier, navy cap and jacket with a yellow stripe, always mid-stride
Personality (for writing only, never on screen): cheerful, early, unstoppable
Lives or works: delivers mail all over town
Recurring: yes
First episode: C (Mail Before You Write It)

## Parts

- Hat: cap; hair: short; face extras: none
- Torso: striped_jacket (#2B3A67); shirt #2B3A67; legs: pants (#2B3A67)
- Accessories: mailbag (x1.3 size)
- Held: none; mouth: wide_smile

## Why it reads apart from the cast

- Signature color #2B3A67: ΔE 42.3 from the closest cast member (narrator_extra); needs 20.0+ -> OK
- Signature item: mailbag; silhouette parts bag_strap, cap, cap_brim, lapel0, lapel1, mailbag, stripe -> unique

## Notes

- spec given directly

## Spec

```json
{
  "skin": "#F6C9A0",
  "shirt": "#2B3A67",
  "torso": "striped_jacket",
  "trim": "#FFD84D",
  "pants": "#2B3A67",
  "hat": "cap",
  "hat_color": "#2B3A67",
  "hair": "short",
  "hair_color": "#8B5A3C",
  "face": "wide_smile",
  "accessories": [
    "mailbag"
  ],
  "accessory_color": "#2B3A67",
  "big": 1.3,
  "signature_color": "#2B3A67",
  "signature_item": "mailbag",
  "id": "penny",
  "name": "Penny",
  "face_extras": [],
  "legs": "pants"
}
```

Approve with: python -m app.cuberton --approve penny 1
