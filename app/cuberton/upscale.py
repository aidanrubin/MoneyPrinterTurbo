"""Toon-aware upscale of the 540x960 Blender plates (reviewer: lanczos 2x looked soft next to goopie's 1080 frames).

Real-ESRGAN realesr-animevideov3 (xinntao, BSD-3) is made for flat cartoon renders: it keeps edges crisp and cleans
EEVEE's low-sample noise. It runs on CPU through onnxruntime. The ONNX file is built once by
scripts/cuberton_export_esrgan.py from the official release weights and kept at MODEL (assets are gitignored;
the durable copy is in the project files). With no model, or CUBERTON_UPSCALE=0, encode falls back to lanczos.
"""

import os

from loguru import logger

MODEL = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "cuberton", "models", "realesr-animevideov3.onnx")
_session = None


def available() -> bool:
    return os.environ.get("CUBERTON_UPSCALE", "1") != "0" and os.path.isfile(MODEL)


def _sess():
    global _session
    if _session is None:
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = int(os.environ.get("CUBERTON_UPSCALE_THREADS", "2"))
        _session = ort.InferenceSession(MODEL, opts, providers=["CPUExecutionProvider"])
    return _session


def frames(job: dict, size: tuple[int, int]) -> str | None:
    """Upscale out_dir/f####.png to `size` into out_dir/up/ (x4 model, then a lanczos step down). Returns the
    ffmpeg input pattern, or None when the model is missing. Already-upscaled frames are kept."""
    if not available():
        return None
    import numpy as np
    from PIL import Image

    src, dst = job["out_dir"], os.path.join(job["out_dir"], "up")
    os.makedirs(dst, exist_ok=True)
    names = sorted(f for f in os.listdir(src) if f.startswith("f") and f.endswith(".png"))
    stamp = os.path.join(dst, f"size_{size[0]}x{size[1]}")
    if not os.path.isfile(stamp):
        for f in os.listdir(dst):
            os.remove(os.path.join(dst, f))
    for n in names:
        out = os.path.join(dst, n)
        if os.path.isfile(out) and os.path.getmtime(out) >= os.path.getmtime(os.path.join(src, n)):
            continue  # L30: a re-rendered plate is newer than its old upscale, so it is redone
        im = Image.open(os.path.join(src, n)).convert("RGB")
        x = (np.asarray(im, dtype=np.float32) / 255.0).transpose(2, 0, 1)[None]
        y = _sess().run(None, {"x": x})[0][0].transpose(1, 2, 0)
        up = Image.fromarray((np.clip(y, 0, 1) * 255 + 0.5).astype(np.uint8))
        up.resize(size, Image.LANCZOS).save(out + ".tmp.png")
        os.replace(out + ".tmp.png", out)
    open(stamp, "w").close()
    logger.info(f"upscale: shot {job.get('index')} {len(names)} frames -> {size[0]}x{size[1]} (realesr-animevideov3)")
    return os.path.join(dst, "f%04d.png")
