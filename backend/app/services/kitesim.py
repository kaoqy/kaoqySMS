"""兼容垫片：KiteSim 客户端已移入 providers/kitesim/client.py（v0.3.0）。

把本模块别名到真实 client 模块，保证旧 import 路径与对模块属性的
monkeypatch（_throttle/_make_client 等）作用于同一模块对象。
新代码请经 backend.app.providers 注册表访问上游，不要再 import 这里。
"""
import sys as _sys

from ..providers.kitesim import client as _client

_sys.modules[__name__] = _client
