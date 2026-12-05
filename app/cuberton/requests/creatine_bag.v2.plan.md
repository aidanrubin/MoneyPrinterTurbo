# Plan: add prop creatine_bag (v2)

Idea: Dozer's huge zip bag of creatine, the biggest bag in town

## Spec

```json
{
  "id": "creatine_bag",
  "parts": [
    {
      "name": "bag",
      "shape": "box",
      "size": [
        3.6,
        0.5,
        4.8
      ],
      "color": "#FFFFFF",
      "offset": [
        0.0,
        0.0,
        2.4
      ]
    },
    {
      "name": "zip",
      "shape": "box",
      "size": [
        3.7,
        0.56,
        0.3
      ],
      "color": "#C4473A",
      "offset": [
        0.0,
        0.0,
        4.85
      ]
    },
    {
      "name": "scoop",
      "shape": "cylinder",
      "size": [
        0.6,
        0.6,
        0.4
      ],
      "color": "#FFFFFF",
      "offset": [
        0.9,
        0.0,
        5.2
      ]
    },
    {
      "name": "scoop_handle",
      "shape": "box",
      "size": [
        0.6,
        0.12,
        0.12
      ],
      "color": "#FFFFFF",
      "offset": [
        1.45,
        0.0,
        5.2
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

Approve with: python -m app.cuberton --approve creatine_bag 2
