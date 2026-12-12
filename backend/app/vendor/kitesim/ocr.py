"""图形验证码识别：颜色分字 + 20x26 模板最近邻 + 置信度门控。

来源：kitesim-tool/kitesim/ocr.py（同一实现，仅把模型路径指向 backend/data/model.npz）
"""
from __future__ import annotations

import base64
import io
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

NW, NH = 20, 26
MAX_DIST = 0.115

_BACKEND_DIR = Path(__file__).resolve().parents[3]
_MODEL_PATH = _BACKEND_DIR / "data" / "model.npz"

_TPL = None
_LAB = None


def _color_groups(im):
    px = im.load()
    w, h = im.size
    buckets = defaultdict(list)
    for y in range(h):
        for x in range(w):
            c = px[x, y]
            if c[0] > 250 and c[1] > 250 and c[2] > 250:
                continue
            buckets[c].append((x, y))
    groups = []
    for c, pts in buckets.items():
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        bw, bh = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        if len(pts) >= 25 and bh >= 12 and bw >= 5:
            groups.append({"color": c, "pts": pts, "x0": min(xs), "x1": max(xs),
                           "y0": min(ys), "y1": max(ys)})
    groups.sort(key=lambda g: g["x0"])
    return groups


def _glyph_mask(im, g):
    arr = np.asarray(im, dtype=np.float32)
    c = np.array(g["color"], dtype=np.float32)
    ink = np.clip(1.0 - np.abs(arr - c).max(axis=2) / 90.0, 0, 1)
    sub = ink[g["y0"]:g["y1"] + 1, g["x0"]:g["x1"] + 1]
    img = Image.fromarray((sub * 255).astype(np.uint8), "L").resize((NW, NH), Image.LANCZOS)
    return (np.asarray(img, dtype=np.float32) / 255.0 > 0.45).astype(np.float32)


def segment(img_bytes: bytes):
    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    gs = _color_groups(im)
    if len(gs) != 4:
        return None
    return [_glyph_mask(im, g) for g in gs]


def _load_model():
    global _TPL, _LAB
    if _TPL is None:
        z = np.load(_MODEL_PATH, allow_pickle=False)
        shape = tuple(int(x) for x in z["shape"])
        _TPL = np.unpackbits(z["tpl"], axis=1)[:, :shape[1]].reshape(shape).astype(np.float32)
        _LAB = z["lab"]
    return _TPL, _LAB


def classify(glyph):
    tpl, lab = _load_model()
    best = np.full(tpl.shape[0], 1e9, dtype=np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            sh = np.roll(np.roll(glyph, dy, axis=0), dx, axis=1)
            np.minimum(best, np.abs(tpl - sh.reshape(-1)).mean(axis=1), out=best)
    order = np.argsort(best)
    i1 = order[0]
    for i in order[1:]:
        if lab[i] != lab[i1]:
            return str(lab[i1]), float(best[i1]), str(lab[i]), float(best[i])
    return str(lab[i1]), float(best[i1]), None, 9e9


def read_captcha(img_bytes: bytes, max_dist: float = MAX_DIST):
    """-> (code, weak)；weak=True 表示匹配距离过大，应换图重试。"""
    gs = segment(img_bytes)
    if gs is None:
        return None
    chars, weak = [], False
    for g in gs:
        ch, d1, _c2, _d2 = classify(g)
        chars.append(ch)
        if d1 > max_dist:
            weak = True
    return "".join(chars), weak


def solve_captcha(client, tries: int = 15) -> tuple[str, str]:
    """client 需要提供 captcha() -> {captchaKey, captchaImageBase64}。"""
    for _ in range(tries):
        r = client.captcha()
        img = base64.b64decode(r["captchaImageBase64"])
        res = read_captcha(img)
        if res is None or res[1]:
            continue
        return res[0], r["captchaKey"]
    raise RuntimeError(f"验证码识别失败（已重试 {tries} 次）")
