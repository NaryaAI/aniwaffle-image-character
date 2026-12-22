"""Redraw one part of the face per state, inside a hard mask, and turn the result into a small transparent cell.

Everything works on a square crop around the face (SIDE x SIDE). The model may repaint only the masked area; the
result is registered onto the original, its tint corrected, checked by a second model and blended in with a soft edge.
"""
import threading

import cv2
import numpy as np
from PIL import Image

from . import gemini

SIDE, CELL = 1024, 512
cv2.setNumThreads(1)
work = threading.BoundedSemaphore(2)   # picture math at the same time; keeps memory flat however many states are waiting for a model
LOCK = ("Edit ONLY the facial expression of this character. Keep exactly the same art style, line weight, colors, shading, "
        "face shape, head position, hair, accessories, clothing, framing and background, pixel for pixel. "
        "Do not shift, zoom, rotate or redraw anything else. ")
CALM = " Any frown must be gone: the eyebrows must not slant down toward the nose."
# state: (part of the face, instruction, what the checker must see)
STATES = {
    "blink": ("eyes", "Close the eyes completely, as in the middle of a natural relaxed blink: eyelids fully shut, drawn as a downward-curving lash line, "
                      "no iris or white visible. Eyebrows and mouth stay the same.", "every visible eye is fully closed"),
    "eyes-open": ("eyes", "Open the eyes naturally, looking straight ahead, in the same art style and with a fitting iris color. Eyebrows and mouth stay the same.", "every visible eye is open"),
    "mouth-half": ("mouth", "Open the mouth slightly in a small relaxed speaking shape, as if saying 'eh'. Eyes and eyebrows stay the same.", "the mouth is slightly open"),
    "mouth-wide": ("mouth", "Open the mouth clearly, as if saying 'ah' while talking, showing the dark inside of the mouth. Eyes and eyebrows stay the same.", "the mouth is clearly open"),
    "mouth-closed": ("mouth", "Close the mouth into a gentle relaxed closed-mouth smile, lips together, no teeth visible. Eyes and eyebrows stay the same.", "the mouth is closed"),
    "happy": ("face", "Make the character look delighted: eyes open and bright, raised cheeks with a soft blush, happy closed-mouth smile.", "the face reads as happy"),
    "shy": ("face", "Make the character look embarrassed and shy: obvious blush across both cheeks, eyes glancing to the side, eyebrows slightly tilted up in the middle, "
                    "small closed wavering mouth." + CALM, "the face reads as shy or embarrassed, with a blush, not angry"),
    "surprised": ("face", "Make the character look surprised: eyes wide open with small pupils, eyebrows raised high and arched, small round open mouth." + CALM,
                  "the face reads as surprised, wide eyes, open mouth, not angry"),
    "sad": ("face", "Make the character look sad: inner ends of the eyebrows raised, eyes slightly lowered and glistening, closed mouth with the corners turned down." + CALM,
            "the face reads as sad, not angry"),
}
OK, BAD = {"type": "boolean"}, {"type": "boolean"}
CHECK = {"type": "object", "properties": {
    "expected_state_reached": OK,
    "eye_color_kept": {**OK, "description": "false if any iris color differs from the original or the two irises no longer match as in the original. true if eyes are closed"},
    "features_complete": {**OK, "description": "false if an eyebrow, eye, lip, glasses, eyepatch or hair strand is cut off, doubled, missing or broken compared with the original"},
    "visible_seam_or_patch": {**BAD, "description": "true if a pasted patch, hard edge, color block or halo is visible on the skin or hair"},
    "same_character": OK,
    "worst_problem": {"type": "string", "description": "one short sentence, or 'none'"},
}, "required": ["expected_state_reached", "eye_color_kept", "features_complete", "visible_seam_or_patch", "same_character", "worst_problem"]}


def crop_box(an):
    x0, y0, x1, y1 = an["face"]
    return (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0) * 0.8


def matrix(an):
    cx, cy, r = crop_box(an)
    s = SIDE / (2 * r)
    return np.array([[s, 0, -(cx - r) * s], [0, s, -(cy - r) * s]], np.float64)


def crop(im, an):
    m = matrix(an)
    return cv2.warpAffine(np.asarray(im), m, (SIDE, SIDE), flags=cv2.INTER_CUBIC if m[0, 0] > 1 else cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)


def to_crop(b, m):
    return [b[0] * m[0, 0] + m[0, 2], b[1] * m[1, 1] + m[1, 2], b[2] * m[0, 0] + m[0, 2], b[3] * m[1, 1] + m[1, 2]] if b else None


def _round_box(box, gx, gt, gb):
    """Filled rounded region around `box`, grown by fractions of its own size (sides, top, bottom)."""
    out = np.zeros((SIDE, SIDE), np.uint8)
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    x0, x1, y0, y1 = x0 - gx * w, x1 + gx * w, y0 - gt * h, y1 + gb * h
    r = min(x1 - x0, y1 - y0) * 0.45
    p = cv2.ellipse2Poly((0, 0), (int(r), int(r)), 0, 0, 360, 12)
    pts = np.concatenate([p + [int(x), int(y)] for x in (x0 + r, x1 - r) for y in (y0 + r, y1 - r)])
    cv2.fillConvexPoly(out, cv2.convexHull(pts.astype(np.int32)), 255)
    return out


