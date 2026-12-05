# REST 密钥获取指南（给你照着做）

> 富途 REST 通道（通道B）只需要两个文件，不需要装 OpenD、不需要账号登录行情权限。
> ✅ 2026-11-25 已配通：冒烟测试 ret_code:0，已拉 8 ETF × 740 根日线（5920 条），统一格式 0 问题。
> ⚠️ 私钥曾明文发在聊天里，建议轮换（TD-安全-1）。

## 一、去哪个网站

**https://open.futunn.com** （富途开放平台）

## 二、你要做的步骤

1. **注册 / 登录** 开发者账号（用你的富途账号登）。

2. **创建 AppKey**：在 Dashboard（开发者后台）创建一个应用/AppKey，拿到 **AppKey ID**（一串标识）。

3. **生成 Ed25519 密钥对**（私钥留本地、公钥传上去）：
   在电脑上开 Git Bash 或终端跑：
   ```bash
   mkdir -p ~/.config/futu
   cd ~/.config/futu
   openssl genpkey -algorithm ed25519 -out private_key.pem
   openssl pkey -in private_key.pem -pubout -out public_key.pem
   chmod 600 private_key.pem
   ```
   这会生成 `private_key.pem`（私钥）和 `public_key.pem`（公钥）。

4. **把公钥上传**到 Dashboard 你刚建的 AppKey 里（把 `public_key.pem` 的内容贴进去）。

5. **给 AppKey 勾权限**：至少勾上行情/历史 K线相关权限（具体看 Dashboard 的选项）。没勾权限会报 `-12009`。

6. **放好两个文件**（这就是全部凭据）：
   ```
   ~/.config/futu/private_key.pem    ← 第3步生成的私钥
   ~/.config/futu/appkey             ← 第2步的 AppKey ID（纯文本一行）
   ```
   `appkey` 文件里只写 AppKey ID 那串字符，不要多余内容。Windows 下 `~` 是 `C:\Users\Administrator`。

7. **设置权限 600**（Linux/Mac）；Windows 忽略这步。

## 三、验证（你做完后我跑）

你放好后告诉我，我跑冒烟测试：
```
cd d:\\.dsh\\im\\l1-base\\futu-rest
node lib/futu-client.mjs selftest
```
打印 `ret_code: 0` 就通了。

## 四、注意

- 时钟偏移必须 ≤5 秒，否则报 `-12006`（脚本会自动校准，你不用管）。
- `-12006` 是鉴权失败（key/公钥不匹配），**不要重试**，去 Dashboard 核对。
- 私钥泄露 = 别人能拿你额度调接口，别提交、别发群里。
- 这个 key 只用于 REST 拉历史 K线；实时行情走 OpenD 或 Yahoo，不用这个 key。

## 五、配好之后的数据流

```
你放凭据 → 我跑 kline.mjs 拉历史K线 → 落盘 l1-base/data/kline/
         → adapter.py 转 8 字段 → fetch.py --source futu_rest 输出
```

配好后你只要说"跑 REST"，我就拉数据给你看。
