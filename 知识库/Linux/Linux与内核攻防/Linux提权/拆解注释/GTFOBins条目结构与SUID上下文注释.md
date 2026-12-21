# GTFOBins：条目结构与 SUID/sudo/能力位上下文注释

本文只做静态注释，绑定 `上游原文/gtfobins/_gtfobins/` 下各条目文件的实际行号。代码块是上游原文的节选（标题标出源行范围），保留的键名与内容未改动，`...` 表示删去的中间行；代码块外的段落是补写说明。完整原文以各链接文件为准。GTFOBins 条目文件无扩展名，均为 YAML。上游为 GPL-3.0，提交与取得日期见文末。未执行任何条目中的命令。

GTFOBins 条目的顶级结构固定：`---` 开头，可选 `comment`，`functions:` 下按能力分组（`shell`、`file-read`、`file-write`、`file-upload`/`download`、`library-load`、`reverse-shell`、`privilege-escalation`、`upload`、`download` 等），每个分组是条目列表，每条含 `code`，可选 `binary`、`shell`、`comment`、`sender`/`receiver`、`listener`，以及 `contexts`——决定该用法在哪种特权上下文中成立。`contexts` 的键：`sudo`（以 sudo 授权运行）、`suid`（文件带 SUID 位）、`capabilities`（文件带 `list` 列出的能力位）、`unprivileged`（无特权也成立）。

## 1. `sudo`：条目只占 sudo 上下文

原文 `_gtfobins/sudo`，`sudo:1-10`：

```yaml
---
functions:
  shell:
  - code: |-
      sudo /bin/sh
    contexts:
      sudo:
        comment: |-
          The invocation is actually `sudo sudo ...`.
...
```

注释：

- 顶层没有 `comment`，`functions.shell` 只有一条，`contexts` 只有 `sudo`。没有 `suid` 或 `unprivileged` 条目，意味着 GTFOBins 认为 `sudo` 二进制本身只在"sudoers 允许你以 root 运行 `sudo`"这种配置下才构成提权路径。
- `comment` 说的是实际调用形如 `sudo sudo ...`：内层 `sudo` 的 argv[0] 是 `sudo`，于是 sudoers 中针对 `sudo` 命令的规则可被再次利用。这与 sudoers 通配/`ALL` 规则的宽严相关。
- 检测上：`sudo` 条目被利用时的命令行特征是 `sudo` 以另一身份启动 `sudo`；在 auditd 中是同一进程树里的双重 sudo execve。

## 2. `find`：一个程序覆盖读、写、shell 三种能力

原文 `_gtfobins/find`，`find:3-30`（节选）：

```yaml
  file-read:
  - code: |-
      find /path/to/input-file -exec cat {} \;
    comment: |-
      This uses `cat` to actually read the file, but since permissions are not dropped, it's executed with the same privileges as `find`.
    contexts:
      sudo:
      suid:
      unprivileged:
  file-write:
  - code: |-
      find / -fprintf /path/to/output-file DATA -quit
...
  shell:
  - code: |-
      find . -exec /bin/sh \; -quit
    contexts:
      sudo:
      suid:
        code: |-
          find . -exec /bin/sh -p \; -quit
        shell: false
      unprivileged:
...
```

注释：

- `file-read` 的 `comment` 明确说明关键在于 `-exec` 子进程不降权：`cat` 以 `find` 进程的权限运行。这就是"SUID/sudo 程序提供了任意命令执行原语"的最小例子。
- `file-write` 用 `-fprintf` 把格式串写进文件；因此即便 `-exec` 被禁用，`find` 仍可写文件。
- `shell` 的 `suid` 条目改写为 `-p`：没有 `-p` 时 bash/dash 在检测到 euid != uid 时会主动把 euid 降回 uid；`-p` 是保留特权身份的关键参数。顶层条目没有 `shell: false`，说明它被视作交互 shell；`suid` 条目加了 `shell: false`，表示实际得到的是非交互 shell。
- 误报/漏报：`find -exec` 在管理脚本里很常见，单看 `find` 与 `-exec` 不足以判定；需要结合 `find` 的实际有效身份（SUID 或 sudo）与被执行命令。

