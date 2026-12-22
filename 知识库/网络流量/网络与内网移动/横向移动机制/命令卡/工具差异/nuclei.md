# nuclei 模板语法版本（R-TRAP-09）

- 适用系统与版本：Kali Rolling 2026.3 WSL2；nuclei v3.11.1，模板目录 `~/.local/nuclei-templates`（14036 个 yaml）。
- 前提：模板仓或本地模板文件；校验时加 `-disable-update-check` 避免访问 GitHub API 限流。
- 占位符：`<TEMPLATE.yaml>`、`<URL>`。
- 证据状态：靶场实测（`work/redteam/lab-20261236/raw/run1.txt` 第 256–288 行；`run3.txt` 第 45–87 行；`run4.txt` 第 28–51 行；`run5.txt` 第 1–42 行）。

## 版本与模板仓状态

```bash
nuclei -version                      # Nuclei Engine Version: v3.11.1
find ~/.local/nuclei-templates -name '*.yaml' | wc -l    # 14036
ls ~/.local/nuclei-templates         # cloud code dast dns file headless helpers http javascript network profiles ssl ...
nuclei -validate -disable-update-check -t <TEMPLATE.yaml>
```

实测（`run1.txt:256-288`，`run5.txt:16-42`）：版本 `v3.11.1`，配置目录 `~/.config/nuclei`，模板目录 `~/.local/nuclei-templates`，包含 14036 个 yaml；目录下有 `TEMPLATE-CREATION-GUIDE.md`、`TEMPLATE-REVIEW-GUIDE.md`、`cves.json`。

## 最小合法模板与校验

```yaml
id: lab-hello
info:
  name: Lab Hello Check
  author: lab
  severity: info
  tags: lab,test
http:
  - method: GET
    path:
      - "{{BaseURL}}/"
    matchers-condition: and
    matchers:
      - type: status
        status:
          - 200
      - type: word
        part: body
        words:
          - "hello"
        condition: or
    extractors:
      - type: regex
        name: title
        regex:
          - "<title>([^<]+)</title>"
```

实测校验结果（`run4.txt:28-47`，`run5.txt:1-15`）：

- 合法模板：`[INF] All templates validated successfully`，rc=0（`run4.txt:35-37`）。
- 缺 `author`：`Error occurred loading template ... cause="no template author field provided"`，rc=1（`run4.txt:45-47`）。
- DSL 引用不存在的函数：`could not compile DSL expression "unknown_function(status_code) && true": Undefined function unknown_function`，rc=1（`run5.txt:9-11`）。
- 常用 DSL 函数 `contains(body, 'hello') && status_code == 200 && len(body) > 0` 在 v3.11.1 中仍有效（`run5.txt:14-15`）。

## 模板语法版本差异要点

- 校验入口从旧版的 `-validate` 保持不变，但默认会尝试联网更新模板仓：GitHub API 未认证时限流返回 403 → 警告 `failed to update nuclei templates: ... 403 API rate limit exceeded`，退出码仍是 0（`run3.txt:55-56`）——容易误判为「校验通过」，校验时应加 `-disable-update-check`。
- v3 模板支持 `javascript:`、`code:`、`headless:`、`network:` 等新协议块（`run3.txt:84-87`，样例 `javascript/default-logins/ssh-default-logins.yaml`），旧版 v2 模板的 `requests:` 字段已统一为 `http:`。
- `id` 必须全局唯一且为小写字母数字连字符；`info.name/author/severity` 都是必填（校验报错如上）。

## 失败输出与下一分支

- 退出码 0 但没看到 `All templates validated successfully`：被模板更新失败/进程抢先退出干扰，加 `-disable-update-check` 重跑并检查 stderr。
- `could not compile DSL expression ... Undefined function`：DSL 函数名拼错或版本不支持，对照 `TEMPLATE-CREATION-GUIDE.md` 或该版本内置函数表。
- `no template author field provided`：补 `info.author`。
- 模板仓无法更新：离线用本地 `~/.local/nuclei-templates`，校验/扫描加 `-disable-update-check`。

## 对应检测观测

- nuclei 扫描的 UA 与路径探测；模板中含 CVE 编号、`{{BaseURL}}`、大量路径枚举。
- 对自身模板的校验是纯本地行为，无网络副作用（`-disable-update-check` 下）。

## 来源与许可

- 项目自行补写（MIT）。依据本机 nuclei v3.11.1 实测；原始输出 `work/redteam/lab-20261236/raw/run1.txt`、`run3.txt`、`run4.txt`、`run5.txt`。
