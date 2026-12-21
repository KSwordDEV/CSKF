import lzma
import re
import struct

CS_PATH = r"T:\病毒分析\sample3\scripts\RuntimeHost_all.cs"
OUT_BIN = r"T:\病毒分析\sample3\scripts\RuntimeHost_const_pool.bin"
OUT_TXT = r"T:\病毒分析\sample3\scripts\RuntimeHost_decrypted_strings.txt"

cs = open(CS_PATH, encoding="utf-8", errors="ignore").read()

# 1. Extract array6 = new uint[N] { ... };
m = re.search(r"array6\s*=\s*new\s+uint\[(\d+)\]\s*\{([^}]+)\}", cs, re.DOTALL)
if not m:
    raise RuntimeError("Could not find array6 initializer")
n_uints = int(m.group(1))
nums = [int(x) for x in re.findall(r"(\d+)u", m.group(2))]
print(f"Extracted array6: expected={n_uints}, got={len(nums)}")

# 2. Extract initial seed num26 = <seed>u;
m_seed = re.search(r"num26\s*=\s*(\d+)u;", cs)
seed = int(m_seed.group(1))
print(f"Extracted xorshift seed: {seed} ({hex(seed)})")

# 3. Check all array[0..15] operations in <Module>.cctor
cctor = cs[cs.find("unsafe static <Module>()"):cs.find("private static void \\u206b")]
ops = re.findall(r"array\[\d+\]\s*=\s*[^;]+;", cctor)
print(f"Found {len(ops)} array[i] ops in cctor, sample:", ops[:6])

# Build 16-uint initial key array2
state = seed & 0xFFFFFFFF
key = [0] * 16
for i in range(16):
    state ^= (state >> 12) & 0xFFFFFFFF
    state ^= (state << 25) & 0xFFFFFFFF
    state ^= (state >> 27) & 0xFFFFFFFF
    key[i] = state

# Decrypt array6 in 16-uint blocks
# Standard ConfuserEx Normal mode:
#   block[j] = array6[i+j] ^ key[j]
#   output 4 bytes LE of block[j]
#   key[j] ^= block[j]   (wait: or key[j] ^= cipher? Let's test both!)
def try_decrypt(feedback_mode):
    k = list(key)
    out = bytearray(len(nums) * 4)
    pos = 0
    for i in range(0, len(nums), 16):
        blk = nums[i:i+16]
        for j in range(len(blk)):
            c = blk[j]
            p = (c ^ k[j]) & 0xFFFFFFFF
            out[pos:pos+4] = struct.pack("<I", p)
            pos += 4
            if feedback_mode == "plain":
                k[j] = (k[j] ^ p) & 0xFFFFFFFF
            elif feedback_mode == "cipher":
                k[j] = (k[j] ^ c) & 0xFFFFFFFF
            elif feedback_mode == "none":
                pass
    return bytes(out)

raw_lzma = None
for mode in ("plain", "cipher", "none"):
    buf = try_decrypt(mode)
    # ConfuserEx LZMA header: 5 bytes props (usually 0x5d 0x00 0x00 0x10 0x00) + 4 bytes little-endian uncompressed size
    props = buf[:5]
    uncomp_size = struct.unpack("<I", buf[5:9])[0]
    print(f"Mode={mode:<6} | first 16 bytes={buf[:16].hex()} | props[0]={hex(props[0])} | uncomp_size={uncomp_size}")
    if props[0] == 0x5D and 1000 < uncomp_size < 50_000_000:
        # Standard python lzma expects 8-byte uncompressed size after 5-byte props
        lzma_stream = props + struct.pack("<Q", uncomp_size) + buf[9:]
        try:
            dec = lzma.decompress(lzma_stream, format=lzma.FORMAT_ALONE)
            print(f"  >>> SUCCESS! Decompressed {len(dec)} bytes with mode={mode}")
            raw_lzma = dec
            break
        except Exception as e:
            print(f"  LZMA error with mode={mode}: {e}")

if raw_lzma is None:
    raise RuntimeError("Failed to decompress ConfuserEx constants pool")

with open(OUT_BIN, "wb") as f:
    f.write(raw_lzma)

# Extract all printable UTF-8 strings from the decrypted pool
# In ConfuserEx constants pool, strings are stored as [4-byte LE length? or 1-byte/4-byte?] followed by UTF-8 bytes
# Let's parse both structured (if simple) and regex-based UTF-8 strings
strings_found = []
# Actually let's inspect the first 128 bytes of raw_lzma
print("First 128 bytes of decrypted pool:", repr(raw_lzma[:128]))

# Extract contiguous printable UTF-8 runs (len >= 3)
i = 0
n = len(raw_lzma)
# ConfuserEx 1.6.0 stores: each entry starts with 1-byte type? No, in RuntimeHost_all.cs:
# Let's just extract all valid length-prefixed or printable runs
# First check if entries are [uint32 len][bytes]
# Let's do clean UTF-8 regex on raw_lzma
for m in re.finditer(rb"[\x20-\x7e\xc2-\xf4][\x20-\x7e\x80-\xbf]{2,}", raw_lzma):
    try:
        s = m.group(0).decode("utf-8")
        if len(s.strip()) >= 3:
            strings_found.append(s)
    except Exception:
        pass

with open(OUT_TXT, "w", encoding="utf-8") as f:
    for s in strings_found:
        f.write(s + "\n")

print(f"Extracted {len(strings_found)} strings -> {OUT_TXT}")

# Print high-value IOCs & keywords
print("\n=== HIGH-VALUE DECRYPTED STRINGS (URLs / Domains / IPs / Wallets / Pools / Commands / Paths) ===")
patterns = [
    ("URL/WS/Stratum", r"(?:https?|wss?|stratum\+\w+|tcp)://[^\s\"'<>]{4,}"),
    ("IP:Port", r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d{2,5})?\b"),
    ("Mining/Miner", r"(?i)(?:bzminer|lolminer|peakminer|srbminer|xmrig|winring0|stratum|pool|wallet|monero|xmr|rvn|kawpow|randomx|ethash|ergo|kaspa|zephyr|qubic|tari|aleo|ironfish|nexa)"),
    ("ScreenConnect/RMM", r"(?i)(?:screenconnect|connectwise|relay|backstage|clientservice)"),
    ("Proxy/RuntimeTask", r"(?i)(?:proxies\.sx|runtimetask|proxiespeer|socks|tunnel)"),
    ("Stealer/Creds/IDE", r"(?i)(?:cookie|ccv\.exe|mzcv\.exe|cursor|claude|copilot|vscode|openai|anthropic|metamask|phantom|exodus|electrum|telegram|discord|login data|local state|web data|steam|wallet\.dat)"),
    ("Cert/Persistence", r"(?i)(?:oracle|WU438D|schtasks|certutil|X509Store|Root|RunOnce|CurrentVersion\\Run|Defender|Add-MpPreference|Exclusion|ProgramData|AppData|RuntimeHost|SecurityHealthHost)"),
]
for label, pat in patterns:
    hits = sorted(set(s for s in strings_found if re.search(pat, s)))
    print(f"\n--- {label} ({len(hits)} hits) ---")
    for h in hits[:40]:
        print(" ", h[:200])