## 3. `cp`：复制 SUID 属性

原文 `_gtfobins/cp`，`cp:25-31`：

```yaml
  - code: |-
      cp --attributes-only --preserve=all /path/to/input-file /path/to/output-file
    comment: |-
      This can copy SUID permissions from any SUID binary (e.g., `/path/to/input-file`) to another.
    contexts:
      sudo:
      suid:
```

注释：

- 这条与 17-19 行的普通 `cp input output` 不同：`--attributes-only` 只复制元数据不复制内容，`--preserve=all` 保留属主、权限（含 SUID/SGID 位）、时间戳、扩展属性；在 SUID/sudo 下，它让攻击者把一个 root 属主的 SUID 文件"克隆属性"到自己的可执行文件上，得到一个任意 SUID 二进制。
- 检测上对应：以 root 身份执行 `cp` 且参数含 `--preserve`/`-a`，源文件带 SUID 位而目标文件位于可写目录；文件完整性基线会看到新出现的 SUID 文件。
- 该条目只标 `sudo`/`suid`，不标 `unprivileged`——因为 `cp --preserve` 只有在调用进程有足够权限改变文件属主时才生效。

## 4. `python`：同一解释器在三种权限上下文下的三种写法

原文 `_gtfobins/python`，`python:56-70`：

```yaml
  shell:
  - code: |-
      python -c 'import os; os.execl("/bin/sh", "sh")'
    contexts:
      capabilities:
        code: |-
          python -c 'import os; os.setuid(0); os.execl("/bin/sh", "sh")'
        list:
        - CAP_SETUID
      sudo:
      suid:
        code: |-
          python -c 'import os; os.execl("/bin/sh", "sh", "-p")'
        shell: false
      unprivileged:
```

注释：

- 公共形态是 `python -c` 里的 `os.execl("/bin/sh", "sh")`：解释器本身若以 root 身份运行，直接 `exec` 一个 shell 即可。
- `capabilities` 上下文区分对待：文件能力只授 `CAP_SETUID`（`list` 只列这一项）时，`python` 进程启动后真实 uid 仍是调用者，只有 `CAP_SETUID` 在 permitted/effective 集合里；因此必须先 `os.setuid(0)` 把 uid 改为 0，再 `exec`。这就是 GTFOBins 用 `capabilities.list` 表达"该能力位是否足够"的方式。
- `suid` 上下文加 `-p` 并且 `shell: false`。`unprivileged` 条目在普通用户下也成立，说明"无特权也成立"只是一种通用形态，不代表提权。
- 相邻条目：30-39 行 `library-load`（`ctypes.cdll.LoadLibrary`）在 `capabilities: CAP_SETUID`、`sudo`、`suid`、`unprivileged` 下都成立——能加载任意共享库就能执行任意代码；16-22 行 `file-read`（`print(open(...).read())`）覆盖读任意文件。
- 检测上：`python -c` 后紧跟 `os.setuid(0)`/`os.execl("/bin/sh")` 的命令行是在审计日志里可直接匹配的字符串；但编码/多行写法会绕过简单字符串匹配，需要同时看子进程树（python 的子进程是 `/bin/sh`）。

## 5. `bash`：`-p` 与 `enable -f`

原文 `_gtfobins/bash`，`bash:71-78` 与 `bash:90-98`：

```yaml
  library-load:
  - code: |-
      bash -c 'enable -f /path/to/lib.so x'
    contexts:
      sudo:
      suid:
        code: |-
          bash -p -c 'enable -f /path/to/lib.so x'
      unprivileged:
```

```yaml
  shell:
  - code: |-
      bash
    contexts:
      sudo:
      suid:
        code: |-
          bash -p
      unprivileged:
```

注释：

- `shell` 的 `suid` 写法是 `bash -p`（保留有效 uid）。`library-load` 的 `enable -f /path/to/lib.so x` 是 Bash 的 loadable builtin 机制：以 `bash` 进程的权限把共享库映射进进程并调用其初始化入口，等价于任意代码执行；所以带能力位/sudo/suid 的 bash 不只是"给个 shell"，还能加载攻击者提供的库。
- 80-89 行还有 `reverse-shell`（`/dev/tcp`）条目，说明同一程序也能直接建立反向连接；检测上要同时看 `-p` 参数、`enable -f`、`/dev/tcp` 三类特征。
- 漏报：`bash -p` 也可能被合法脚本使用；真正有价值的信号是"这个过程的有效 uid 与真实 uid 不同"（euid != ruid）以及其后的 shell 行为。

