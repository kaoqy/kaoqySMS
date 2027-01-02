"""MCP（Model Context Protocol）Streamable HTTP 端点。

用户中心创建 API Key 后，Agent 用 ``Authorization: Bearer ksms_...`` 连接
``/api/mcp``，即可在授权范围内读取号码与验证码。这里只暴露站点使用期，
绝不返回 KiteSim 的真实到期时间。
"""
from __future__ import annotations

import json
import time
from typing import Any

from fastapi import APIRouter, Body, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from .. import __version__
from ..db import get_db
from ..expiry import expiry_iso, shanghai_now
from ..models import ApiKey, Number, Sms, User
from ..services import api_keys, entitlements, settings_store
from ..services import sms as sms_service
from ..traffic import RateLimiter

router = APIRouter()
_limiter = RateLimiter()

SUPPORTED_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_VERSION = SUPPORTED_VERSIONS[0]
MAX_LIMIT = 100
MAX_WAIT = 60

INSTRUCTIONS = (
    "kaoqySMS MCP：先用 list_numbers 查看这个 Key 可访问的号码，再用 list_messages 或 "
    "get_latest_code 读取验证码。传入 refresh=true 会立即向上游刷新一次，受速率限制。"
    "返回的日期都是站点使用期，不是号码在 KiteSim 的真实到期时间。"
)

