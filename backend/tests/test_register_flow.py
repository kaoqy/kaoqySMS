"""一键注册编排：mock 邮箱 provider 与上游客户端。"""
from __future__ import annotations

import secrets

import pytest

from backend.app.db import session_scope
from backend.app.models import Account
from backend.app.services import mailbox as mailbox_service
from backend.app.services import register as register_service
from backend.app.services.kitesim import ApiError


class FakeProvider:
    name = "fake"

    def create(self, name=None, domain=None):
        # 每次给不同地址，避免后台线程与主用例撞唯一索引
        addr = "ks" + secrets.token_hex(4) + "@test.local"
        return mailbox_service.CreatedMailbox(address=addr, jwt="a.b.c", provider="fake")

    def wait_code(self, jwt, timeout=180):
        return "123456"


class FakeKite:
    def __init__(self):
        self.signup_calls = 0
        self.fail_once = True

    def captcha(self):
        return {"captchaKey": "k", "captchaImageBase64": ""}

    def send_email_code(self, email):
        return None

    def sign_up(self, *a, **kw):
        self.signup_calls += 1
        if self.fail_once and self.signup_calls == 1:
            raise ApiError(9004, "图形验证码错误")
        return None

    def sign_in(self, *a, **kw):
        return "tok123"


@pytest.fixture()
def fake_env(monkeypatch):
    provider = FakeProvider()
    kite = FakeKite()
    monkeypatch.setattr(register_service, "get_provider", lambda: provider)
    monkeypatch.setattr(register_service, "KitesimService", lambda *a, **kw: kite)
    monkeypatch.setattr(register_service.ocr, "solve_captcha",
                        lambda c, tries=15: ("AB12", "k"))
    monkeypatch.setattr(register_service.notify, "push_register", lambda *a, **kw: True)
    monkeypatch.setattr(register_service.account_ops, "login_account",
                        lambda db, account, password=None, service=None: "tok123")
    return provider, kite


def test_register_one_success(fake_env):
    _, kite = fake_env
    with session_scope() as db:
        account = Account(email="pending-x@local", password_enc="", status="need_relogin")
        db.add(account)
        db.flush()
        register_service.register_one(db, account, "Passw0rd!1")
        assert account.email.endswith("@test.local")
        assert account.register_state == "logged_in"
        assert kite.signup_calls == 2      # 第一次 9004，第二次成功


def test_register_batch_returns_task(fake_env):
    with session_scope() as db:
        result = register_service.register_batch(db, count=1)
        assert result["task_id"].startswith("reg_")
        assert len(result["account_ids"]) == 1
