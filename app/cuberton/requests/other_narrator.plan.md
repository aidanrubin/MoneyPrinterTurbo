# Plan: The other narrator (other_narrator v1)

Looks: an all-grey R6 townsperson like our narrator, but a slightly bluer grey
Personality (for writing only, never on screen): still, watchful, never named, never speaks
Lives or works: the other town
Recurring: yes
First episode: C (Nobody Has Ever Left)

## Parts

- Hat: none; hair: bald; face extras: none
- Torso: tshirt (#8C97A8); shirt #8C97A8; legs: pants (#8C97A8)
- Accessories: none
- Held: none; mouth: flat

## Why it reads apart from the cast

- Signature color #8C97A8: ΔE 7.6 from the closest cast member (narrator_extra); needs 20.0+ -> TOO CLOSE
- Signature item: None; silhouette parts  -> shared with 

## Notes

- spec given directly

## Spec

```json
{
  "skin": "#8C97A8",
  "shirt": "#8C97A8",
  "pants": "#8C97A8",
  "hair": "bald",
  "face": "flat",
  "signature_color": "#8C97A8",
  "id": "other_narrator",
  "name": "The other narrator",
  "hat": "none",
  "face_extras": [],
  "torso": "tshirt",
  "legs": "pants",
  "accessories": [],
  "big": 1.0,
  "signature_item": null
}
```

Approve with: python -m app.cuberton --approve other_narrator 1
