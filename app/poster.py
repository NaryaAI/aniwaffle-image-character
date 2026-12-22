"""What a character needs to stand on a poster: cut out of the picture, the outline of the head, and one color for the page.

Cutting out runs in a process of its own, one at a time. It needs about as much memory as everything else together, so it
is also the first thing the system stops when memory runs short; the character then simply stays inside the frame."""
import os
import subprocess
import sys
import tempfile
import threading

import numpy as np
from PIL import Image

from . import config

MODEL = config.MODELS / "isnetis.onnx"
_one = threading.Lock()


def cut(im):
    """The character's mask as a grey picture of the same size, or None."""
    if not MODEL.exists():
        return None
    with _one, tempfile.TemporaryDirectory() as d:
        im.save(f"{d}/in.png", compress_level=1)
        done = subprocess.run([sys.executable, "-m", "app.poster", f"{d}/in.png", f"{d}/out.png"], cwd=config.ROOT, timeout=90, capture_output=True)
        if done.returncode:
            raise RuntimeError(f"cut-out stopped with {done.returncode}: {done.stderr[-200:]!r}")
        return Image.open(f"{d}/out.png").convert("L")


def _run(src, dst):
    try:
        with open("/proc/self/oom_score_adj", "w") as f:
            f.write("1000")
    except OSError:
        pass
    os.nice(10)
    import onnxruntime as ort
    o = ort.SessionOptions()
    o.intra_op_num_threads = o.inter_op_num_threads = 1
    o.enable_cpu_mem_arena = o.enable_mem_pattern = False
    im = Image.open(src).convert("RGB")
    k = 1024 / max(im.size)
    w, h = round(im.width * k), round(im.height * k)
    x, y = (1024 - w) // 2, (1024 - h) // 2
    a = np.zeros((1, 3, 1024, 1024), np.float32)
    a[0, :, y:y + h, x:x + w] = np.asarray(im.resize((w, h), Image.BICUBIC), np.float32).transpose(2, 0, 1) / 255
    m = ort.InferenceSession(str(MODEL), o, providers=["CPUExecutionProvider"]).run(None, {"img": a})[0][0, 0, y:y + h, x:x + w]
    Image.fromarray((m.clip(0, 1) * 255).round().astype(np.uint8)).resize(im.size, Image.BICUBIC).save(dst)


def rim(mask, face):
    """Where the head ends, so the page can lift it over the frame: `top` in pixels, and whether the picture cuts it off.
    None when the mask missed the face."""
    m = np.asarray(mask) > 127
    x0, y0, x1, y1 = face
    w = x1 - x0
    if m[y0:y1, x0:x1].mean() < .75 or m.mean() > .97:
        return None
    head = m[:y1, max(0, round(x0 - w * .45)):round(x1 + w * .45)]
    rows = np.flatnonzero(head.sum(1) > w * .04)
    return {"top": int(rows[0]), "cut": bool(head[:max(2, m.shape[0] // 150)].sum(1).max() > w * .3)}


def tint(im, mask=None, face=None):
    """One OKLCH color (lightness, chroma, hue) for the page: the strongest color the character wears, not their skin.
    A character without a clear color gets a black and white page."""
    size = (96, max(1, round(96 * im.height / im.width)))
    p = np.asarray(im.resize(size, Image.BOX), np.float32).reshape(-1, 3) / 255
    p = np.where(p <= .04045, p / 12.92, ((p + .055) / 1.055) ** 2.4)
    lms = np.cbrt(p @ np.array([[.4122, .2119, .0883], [.5363, .6807, .2817], [.0514, .1074, .6300]], np.float32))
    light, a, b = lms @ np.array([.2105, .7936, -.0041], np.float32), lms @ np.array([1.9780, -2.4286, .4506], np.float32), lms @ np.array([.0259, .7828, -.8087], np.float32)
    chroma, hue = np.hypot(a, b), np.degrees(np.arctan2(b, a)) % 360
    weight = np.asarray(mask.resize(size, Image.BOX), np.float32).ravel() / 255 if mask else np.ones(len(p), np.float32)
    if face:
        x0, y0, x1, y1 = (np.array(face) * size[0] / im.width).round().astype(int)
        inside = np.zeros(size[::-1], bool)
        inside[y0:y1, x0:x1] = True
        weight = weight * ~inside.ravel()
    skin = (light > .55) & (hue > 25) & (hue < 85) & (chroma < .13)
    votes = weight * np.where(chroma > .022, chroma ** 1.5, 0) * np.where(skin, .15, 1)
    if votes.sum() < .0009 * weight.sum():
        return [.32, 0, 270]
    bins = np.bincount((hue // 10).astype(int) % 36, votes, 36)
    wide = sum(np.roll(bins, n) for n in range(-2, 3))
    off = (hue - (wide.argmax() * 10 + 5) + 180) % 360 - 180
    near = np.abs(off) < 25
    h = float((wide.argmax() * 10 + 5 + (off[near] * votes[near]).sum() / votes[near].sum()) % 360)
    return [*tone(h), round(h)]


def tone(h):
    """How light and how strong a hue is at its best: yellow is only yellow when it is light, blue when it is dark."""
    at = [0, 28, 45, 70, 95, 120, 145, 190, 235, 262, 300, 330, 360]
    return round(float(np.interp(h, at, [.62, .61, .68, .78, .83, .74, .62, .64, .62, .57, .57, .62, .62])), 3), round(float(np.interp(h, at, [.2, .21, .19, .17, .17, .18, .15, .11, .15, .2, .2, .22, .2])), 3)


if __name__ == "__main__":
    _run(*sys.argv[1:])
