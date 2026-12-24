# 上游原文清单：KeeLoq 滚动码与 RKE 解码

取得时间：2026-12-24。按固定提交浅克隆/稀疏检出后原样复制，未改写、未编译、未运行。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 1. Flipper Zero Firmware（KeeLoq 实现）

- 来源 URL：<https://github.com/flipperdevices/flipperzero-firmware>
- 固定提交：`17eb22ca34c9d2e31964431523ceb989e8a7322b`（`git clone --depth 1 --filter=blob:none --sparse` 后稀疏检出 `lib/subghz/protocols/keeloq*`；提交时间 2026-12-16）
- 许可：GNU General Public License v3（`LICENSE` 全文）。**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态阅读 KeeLoq 编码/解码与学习密钥派生逻辑；不编译固件、不发射射频、不操作真实车钥匙或车辆

| 文件（相对本目录） | 用途 |
| --- | --- |
| `flipperzero-firmware/lib/subghz/protocols/keeloq.c` | 64 位帧生成（120–168 行、`subghz_protocol_keeloq_gen_data`）、解密校验（457–469 行、`subghz_protocol_keeloq_check_decrypt`）、学习类型选择（493–617 行） |
| `flipperzero-firmware/lib/subghz/protocols/keeloq_common.c` | `subghz_protocol_keeloq_common_encrypt`/`decrypt` 528 轮 NLFSR、`normal_learning` 派生（13–48 行） |
| `flipperzero-firmware/lib/subghz/protocols/keeloq_common.h` | `KEELOQ_NLF = 0x3A5C742E`（13 行）、`KEELOQ_LEARNING_*` 类型枚举（19–26 行）与 `0xBSSSCCCC` 载荷注释（29–32 行） |
| `flipperzero-firmware/LICENSE` | GNU GPL v3 许可全文 |

## 2. 未归档的上游材料

- 无钥匙进入/启动中继攻击的公开学术论文（Francillon、Danev、Capkun，*Relay Attacks on Passive Keyless Entry and Start Systems in Modern Cars*，NDSS 2011）原始页面在本次抓取时返回 404，DBLP 记录页 TLS 握手失败，**上游原文未取得（原因：官方页面不可达、书目站点 TLS 失败）**；正文仅作书目级「来源报告」引用，不复现其实验数据或距离/时延数字。
- 车辆接收端计数同步窗口的具体阈值属各厂商实现细节，不在上述开源归档中定义，写卡时须按实际接收模块规格核对。

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单，本说明文件亦不计入上游原件。
