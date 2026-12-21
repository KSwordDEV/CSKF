import os, re, struct, hashlib
import pefile

BASE = r"T:\病毒分析\Abantes(infected)"
UNP = os.path.join(BASE, "unpacked")
os.makedirs(UNP, exist_ok=True)

with open(os.path.join(BASE, "Abantes.exe"), "rb") as f:
    ab = f.read()

print(f"Abantes.exe: {len(ab)} B | MD5={hashlib.md5(ab).hexdigest()} | SHA256={hashlib.sha256(ab).hexdigest()}")
mzs = [m.start() for m in re.finditer(b'MZ\x90\x00', ab) if m.start() > 0]
print(f"Embedded MZ count: {len(mzs)}")
seen = {}
for idx, off in enumerate(mzs):
    pre_len = struct.unpack("<I", ab[off-4:off])[0]
    chunk = ab[off:off+pre_len]
    sha = hashlib.sha256(chunk).hexdigest()
    if sha in seen:
        print(f"  MZ#{idx:02d} @ {hex(off)} ({pre_len} B) -> dup of {seen[sha]}")
        continue
    pe = pefile.PE(data=chunk, fast_load=False)
    name = f"embedded_{idx}.bin"
    if hasattr(pe, 'FileInfo'):
        for fi in pe.FileInfo:
            for st in fi:
                if hasattr(st, 'StringTable'):
                    for tbl in st.StringTable:
                        d = {k.decode('latin1','replace'): v.decode('utf-8','replace') for k, v in tbl.entries.items()}
                        if d.get("OriginalFilename"): name = d["OriginalFilename"]
    if name.startswith("embedded_") and hasattr(pe, 'DIRECTORY_ENTRY_DEBUG'):
        for dbg in pe.DIRECTORY_ENTRY_DEBUG:
            if hasattr(dbg.entry, 'PdbFileName'):
                pdb = dbg.entry.PdbFileName.rstrip(b'\x00').decode('utf-8', 'replace')
                name = os.path.basename(pdb).replace(".pdb", ".dll" if (pe.FILE_HEADER.Characteristics & 0x2000) else ".exe")
    exps = [e.name.decode('latin1','replace') for e in pe.DIRECTORY_ENTRY_EXPORT.symbols if e.name] if hasattr(pe, 'DIRECTORY_ENTRY_EXPORT') else []
    out_fn = f"{idx:02d}_{name}"
    with open(os.path.join(UNP, out_fn), "wb") as wf:
        wf.write(chunk)
    seen[sha] = out_fn
    print(f"  MZ#{idx:02d} @ {hex(off)} -> {out_fn} ({pre_len} B, MD5={hashlib.md5(chunk).hexdigest()}, exports={len(exps)})")
