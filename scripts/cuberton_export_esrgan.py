"""Build the ONNX upscaler that app/cuberton/upscale.py uses (one-time, needs torch + onnx in a side venv).

Weights: realesr-animevideov3.pth from the official Real-ESRGAN release (xinntao/Real-ESRGAN v0.2.5.0, BSD-3),
sha256 b8a8376811077954d82ca3fcf476f1ac3da3e8a68a4f4d71363008000a18b75d. Loaded with weights_only=True.

    python scripts/cuberton_export_esrgan.py realesr-animevideov3.pth assets/cuberton/models/realesr-animevideov3.onnx
"""

import sys

import torch
from torch import nn


class SRVGGNetCompact(nn.Module):
    """The compact VGG-style net of realesr-animevideov3 (64 features, 16 convs, x4 pixel shuffle)."""

    def __init__(self, num_in_ch=3, num_out_ch=3, num_feat=64, num_conv=16, upscale=4):
        super().__init__()
        self.upscale = upscale
        layers = [nn.Conv2d(num_in_ch, num_feat, 3, 1, 1), nn.PReLU(num_parameters=num_feat)]
        for _ in range(num_conv):
            layers += [nn.Conv2d(num_feat, num_feat, 3, 1, 1), nn.PReLU(num_parameters=num_feat)]
        layers.append(nn.Conv2d(num_feat, num_out_ch * upscale * upscale, 3, 1, 1))
        self.body = nn.ModuleList(layers)
        self.upsampler = nn.PixelShuffle(upscale)

    def forward(self, x):
        out = x
        for m in self.body:
            out = m(out)
        base = nn.functional.interpolate(x, scale_factor=self.upscale, mode="nearest")
        return self.upsampler(out) + base


def main(pth: str, onnx_out: str) -> None:
    sd = torch.load(pth, map_location="cpu", weights_only=True)
    model = SRVGGNetCompact()
    model.load_state_dict(sd.get("params", sd))
    model.eval()
    torch.onnx.export(model, torch.rand(1, 3, 64, 64), onnx_out, input_names=["x"], output_names=["y"],
                      dynamic_axes={"x": {2: "h", 3: "w"}, "y": {2: "H", 3: "W"}}, opset_version=17, dynamo=False)
    print("wrote", onnx_out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