def region(kind, an):
    """The area a state may repaint. A covered mouth is never repainted."""
    m = matrix(an)
    f, mouth = to_crop(an["face"], m), to_crop(an["mouth"], m)
    fw, fh = f[2] - f[0], f[3] - f[1]
    out = np.zeros((SIDE, SIDE), np.uint8)
    if kind in ("eyes", "face"):
        for e in filter(None, (to_crop(an["eye_on_image_left"], m), to_crop(an["eye_on_image_right"], m))):
            h = max(e[3] - e[1], (e[2] - e[0]) * 0.45)
            cy = (e[1] + e[3]) / 2
            out |= _round_box([e[0], cy - h / 2, e[2], cy + h / 2], 0.18, 0.28 if kind == "eyes" else 1.25, 0.30)
    if kind in ("mouth", "face") and mouth:
        cx, cy = (mouth[0] + mouth[2]) / 2, (mouth[1] + mouth[3]) / 2
        w = max(mouth[2] - mouth[0], fw * 0.22)
        top, bot = min(mouth[1], cy - fh * 0.035), max(mouth[3], cy + fh * 0.12)
        out |= _round_box([cx - w / 2, top, cx + w / 2, min(bot, f[3] - fh * 0.03)], 0.28, 0.25, 0.10)
    if kind == "face":  # join eyes and mouth over the cheeks
        cv2.fillConvexPoly(out, cv2.convexHull(cv2.findNonZero(out)), 255)
    return out


def _align(base, cand, ignore):
    """Register cand onto base using everything outside the edited area. Works at half size, which is accurate enough and 4x cheaper."""
    small = lambda a: cv2.GaussianBlur(cv2.cvtColor(cv2.resize(a, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY), (0, 0), 1)
    keep = cv2.resize(cv2.dilate(ignore, np.ones((31, 31), np.uint8)), None, fx=.5, fy=.5, interpolation=cv2.INTER_NEAREST) == 0
    warp = np.eye(2, 3, dtype=np.float32)
    try:
        _, warp = cv2.findTransformECC(small(base), small(cand), warp, cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-6),
                                       (keep * 255).astype(np.uint8), 5)
    except cv2.error:
        return cand
    warp[:, 2] *= 2
    pts = np.array([[0, 0, 1], [SIDE, 0, 1], [0, SIDE, 1], [SIDE, SIDE, 1]], np.float32)
    if np.abs(pts @ warp.T - pts[:, :2]).max() > SIDE * .15:  # a wild fit is worse than none; the checker decides
        return cand
    return cv2.warpAffine(cand, warp, (SIDE, SIDE), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


def soft(mask, px=10):
    inner = cv2.erode(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(px * 2) | 1,) * 2))
    return cv2.GaussianBlur(inner, (0, 0), px * 0.6).astype(np.float32) / 255


def _match_tint(base, cand, mask):
    ring = (cv2.dilate(mask, np.ones((41, 41), np.uint8)) > 0) & (mask == 0)
    d = np.median(base[ring].astype(np.float32) - cand[ring].astype(np.float32), axis=0)
    return np.clip(cand.astype(np.float32) + d, 0, 255).astype(np.uint8)


def draw(base, an, state):
    """One attempt. Returns the face crop with the new state blended in."""
    kind, text, _ = STATES[state]
    mask = region(kind, an)
    out = gemini.edit([("base_image", Image.fromarray(base)), ("mask", Image.fromarray(mask)), LOCK + text])
    with work:
        cand = _match_tint(base, _align(base, np.asarray(out.resize((SIDE, SIDE), Image.LANCZOS)), mask), mask)
        a = soft(mask)[..., None]
        return (base * (1 - a) + cand * a).round().astype(np.uint8)


def check(base, comp, an, state):
    """A second model compares the result with the original. Returns (passed, worst problem)."""
    want = STATES[state][2]
    if state == "surprised" and not an["mouth"]:
        want = "the visible part of the face reads as surprised, wide eyes; the mouth is covered in both pictures and must stay covered"
    f = to_crop(an["face"], matrix(an))
    box = [max(0, int(f[0] - 60)), max(0, int(f[1] - 60)), min(SIDE, int(f[2] + 60)), min(SIDE, int(f[3] + 60))]
    d = gemini.ask(["Image 1, the original:", Image.fromarray(base).crop(box), "Image 2, the edited version:", Image.fromarray(comp).crop(box),
                    f"Image 2 should be the same drawing with only the expression changed so that {want}. "
                    "Compare them strictly, looking at each eye, each eyebrow, the mouth and the skin around them. Small stylistic changes of the expression itself are fine."], CHECK)
    good = d["expected_state_reached"] and d["eye_color_kept"] and d["features_complete"] and d["same_character"] and not d["visible_seam_or_patch"]
    return good, d["worst_problem"]


def cell(rgb, an, kind):
    """CELL x CELL RGBA picture that covers what is below it. Mouth cells reach past the painted area, so the corners of
    a wide smile do not stay visible around an open mouth."""
    r = region(kind, an)
    if kind == "mouth":
        f = to_crop(an["face"], matrix(an))
        w, h = f[2] - f[0], f[3] - f[1]
        ys, xs = np.nonzero(r)
        mw, mh = xs.max() - xs.min(), ys.max() - ys.min()
        r = r | _round_box([xs.min(), ys.min(), xs.max(), ys.max()], 0.1 * w / mw, 0.05 * h / mh, 0.03 * h / mh)
    small = lambda a: cv2.resize(a, (CELL, CELL), interpolation=cv2.INTER_AREA)
    return Image.fromarray(np.dstack([small(rgb), small((soft(r) * 255).round().astype(np.uint8))]))


def paste_back(im, comp, an, kind):
    """Put an edited crop back into the full picture."""
    inv = np.linalg.inv(np.vstack([matrix(an), [0, 0, 1]]))[:2]
    back = cv2.warpAffine(comp, inv, im.size, flags=cv2.INTER_AREA)
    a = cv2.warpAffine((soft(region(kind, an)) * 255).astype(np.uint8), inv, im.size)[..., None] / 255
    return Image.fromarray((np.asarray(im) * (1 - a) + back * a).round().astype(np.uint8))
