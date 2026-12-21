import os, re
BASE = r"T:\病毒分析\免杀远控 样本"
for target in [r"免杀\build_v1_base.exe", r"免杀\build_v3_antisandbox.exe", r"免杀\build_v9_console_debug.exe", r"免杀\加强版\ultra_full.exe"]:
    fp = os.path.join(BASE, target)
    with open(fp, "rb") as f:
        d = f.read()
    print(f"\n=== {target} ({len(d)} B) ===")
    go_files = sorted(set(m.group().decode('utf-8','ignore') for m in re.finditer(rb'(?:/|[A-Za-z]:/)[^\x00\r\n"<>| ]{3,120}\.go', d)))
    user_go = [g for g in go_files if "/go/src/" not in g and "/pkg/mod/" not in g and "/usr/local/go" not in g]
    print(f"  User .go paths ({len(user_go)}): {user_go[:20]}")
    # Go module / package names in main or custom packages
    main_syms = sorted(set(m.group().decode('ascii','ignore') for m in re.finditer(rb'main\.[A-Za-z0-9_.\(\)\*]{2,80}', d)))
    print(f"  main.* symbols ({len(main_syms)}):")
    for s in main_syms[:60]:
        print("   ", s)
    # Search for domains, IPs, ports, C2 strings, service names
    hits = sorted(set(m.group().decode('ascii','ignore') for m in re.finditer(rb'(?:duyuanjin|homes|ws://|wss://|http://|https://|tcp://)[A-Za-z0-9._:/\-\?&=%]{2,100}', d)))
    hits = [h for h in hits if not any(w in h for w in ["golang.org", "w3.org", "microsoft.com", "schemas.", "xmlsoap", "go.dev", "github.com/golang"])]
    print(f"  Domain/URL hits ({len(hits)}): {hits[:30]}")
    ips = sorted(set(m.group().decode('ascii','ignore') for m in re.finditer(rb'\b(?:\d{1,3}\.){3}\d{1,3}:\d{2,5}\b', d)))
    print(f"  IP:Port hits ({len(ips)}): {ips[:20]}")
    # Look for anti-sandbox / persistence / RAT command keywords
    kws = sorted(set(m.group().decode('ascii','ignore') for m in re.finditer(rb'(?:vmware|vbox|qemu|sandbox|wireshark|x64dbg|ollydbg|processhacker|screenshot|keylog|webcam|clipboard|cmd\.exe|powershell|schtasks|sc\.exe|RunOnce|CurrentVersion\\Run|heartbeat|beacon|socks5|reverse|upload|download|exec|shell)[A-Za-z0-9_.:/\\-]{0,40}', d, re.I)))
    print(f"  RAT/AntiSandbox keywords sample ({len(kws)}): {kws[:40]}")
