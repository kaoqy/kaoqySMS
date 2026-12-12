"""复用 kitesim-tool 的验证码识别实现（只改模型路径）。"""
from .ocr import classify, read_captcha, segment, solve_captcha  # noqa: F401
