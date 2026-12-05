# Plan: add prop shaker (v3)

Idea: Dozer's shaker bottle

## Spec

```json
{
  "id": "shaker",
  "parts": [
    {
      "name": "bottle",
      "shape": "cylinder",
      "size": [
        0.3,
        0.3,
        0.7
      ],
      "color": "#FFFFFF",
      "offset": [
        0.0,
        0.0,
        0.35
      ]
    },
    {
      "name": "lid",
      "shape": "cylinder",
      "size": [
        0.32,
        0.32,
        0.15
      ],
      "color": "#111111",
      "offset": [
        0.0,
        0.0,
        0.77
      ]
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

Approve with: python -m app.cuberton --approve shaker 3
