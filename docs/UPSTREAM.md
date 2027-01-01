# 上游接口实测存档

> v0.3.0 起上游已插件化（KiteSim 为内置插件），插件接口与开发指南见
> [PROVIDERS.md](PROVIDERS.md)；本文继续记录 KiteSim 原始接口指纹。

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

### US/AU 随机分配（用户实测）

`GET /countryCode/getPhoneNumber/US`、`/AU` **不返回候选列表**，而是抛业务
错误，`message` 形如「美国 US：将为用户随机分配号码」/
「澳大利亚 AU：将为用户随机分配号码」。这不是拉取失败，是随机分配信号：
后端 `is_random_assignment_notice`（`backend/app/services/phone.py`，中英文
random assign 兼容）识别后，仅对 US/AU 合成随机项（`assignment="random"`、
`phone_number=""`、`countries[].error=None`）；CA 等选号国出现同文案仍按
真失败处理；401 仍优先走重登。

随机国套餐用空号码查：`GET /package/getNumberPackageList?countryCode=US&phoneNumber=`
（AU 同理）。套餐非 401 失败/为空时随机项仍返回，`packages=[]`、
`buy_price=null`（价格未知，不编造 0）。

下单同样以空号码直接买：`POST /userPhonePurchase/buyPhoneNumberOrder`
`{"countryCode":"US","phoneNumber":"","packageId":...}`，由上游随机分配；
无套餐时后端明确报 `NO_PACKAGE`、不下单。实际号码以 buy 响应为准、其次
订单详情、最后占位号（空号下单可为空字符串落库），支付确认时订单详情
号码同步到 Number/Order。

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


### 号码续费（v0.1.2 实测）

| 探测 | 结果 |
|---|---|
| `GET /userPhonePurchase/getOrderPage`（**不传 status**） | **500 Server Exception** —— status 必填，按 0..6 全拉再按 orderNo 去重 |
| `GET /userPhonePurchase/getRenewInfo/CA` | `9104 User mismatch`（需要 userId 等额外参数，**没用它**） |
| `GET /package/getNumberPackageList?countryCode=CA&phoneNumber=` | 续费套餐与号码无关，传空号码也行（CA 就那 2 档） |
| `POST /userPhoneRenewal/createRenewalNumberOrder` | 见下方 |

续费下单：

```
POST /userPhoneRenewal/createRenewalNumberOrder
{"phoneNumber":"16134907519","packageId":"1958014808238002177",
 "isSelected":0,"countryCode":"CA","couponId":null,"couponType":null}
→ {"orderNo":"2131576923354779648","paidAmount":1.0,"currency":"USD", ...}
```

支付单与号码卡购买完全一致（`transBusinessType=1`、`goodsDetail="number"`、`currency=HKD`），
实测返回 `total_fee 7.75 HKD`，拼出的支付宝 URL GET 打开是「支付宝付款」收银台。

**订单列表字段**（同步号码用）：`id / orderNo / phoneNumber / countryCode / packageId /
orderStatus / expireTime / serviceExpireTime / createTime / paidAmount / currency /
durationType / durationValue`；`orderStatus`：`1`=待支付、`2`=已支付、`6`=已取消。
