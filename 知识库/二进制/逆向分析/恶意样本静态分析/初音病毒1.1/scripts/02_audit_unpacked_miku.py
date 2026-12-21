# -*- coding: utf-8 -*-
import os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

MEM = r"T:\病毒分析\初音_病毒1.1\unpacked\chuyin_unpacked_mem.bin"
raw = open(MEM, "rb").read()
print(f"Loaded Unicorn-unpacked NsPack memory image: {len(raw):,} B")
kw = re.findall(rb"(?:http://|https://|bilibili|CurrentVersion\\Run|shutdown|taskkill|reg |cmd\.exe|PhysicalDrive|DisableTaskMgr|SetCursorPos|BlockInput)[\x20-\x7e]{0,80}", raw, re.I)
print("[ASCII Indicators]:")
for x in list(dict.fromkeys(m.decode("latin1","replace")[:100] for m in kw))[:30]:
    print(" ", x)
gbk_hits = []
for m in re.findall(rb"(?:[\xb0-\xf7][\xa1-\xfe]|[A-Za-z0-9_.:/\\-]){4,30}", raw[:0x550000]):
    try:
        s = m.decode("gbk")
        if any(k in s for k in ("关机", "启动", "病毒", "初音", "大表锅", "bilibili", "日记", "心情", "饱食", "StartUp")):
            gbk_hits.append(s)
    except Exception:
        pass
print("[GBK Indicators]:")
for x in list(dict.fromkeys(gbk_hits))[:25]:
    print(" ", x)
