# Plan: add prop creatine_bag (v1)

Idea: Dozer's huge zip bag of creatine, the biggest bag in town

## Spec

```json
{
  "id": "creatine_bag",
  "parts": [
    {
      "name": "p0",
      "shape": "box",
      "size": [
        3.6,
        4.8,
        0.5
      ],
      "color": "#FFFFFF",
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
        3.6,
        0.3,
        0.4
      ],
      "color": "#C4473A",
      "offset": [
        0.0,
        2.4,
        0.0
      ]
    },
    {
      "name": "scoop",
      "shape": "cylinder",
      "size": [
        0.5,
        0.5,
        0.4
      ],
      "color": "#FFFFFF",
      "offset": [
        1.2,
        -1.6,
        0.4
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


Must have: same look as tiny_baggy but 12x bigger, full of white powder (solid white box inside), a plain scoop
Must not: labels or words
Used in episode: 10

Approve with: python -m app.cuberton --approve creatine_bag 1
