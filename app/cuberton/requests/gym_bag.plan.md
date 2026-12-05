# Plan: add prop gym_bag (v1)

Idea: Dozer's duffel gym bag

## Spec

```json
{
  "id": "gym_bag",
  "parts": [
    {
      "name": "p0",
      "shape": "box",
      "size": [
        1.6,
        0.7,
        0.7
      ],
      "color": "#3B6FD8",
      "offset": [
        0.0,
        0.0,
        0.0
      ]
    },
    {
      "name": "p1",
      "shape": "box",
      "size": [
        1.5,
        0.05,
        0.05
      ],
      "color": "#111111",
      "offset": [
        0.0,
        0.36,
        0.0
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


Must have: duffel in police_blue with a zipper strip
Must not: logos
Used in episode: 10

Approve with: python -m app.cuberton --approve gym_bag 1
