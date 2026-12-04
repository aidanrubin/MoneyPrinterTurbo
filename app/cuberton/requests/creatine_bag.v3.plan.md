# Plan: add prop creatine_bag (v3)

Idea: Dozer's huge zip bag of creatine, the biggest bag in town

## Spec

```json
{
  "id": "creatine_bag",
  "parts": [
    {
      "name": "pouch",
      "shape": "box",
      "size": [
        3.6,
        1.1,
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
      "name": "label",
      "shape": "box",
      "size": [
        3.0,
        1.16,
        1.6
      ],
      "color": "#48C45C",
      "offset": [
        0.0,
        0.0,
        2.2
      ]
    },
    {
      "name": "label_stripe",
      "shape": "box",
      "size": [
        3.0,
        1.18,
        0.3
      ],
      "color": "#F5C542",
      "offset": [
        0.0,
        0.0,
        2.75
      ]
    },
    {
      "name": "zip",
      "shape": "box",
      "size": [
        3.7,
        1.2,
        0.3
      ],
      "color": "#C4473A",
      "offset": [
        0.0,
        0.0,
        4.65
      ]
    },
    {
      "name": "tear_notch",
      "shape": "box",
      "size": [
        0.3,
        1.2,
        0.3
      ],
      "color": "#C4473A",
      "offset": [
        1.65,
        0.0,
        4.3
      ]
    },
    {
      "name": "scoop",
      "shape": "cylinder",
      "size": [
        0.8,
        0.8,
        0.5
      ],
      "color": "#FFFFFF",
      "offset": [
        0.9,
        0.0,
        5.3
      ]
    },
    {
      "name": "scoop_handle",
      "shape": "box",
      "size": [
        0.9,
        0.2,
        0.2
      ],
      "color": "#FFFFFF",
      "offset": [
        1.7,
        0.0,
        5.3
      ]
    },
    {
      "name": "powder",
      "shape": "cylinder",
      "size": [
        0.66,
        0.66,
        0.12
      ],
      "color": "#F4F1E8",
      "offset": [
        0.9,
        0.0,
        5.6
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

Approve with: python -m app.cuberton --approve creatine_bag 3
