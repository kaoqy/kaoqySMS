"""验证码识别：模型可加载、真实样本能出 4 字符、空白图不强行出结果。"""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from backend.app.vendor.kitesim import ocr

FIXTURES = Path(__file__).parent / "fixtures" / "captcha"
ALLOWED = set("23456789ABCDEFGHJKMNPQRSTUVXYZ")


def test_model_loads():
    tpl, lab = ocr._load_model()
    assert tpl.shape[1] == ocr.NW * ocr.NH
    assert len(lab) == tpl.shape[0]
    assert set(str(x) for x in set(lab)) <= ALLOWED


def test_real_samples():
    files = sorted(FIXTURES.glob("*.png"))
    assert files, "fixtures/captcha 为空"
    for path in files:
        result = ocr.read_captcha(path.read_bytes())
        assert result is not None
        code, weak = result
        assert len(code) == 4
        assert set(code) <= ALLOWED


def test_blank_image_no_result():
    buf = io.BytesIO()
    Image.new("RGB", (120, 40), (255, 255, 255)).save(buf, format="PNG")
    assert ocr.segment(buf.getvalue()) is None
