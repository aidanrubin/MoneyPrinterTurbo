# Plan: add prop shaker (v1)

Idea: Dozer's shaker bottle

## Spec

```json
{
  "id": "shaker",
  "parts": [
    {
      "name": "body",
      "shape": "box",
      "size": [
        0.6,
        0.4,
        0.6
      ],
      "color": "#FFFFFF"
    }
  ],
  "held": true,
  "grip_offset": [
    0,
    0,
    0
  ]
}
```


Must have: white cylinder with a black lid
Must not: logos
Used in episode: 10

Approve with: python -m app.cuberton --approve shaker 1
