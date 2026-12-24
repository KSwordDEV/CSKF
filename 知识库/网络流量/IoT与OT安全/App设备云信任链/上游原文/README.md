# 上游原文说明：智能家居 App-设备-云信任链

本目录为 R-DEEP-010「App-设备-云信任链 / 智能家居配网与绑定机制」的静态归档，保存公开开源项目中与“云端账号令牌 → 云端下发本地控制密钥 → LAN 控制链路”相关的协议文档与源码片段。全部内容仅做静态阅读与 SHA-256 校验；未注册/登录任何真实云账号，未读取真实设备令牌、Local Key 或凭据，未向任何真实设备发送 LAN 报文，也未执行配网、绑定或解绑操作。

取得日期：2026-12-24。证据状态：`静态摘录`。

## 上游项目与固定版本

### python-miio（Xiaomi MiIO 协议参考实现）

- 仓库：<https://github.com/rytilahti/python-miio>
- 分支与提交：`master`，提交 `9a00e0888ef85f8d8d84888cabd9e46d1b0a18df`；提交时间：`2026-07-25T18:54:39+02:00`
- 许可：GNU General Public License v3.0（根目录 `LICENSE`）。**独立归档，不并入自写 MIT 内容**。
- 归档文件（3 个源文件 + `LICENSE`）：
  - `python-miio/LICENSE`
  - `python-miio/miio/cloud.py`：`CloudInterface` 通过 `MiCloud` 登录并获取设备列表；`CloudDeviceInfo`（L32-70）包含 `token`、`did`、`name`、`model` 等字段，`get_devices` 返回云端登记的设备令牌
  - `python-miio/miio/miioprotocol.py`：`MiIOProtocol.send_handshake`（L81 起）与 `send`（L189 起），设备发现与本地报文加解密均以设备 `token` 为输入
  - `python-miio/miio/device.py`：`Device` 对象保存 `token` 并交给协议层
- 说明：本目录归档的是客户端实现与字段语义，不含小米云端 API 的私有文档；不同固件/区域的云端接口可能变化，源文件只证明该类客户端如何消费设备令牌。

### tinytuya（Tuya LAN 协议参考实现）

- 仓库：<https://github.com/jasonacox/tinytuya>
- 分支与提交：`master`，提交 `a263fe51aa4592f752846844814c91a8a36b5459`；提交时间：`2026-12-23T09:58:50-06:00`
- 许可：MIT License（根目录 `LICENSE`）。
- 归档文件（4 个文件 + `LICENSE`）：
  - `tinytuya/LICENSE`
  - `tinytuya/README.md`：说明 App 配对、Cloud 项目与“获取 Local_Key”“重置或重新配对后 Local_Key 改变”的流程（L78-122）
  - `tinytuya/PROTOCOL.md`：Tuya 本地协议 3.1～3.5 对比表、帧格式、AES/HMAC/session key 与各命令是否要求 Local Key（L10-33 及后续版本小节）
  - `tinytuya/tinytuya/Cloud.py`：`Cloud._gettoken`（L272-292）获取 `access_token`；`Cloud.getdevices`（L409 起）解析设备列表并返回 `local_key`（L500、L578）；后续调用以 `access_token` 签名请求（L196-225）
- 说明：`PROTOCOL.md` 仅描述 LAN 侧报文格式，Cloud API 侧细节以源码为准；本目录未收录 `Cloud.py` 依赖的 `requests` 之外任何真实账号配置。

## 文件与校验

全部归档文件见 `SHA256SUMS.txt`，共 8 个文件，格式为 64 位小写 SHA-256、两个空格、相对本目录路径（UTF-8，LF 换行）。在本目录可用 PowerShell 复核：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  $actual = (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower()
  "{0}  {1}" -f ($(if ($hash -eq $actual) { 'OK  ' } else { 'FAIL' })), $path
}
```

## 适用条件与缺口

- 仅用于分析自有或已获授权的家庭网络与实验室设备；不得对第三方账号、设备或云服务执行登录、枚举、绑定、解绑、重放或密钥提取。
- 主文档只使用 `<ACCOUNT_TOKEN>`、`<LOCAL_KEY>`、`<DEVICE_ID>`、`<HOSTNAME>` 等尖括号占位符，不包含真实账号、口令、令牌、设备 ID、Local Key 或网络地址；示例地址仅使用回环与文档网段。
- 未取得厂商官方云端配网/绑定协议白皮书；绑定与解绑流程以开源客户端 README 与源码字段为依据，仅能静态说明客户端侧可见字段，不能证明云端实际鉴权、设备归属变更或撤销语义。
- 未运行 python-miio / tinytuya、未做抓包或重放，`PROTOCOL.md` 中版本分组的实际设备行为与 Cloud API 返回字段需在授权环境中另行验证（标“写卡时核对”）。