TOOLS = [
    {
        "name": "list_numbers",
        "title": "列出可访问号码",
        "description": "列出该 API Key 授权范围内的号码、站点使用期剩余天数，以及服务状态。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "get_number",
        "title": "号码详情",
        "description": "读取单个号码的授权信息、使用期与服务状态。",
        "inputSchema": {
            "type": "object",
            "properties": {"number_id": {"type": "integer", "minimum": 1}},
            "required": ["number_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "list_messages",
        "title": "读取短信",
        "description": "读取号码归属期间入库的短信；refresh=true 时先向上游即时刷新一次。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "number_id": {"type": "integer", "minimum": 1},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
                "refresh": {"type": "boolean"},
            },
            "required": ["number_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "openWorldHint": False},
    },
    {
        "name": "get_latest_code",
        "title": "获取最新验证码",
        "description": "返回最近一条包含验证码的短信；refresh=true 时先刷新。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "number_id": {"type": "integer", "minimum": 1},
                "refresh": {"type": "boolean"},
            },
            "required": ["number_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "openWorldHint": False},
    },
    {
        "name": "wait_for_code",
        "title": "等待验证码",
        "description": f"在最多 {MAX_WAIT} 秒内等待新的验证码；期间按间隔即时刷新上游。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "number_id": {"type": "integer", "minimum": 1},
                "timeout_seconds": {"type": "integer", "minimum": 5, "maximum": MAX_WAIT},
            },
            "required": ["number_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "openWorldHint": False},
    },
    {
        "name": "refresh_number",
        "title": "立即刷新号码",
        "description": "绕过后台轮询立即抓取一次短信，并把该号码的后台轮询计划重新开始计时。",
        "inputSchema": {
            "type": "object",
            "properties": {"number_id": {"type": "integer", "minimum": 1}},
            "required": ["number_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "openWorldHint": False},
    },
]


class ToolError(Exception):
    def __init__(self, message: str, *, retry_after: int = 0):
        super().__init__(message)
        self.message = message
        self.retry_after = retry_after


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str)


def _tool_ok(data: dict, text: str | None = None) -> dict:
    return {"content": [{"type": "text", "text": text or _json(data)}],
            "structuredContent": data, "isError": False}


def _tool_error(message: str, retry_after: int = 0) -> dict:
    payload = {"error": message}
    if retry_after:
        payload["retry_after"] = retry_after
    return {"content": [{"type": "text", "text": _json(payload)}], "isError": True}


def _number_id(args: dict) -> int:
    value = args.get("number_id")
    if type(value) is not int or not 0 < value < 2**63:
        raise ToolError("number_id 必须是有效的号码 ID")
    return value


def _find_number(db: Session, key: ApiKey, number_id: int) -> Number:
    number = db.query(Number).filter(Number.id == number_id,
                                     Number.owner_user_id == key.user_id).first()
    if number is None or not api_keys.allows(key, number):
        raise ToolError("号码不存在或不在这个 API Key 的授权范围内")
    return number


def _serialize(number: Number, now) -> dict:
    validity = entitlements.validity(number, now)
    state = entitlements.service_state(number, now)
    if validity["expired"]:
        status = "entitlement_expired"
    elif state == "ended":
        status = "service_ended"
    else:
        status = "active"
    return {
        "number_id": number.id,
        "provider": number.provider or "kitesim",
        "phone": number.phone_number,
        "phone_display": number.phone_display or number.phone_number,
        "country_code": number.country_code,
        "label": number.label,
        "status": status,
        "service_state": state,
        "entitlement_expire_at": validity["expire_at"],
        "days_left": validity["days_left"],
        "remaining_seconds": validity["remaining_seconds"],
        "sms_count": number.sms_count or 0,
    }


def _check_refresh_allowed(key: ApiKey, number: Number) -> int:
    """返回需要等待的秒数；允许时返回 0。"""
    limit = max(1, settings_store.get_int("mcp_refresh_limit", 6))
    interval = max(3, settings_store.get_int("mcp_refresh_interval", 10))
    per_key = _limiter.consume(f"mcp-refresh-key:{key.id}", limit, 60)
    if not per_key.allowed:
        return per_key.retry_after
    per_number = _limiter.consume(f"mcp-refresh-number:{key.id}:{number.id}", 1, interval)
    if not per_number.allowed:
        return per_number.retry_after
    return 0


def _refresh(db: Session, key: ApiKey, number: Number) -> dict:
    wait = _check_refresh_allowed(key, number)
    if wait:
        raise ToolError(f"刷新过于频繁，请 {wait} 秒后再试", retry_after=wait)
    result = sms_service.request_refresh(db, number)
    if not result["refreshed"]:
        if result["reason"] == "cooldown":
            raise ToolError(f"上游限流冷却中，请 {result['retry_after']} 秒后再试",
                            retry_after=result["retry_after"])
        if result["reason"] == "inactive":
            raise ToolError("该号码当前不在生效状态，无法刷新")
        raise ToolError("该号码正在刷新中，请稍后再试", retry_after=result["retry_after"] or 3)
    return result


def _messages(db: Session, key: ApiKey, number: Number, limit: int) -> list[dict]:
    rows = (db.query(Sms)
            .filter(Sms.number_id == number.id, Sms.direction == "inbound",
                    Sms.owner_user_id == key.user_id)
            .order_by(Sms.id.desc()).limit(limit).all())
    return [{"id": row.id, "sender": row.sender, "content": row.content, "code": row.code,
             "send_time": row.send_time,
             "received_at": row.fetched_at.isoformat() if row.fetched_at else None}
            for row in rows]


def _call_tool(db: Session, key: ApiKey, name: str, args: dict) -> dict:
    now = shanghai_now()
    if name == "list_numbers":
        rows = api_keys.scope_numbers(db, key)
        items = [_serialize(number, now) for number in rows]
        return _tool_ok({"numbers": items, "total": len(items),
                         "refresh_limit_per_minute": settings_store.get_int("mcp_refresh_limit", 6)})

    if name == "get_number":
        number = _find_number(db, key, _number_id(args))
        return _tool_ok(_serialize(number, now))

    if name == "list_messages":
        number = _find_number(db, key, _number_id(args))
        if not entitlements.is_active(number, now):
            raise ToolError("该号码的站点使用期已结束，请先在用户中心续期")
        limit = args.get("limit", 20)
        if type(limit) is not int or not 1 <= limit <= MAX_LIMIT:
            raise ToolError(f"limit 必须是 1–{MAX_LIMIT} 的整数")
        result = None
        refresh_error = None
        if args.get("refresh", True):
            try:
                result = _refresh(db, key, number)
            except ToolError as exc:
                # 限流时仍然返回已入库的短信，并说明本次没有刷新。
                refresh_error = exc.message
        db.refresh(number)
        items = _messages(db, key, number, limit)
        data = {"number": _serialize(number, shanghai_now()), "messages": items,
                "total": len(items), "refreshed": bool(result),
                "added": result["added"] if result else 0,
                "fetched_at": expiry_iso(shanghai_now())}
        if refresh_error:
            data["refresh_error"] = refresh_error
        return _tool_ok(data)

    if name == "get_latest_code":
        number = _find_number(db, key, _number_id(args))
        if not entitlements.is_active(number, now):
            raise ToolError("该号码的站点使用期已结束，请先在用户中心续期")
        if args.get("refresh", False):
            _refresh(db, key, number)
            db.refresh(number)
        row = (db.query(Sms)
               .filter(Sms.number_id == number.id, Sms.direction == "inbound",
                       Sms.owner_user_id == key.user_id,
                       Sms.code.is_not(None))
               .order_by(Sms.id.desc()).first())
        if row is None:
            return _tool_ok({"number": _serialize(number, shanghai_now()), "code": None,
                             "message": "还没有收到包含验证码的短信"},
                            text=_json({"code": None, "message": "还没有收到包含验证码的短信"}))
        return _tool_ok({"number": _serialize(number, shanghai_now()),
                         "code": row.code, "content": row.content, "sender": row.sender,
                         "send_time": row.send_time,
                         "message_id": row.id})

    if name == "wait_for_code":
        number = _find_number(db, key, _number_id(args))
        if not entitlements.is_active(number, now):
            raise ToolError("该号码的站点使用期已结束，请先在用户中心续期")
        timeout = args.get("timeout_seconds", 30)
        if type(timeout) is not int or not 5 <= timeout <= MAX_WAIT:
            raise ToolError(f"timeout_seconds 必须是 5–{MAX_WAIT} 的整数")
        deadline = time.monotonic() + timeout
        last_error = ""
        while True:
            try:
                _refresh(db, key, number)
            except ToolError as exc:
                last_error = exc.message
            db.refresh(number)
            row = (db.query(Sms)
                   .filter(Sms.number_id == number.id, Sms.direction == "inbound",
                           Sms.owner_user_id == key.user_id,
                           Sms.code.is_not(None))
                   .order_by(Sms.id.desc()).first())
            if row is not None:
                return _tool_ok({"number": _serialize(number, shanghai_now()),
                                 "code": row.code, "content": row.content, "sender": row.sender,
                                 "send_time": row.send_time, "message_id": row.id,
                                 "waited": True})
            if time.monotonic() >= deadline:
                return _tool_ok({"number": _serialize(number, shanghai_now()), "code": None,
                                 "message": last_error or f"{timeout} 秒内没有收到新的验证码"},
                                text=_json({"code": None,
                                            "message": last_error or f"{timeout} 秒内没有收到新的验证码"}))
            time.sleep(min(5.0, max(1.0, deadline - time.monotonic())))

    if name == "refresh_number":
        number = _find_number(db, key, _number_id(args))
        result = _refresh(db, key, number)
        db.refresh(number)
        return _tool_ok({"number": _serialize(number, shanghai_now()),
                         "added": result["added"], "refreshed": True})

    raise ToolError(f"未知工具：{name}")


def _rpc_error(request_id: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _handle(db: Session, key: ApiKey, message: dict) -> dict | None:
    method = message.get("method")
    request_id = message.get("id")
    is_notification = "id" not in message
    if not isinstance(method, str):
        return None if is_notification else _rpc_error(request_id, -32600, "无效的 JSON-RPC 请求")

    if is_notification:
        return None  # notifications/initialized 等无需响应
    if method == "initialize":
        requested = message.get("params", {}).get("protocolVersion") \
            if isinstance(message.get("params"), dict) else None
        version = requested if requested in SUPPORTED_VERSIONS else DEFAULT_VERSION
        return {"jsonrpc": "2.0", "id": request_id, "result": {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "kaoqySMS", "version": __version__},
            "instructions": INSTRUCTIONS,
        }}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = message.get("params")
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return _rpc_error(request_id, -32602, "tools/call 参数不正确")
        arguments = params.get("arguments")
        if not isinstance(arguments, dict):
            arguments = {}
        try:
            result = _call_tool(db, key, params["name"], arguments)
        except ToolError as exc:
            result = _tool_error(exc.message, exc.retry_after)
        except Exception:
            db.rollback()
            result = _tool_error("工具执行失败，请稍后重试")
        return {"jsonrpc": "2.0", "id": request_id, "result": result}
    return _rpc_error(request_id, -32601, f"不支持的方法：{method}")


def _api_key_from(request: Request, db: Session) -> tuple[ApiKey, User] | None:
    header = request.headers.get("authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else None
    return api_keys.resolve(db, token or request.headers.get("x-api-key"))


@router.post("/mcp")
def mcp_endpoint(request: Request, payload: Any = Body(default=None),
                 db: Session = Depends(get_db)):
    if not settings_store.get_bool("mcp_enabled", True):
        return JSONResponse(status_code=403, content={
            "ok": False, "error": {"code": "MCP_DISABLED", "message": "管理员未启用 MCP 接入"}})
    if isinstance(payload, list) and len(payload) > 20:
        return JSONResponse(status_code=400, content={
            "ok": False, "error": {"code": "BATCH_TOO_LARGE",
                                   "message": "JSON-RPC batch 最多 20 条"}})
    resolved = _api_key_from(request, db)
    if resolved is None:
        ip = request.client.host if request.client else "unknown"
        if not _limiter.consume(f"mcp-invalid:{ip}", 30, 60).allowed:
            return JSONResponse(status_code=429, content={
                "ok": False, "error": {"code": "RATE_LIMITED", "message": "请求过于频繁"}})
        return JSONResponse(status_code=401, headers={
            "WWW-Authenticate": 'Bearer realm="kaoqySMS MCP"'}, content={
            "ok": False, "error": {"code": "API_KEY_INVALID",
                                   "message": "API Key 无效、已撤销或已过期"}})
    key, user = resolved
    if not user.password_set:
        return JSONResponse(status_code=403, content={
            "ok": False, "error": {"code": "PASSWORD_SETUP_REQUIRED",
                                   "message": "请先在用户中心设置站点密码"}})

    limit = 240
    cost = len(payload) if isinstance(payload, list) else 1
    decision = _limiter.consume(f"mcp-request:{key.id}", limit, 60)
    for _ in range(cost - 1):
        if decision.allowed:
            decision = _limiter.consume(f"mcp-request:{key.id}", limit, 60)
    if not decision.allowed:
        return JSONResponse(status_code=429, headers={"Retry-After": str(decision.retry_after)}, content={
            "ok": False, "error": {"code": "RATE_LIMITED", "message": "MCP 请求过于频繁"}})

    api_keys.touch(db, key)
    if isinstance(payload, list):
        batch = [response for message in payload if isinstance(message, dict)
                 and (response := _handle(db, key, message)) is not None]
        if not batch:
            return Response(status_code=202)
        return JSONResponse(content=batch)
    if not isinstance(payload, dict):
        return JSONResponse(content=_rpc_error(None, -32700, "无法解析的请求"))
    response = _handle(db, key, payload)
    if response is None:
        return Response(status_code=202)
    return JSONResponse(content=response)


@router.get("/mcp")
def mcp_info():
    return JSONResponse(status_code=405, headers={"Allow": "POST"}, content={
        "ok": False, "error": {"code": "METHOD_NOT_ALLOWED",
                               "message": "MCP 使用 Streamable HTTP：请向此地址发送 JSON-RPC POST 请求"}})
