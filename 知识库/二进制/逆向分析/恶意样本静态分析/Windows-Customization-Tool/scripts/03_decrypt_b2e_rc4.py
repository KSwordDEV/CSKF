import hashlib, os, sys, zlib
import pefile
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

def rc4(data: bytes, key: bytes) -> bytes:
    S = list(range(256))
    K = [key[i % len(key)] for i in range(256)]
    j = 0
    for i in range(256):
        j = (j + S[i] + K[i]) & 0xFF
        S[i], S[j] = S[j], S[i]
    i = j = 0
    out = bytearray(len(data))
    for idx, b in enumerate(data):
        i = (i + 1) & 0xFF
        j = (j + S[i]) & 0xFF
        S[i], S[j] = S[j], S[i]
        out[idx] = b ^ S[(S[i] + S[j]) & 0xFF]
    return bytes(out)

def unpack_b2e(pe_path: str, out_dir: str, label: str):
    print("=" * 80)
    print(f"UNPACKING Bat-To-Exe (PureBasic): {label}")
    raw = open(pe_path, "rb").read()
    pe = pefile.PE(data=raw, fast_load=False)
    # Find 8-byte key in .data right after 0xFFFFFFFF 0x04000000 0xFFFFFFFF 0x04000000 0xFFFFFFFF
    data_sec = [s for s in pe.sections if s.Name.rstrip(b"\x00") == b".data"][0]
    dbytes = data_sec.get_data()
    marker = b"\xff\xff\xff\xff\x04\x00\x00\x00\xff\xff\xff\xff\x04\x00\x00\x00\xff\xff\xff\xff"
    idx = dbytes.find(marker)
    seed8 = dbytes[idx + len(marker): idx + len(marker) + 8]
    rc4_key_str = hashlib.md5(seed8).hexdigest().upper()
    print(f"  .data seed8 = {seed8.hex()} -> RC4 key (MD5 upper) = {rc4_key_str}")
    key_bytes = rc4_key_str.encode("ascii")

    os.makedirs(out_dir, exist_ok=True)
    for rt in pe.DIRECTORY_ENTRY_RESOURCE.entries:
        tname = pefile.RESOURCE_TYPE.get(rt.struct.Id, str(rt.struct.Id)) if rt.name is None else str(rt.name)
        if tname != "RT_RCDATA":
            continue
        for rn in rt.directory.entries:
            nname = str(rn.struct.Id) if rn.name is None else str(rn.name)
            for rl in rn.directory.entries:
                blob = pe.get_data(rl.data.struct.OffsetToData, rl.data.struct.Size)
                if len(blob) <= 1 or blob[:2] == b"\x78\x9c":
                    continue
                dec = rc4(blob, key_bytes)
                # Try zlib decompress if starts with 78 9c, or check text / PE
                kind = "raw"
                final = dec
                if dec[:2] in (b"\x78\x9c", b"\x78\xda", b"\x78\x01"):
                    try:
                        final = zlib.decompress(dec)
                        kind = "rc4+zlib"
                    except Exception:
                        pass
                ext = ".bin"
                if final[:2] == b"MZ": ext = ".exe"
                elif all(c in b"\r\n\t" or 32 <= c < 127 or c >= 128 for c in final[:64]): ext = ".txt"
                op = os.path.join(out_dir, f"dec_{nname}{ext}")
                open(op, "wb").write(final)
                print(f"  [RCDATA {nname}] ({len(blob):,} B -> {len(final):,} B, {kind}) saved={os.path.basename(op)}")
                if ext == ".exe":
                    print(f"    -> EMBEDDED PE! MD5={hashlib.md5(final).hexdigest()} SHA256={hashlib.sha256(final).hexdigest()}")
                else:
                    try:
                        txt = final.decode("utf-8", errors="strict")
                    except Exception:
                        txt = final.decode("gb18030", errors="replace")
                    print(f"    --- TEXT PREVIEW ({len(txt)} chars) ---")
                    print(txt[:1800])
                    print("    --- END PREVIEW ---")

unpack_b2e(
    r"T:\病毒分析\Windows Customization Tool\Windows Customization Tool.exe",
    r"T:\病毒分析\Windows Customization Tool\unpacked",
    "Windows Customization Tool.exe"
)
unpack_b2e(
    r"T:\病毒分析\电脑勒索病毒\unpacked\embedded_cert_payload.exe",
    r"T:\病毒分析\电脑勒索病毒\unpacked\b2e_extracted",
    "DISK MURDERER 2.0.bat -> embedded_cert_payload.exe"
)