## 6. `tar`、`env`、`pkexec`、`docker` 的上下文差异

原文 `_gtfobins/tar`，`tar:39-55`（节选）：

```yaml
  shell:
  - code: |-
      tar cf /dev/null /dev/null --checkpoint=1 --checkpoint-action=exec=/bin/sh
    contexts:
      sudo:
      suid:
        shell: true
      unprivileged:
  - code: |-
      tar xf /dev/null -I '/bin/sh -c "/bin/sh 0<&2 1>&2"'
    contexts:
      sudo:
      suid:
        code: |-
          tar xf /dev/null -I '/bin/sh -c "/bin/sh 0<&2 1>&2"'
        shell: false
      unprivileged:
    version: |-
      GNU
```

注释：

- `tar` 的三条 `shell` 分别走 `--checkpoint-action=exec`、`-I`（`--use-compress-program`）与 `--to-command`（61 行）；三者都是 GNU tar 在压缩/解压下执行外部程序的开关。`version: GNU` 限定只有 GNU tar 成立；BSD tar 不适用。这提醒读条目时要看 `version` 这类限定键。
- `env`（`env:1-13`）：`env /bin/sh` / SUID 下 `env /bin/sh -p`。`env` 只是"按名字找程序并 exec"，因此它是"任何能执行子进程的包装器"的原型。
- `pkexec`（`pkexec:1-8`）：`pkexec /bin/sh` 只在 `sudo` 上下文下列出——pkexec 需要 polkit 授权；PwnKit（CVE-2021-4034）与条目本身无关，是 pkexec 实现缺陷，见 [机制与源码拆解.md](../机制与源码拆解.md) 4.4 节。
- `docker`（`docker:1-45`）：顶层 `comment`（2-3 行）说明前提是"用户有权运行 docker，如属于 docker 组或为 root"；`shell` 条目 29 行 `docker run -v /:/mnt --rm -it alpine chroot /mnt /bin/sh` 把宿主根挂进容器再 chroot；35-40 行 `--privileged` 版本直接挂 `/dev/sda1`。`contexts` 列了 `sudo`/`suid`/`unprivileged`，但真正的限制在顶层 `comment`——这就是"条目上下文不等于全部前提"的例子。

## 7. 数据文件与上下文键的使用

- `上游原文/gtfobins/api.json`（908 字节）与 `mitre.json`（2701 字节）是站点生成的数据索引：前者按程序列 `functions`，后者把程序名映射到 ATT&CK 技术（如 T1548.001）。它们是机器可读的汇总；正文引用以上各 YAML 原文为准。
- `scope.md`（569 字节）说明收录范围（仅标准系统包内的程序、不收录 shell 内建等）。读条目时据此判断"未收录不等于没有该用法"。

## 8. 误报与检测注意

- 条目是"程序能力的枚举"，不是"这些命令行就是攻击"。多数用法（`find -exec`、`tar --checkpoint-action`、`python -c`）在合法自动化脚本中也会出现；判定要结合程序的有效 uid（SUID/sudo 上下文）与被执行者的路径。
- 条目里的 `/path/to/input-file`、`attacker.com`、`DATA` 是占位符，不是真实地址。
- `contexts` 是条目的成立条件说明，不是主机上的运行证据；主机上的证据在文件权限/扩展属性（SUID 位、`security.capability`）与 sudoers 规则里。

## 文末出处

- GTFOBins：<https://github.com/GTFOBins/GTFOBins.github.io>，提交 `acd524623f9c406acedd2754ebd9c2431f3675ad`，GPL-3.0，取得日期 2026-12-20。文件路径相对 `上游原文/gtfobins/`。
- 本库补写文字按项目约定采用 MIT。来源与许可边界见 [来源说明](../../../../参考资料/来源说明/红队与对抗/Linux提权.md)。
