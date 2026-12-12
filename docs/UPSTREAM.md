# 上游接口实测存档

> 这份文件记录**当时**的真实响应指纹。上游改字段时以这里为基线排查。
> 由 `scripts/probe_temp_mail.py` / `scripts/probe_kitesim.py` 追加。

## Kitesim（`https://api.kitesim.co`）

约定：鉴权头 `token: <32位hex>`；信封 `{code,message,data}`；`code==200` 成功。

### 错误码

| code | 场景 |
|---|---|
| 9004 | 图形验证码错误/过期（一次性，需重取图） |
| 1100 | 用户不存在（登录先查账号后验验证码） |
| 0012 | 签名校验失败 —— `tradeInformation` 被序列化成带空格 |
| 9105 | 号码已被他人购买 |
| 9108 | 存在未支付订单（eSIM/号码卡文案不同） |
| 9116 | 该套餐每个账号限购一次（实际含义：账号已有生效号码） |
| 401 | token 失效 |

### 关键实测样本

`GET /countryCode/getPhoneNumber/CA` → 20~30 个号码，`buyPrice` 均为 1.0。

`GET /package/getNumberPackageList?countryCode=CA&phoneNumber=...` →

```json
[{"id":"1958014808238002177","durationType":2,"durationValue":3,
  "buyPrice":1.0,"originalPrice":15.8,"autoRenewPrice":1.0},
 {"id":"1958014854161436673","durationType":3,"durationValue":6,
  "buyPrice":28.8,"originalPrice":0.0,"autoRenewPrice":28.8}]
```

`POST /userPhonePurchase/buyPhoneNumberOrder` →

```json
{"orderNo":"2131377262970933248","phoneNumber":"16134907519","countryCode":"CA",
 "durationType":2,"durationValue":3,"packagePrice":1.0,"autoRenewPrice":1.0,
 "discountAmount":0,"paidAmount":1.0}
```

`POST /payment/create`（号码卡，alipay） →

```json
{"returnCode":"0000","returnMsg":"Successful trade","resultCode":"P000",
 "resultMsg":"订单处理中","outTransNo":"P_2131377262970933248_183675_871352",
 "transNo":null,"codeUrl":null,
 "payInfo":"{\"action\":\"https://api-sea-global.alipayplus.com/gateway.do?_input_charset=UTF-8\",
            \"total_fee\":\"7.75\",\"currency\":\"HKD\",\"out_trade_no\":\"2026121177109422\",
            \"sign\":\"...\",\"sign_type\":\"MD5\",\"service\":\"create_forex_trade_wap\", ...}"}
```

`POST /payment/query` 支付成功 →

```json
{"returnCode":"0000","returnMsg":"Successful trade","resultCode":"0000",
 "resultMsg":"Successful trade","transNo":"2026121177109422",
 "bankTradeNo":"2026121199401001210276733750","payTime":"20261211211514",
 "signType":"RSA2"}
```

支付后的订单详情额外出现：`orderStatus:2`、`paymentTime`、`channelPayAmount:7.75`、
`channelCurrency:"HKD"`、`transactionId`、`expireTime = paymentTime + 3 个月`（$1 档）。

`GET /userPhonePurchase/seePhoneNubmerSms?orderId=103588&phoneNumber=16134907519` →

```json
{"orderInfo":{...},"noteList":[{"id":1,"caller":"+1...","callee":"1613...",
  "content":"...","sendTime":"2026-12-11 21:40:12","createTime":"...","sign":"..."}]}
```

未支付时 `noteList` 恒为空；只传 `orderId` 或只传 `phoneNumber` 都回 `500 Server Exception`。

## temp-mail（`https://temp-mail.api.kaoqy.me`）

| 探测 | 结果 | 结论 |
|---|---|---|
| `GET /api/settings`（带地址 JWT） | 200 `{address, send_balance}` | 读信必须带地址 JWT |
| `POST /api/new_address`（无凭据） | **400 人机验证检查失败** | 公开建箱需要 Turnstile，不可用 |
| `GET /admin/address?limit=1` | **401 您需要提供管理员密码才能访问此页面** | 管理域存在，需管理员密码 |
| `POST /admin/new_address` | 401 同上 | 用官方管理接口建箱 |
| `GET /admin/user_mail`、`/admin/statistics` | 401 同上 | 管理域可用 |
| `GET /openapi.json` | 404 | 无 OpenAPI 文档 |
| `GET /api/parsed_mails`（缺 UA） | 403 | **请求必须带浏览器 UA** |

建箱请求（实现默认值，字段以实测响应为准）：

```
POST {MAIL_BASE}/admin/new_address
x-admin-auth: {MAIL_ADMIN_PASSWORD}
{"name":"ks12345678","domain":"kaoqy.me","enablePrefix":true}
```

兼容解析：地址取 `address|email|mail|name`；JWT 取 `jwt|token|address_jwt|access_token`
（有的版本不返回 JWT，此时走 `static_pool` 或按版本对应接口再取）。
