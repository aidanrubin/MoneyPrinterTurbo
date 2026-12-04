# Plan: The other dog (other_dog v1)

Looks: a small white cube dog, like Dice but white
Personality (for writing only, never on screen): still, watchful
Lives or works: the other town, with the other narrator
Recurring: yes
First episode: C (Nobody Has Ever Left)

## Parts

- Creature mold (Dice's dog rig): scale 1.0, body #FFFFFF, ears block, tail block, paws body color
- Extras: none; mouth: small_smile

## Why it reads apart from the cast

- Signature color #FFFFFF: ΔE 41.6 from the closest cast member (narrator_extra); needs 20.0+ -> OK
- Signature item: None; silhouette parts creature -> unique

## Notes

- spec given directly

## Spec

```json
{
  "kind": "creature",
  "body_color": "#FFFFFF",
  "face": "small_smile",
  "signature_color": "#FFFFFF",
  "body": {
    "scale": 1.0
  },
  "id": "other_dog",
  "name": "The other dog",
  "signature_item": null
}
```

Approve with: python -m app.cuberton --approve other_dog 1
