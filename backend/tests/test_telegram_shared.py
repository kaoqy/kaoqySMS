"""Shared-bot delivery never forwards public SMS and reports only aggregate counts."""
from datetime import date, datetime
from uuid import uuid4

from backend.app.db import session_scope
from backend.app.models import Account, Number, Sms, TelegramReport
from backend.app.services import notify

TOKEN = "12345678:example_shared_token_0000"


def _lines(db):
    account = Account(email=f"report-{uuid4().hex}@example.test")
    db.add(account)
    db.flush()
    numbers = [Number(account_id=account.id, phone_number=f"1613555012{i}", is_public=i == 0)
               for i in range(3)]
    db.add_all(numbers)
    db.flush()
    return numbers


def test_admin_sms_explicit_selection_and_public_suppression(monkeypatch):
    with session_scope() as db:
        public, private, unselected = _lines(db)
        numbers = [public, private, private, unselected]
        rows = [Sms(number_id=n.id, remote_id=str(i), content=f"fixture SMS {i}", was_public=i == 2)
                for i, n in enumerate(numbers)]
        db.add_all(rows)
        db.commit()
        ids = frozenset([public.id, private.id])
        monkeypatch.setattr(notify, "shared_bot", lambda: notify.BotConfig(TOKEN, admin_chat="-101", number_ids=ids))
        sent = []
        monkeypatch.setattr(notify, "send_via", lambda *args: sent.append(args) or True)
        assert [notify.push_sms(db, n, row) for n, row in zip(numbers, rows, strict=True)] == [False, True, False, False]
        assert not notify.push_sms(db, private, rows[1])
        assert len(sent) == 1 and sent[0][:2] == (TOKEN, "-101") and "fixture SMS 1" in sent[0][2]


def test_report_uses_shanghai_day_sends_counts_once_and_never_contains_messages(monkeypatch):
    day = date(2060, 3, 3)
    sent = []
    monkeypatch.setattr(notify, "shared_bot", lambda: notify.BotConfig(TOKEN, admin_chat="-101", daily_report=True))
    monkeypatch.setattr(notify, "send_via", lambda *args: sent.append(args) or True)
    with session_scope() as db:
        public, private, _ = _lines(db)
        for i, (n, stamp, exposed) in enumerate([
            (private, datetime(2060, 3, 2, 16), False),  # inclusive midnight in Shanghai
            (private, datetime(2060, 3, 3, 16), False),  # exclusive next midnight
            (private, datetime(2060, 3, 3, 11), True),
            (public, datetime(2060, 3, 3), False),
        ]):
            db.add(Sms(number_id=n.id, remote_id=str(i), fetched_at=stamp, content="NO_MESSAGE_BODY", was_public=exposed))
        db.commit()
        assert notify.daily_report(db, day) is True
        assert notify.daily_report(db, day) is False
        assert db.get(TelegramReport, day.isoformat()).sent_at is not None
    assert len(sent) == 1 and sent[0][:2] == (TOKEN, "-101")
    assert "2060-03-03" in sent[0][2] and "入库私有短信：1\n" in sent[0][2]
    assert "NO_MESSAGE_BODY" not in sent[0][2] and "1613555" not in sent[0][2]
