import os, re, struct, zipfile, hashlib
import pefile

BASE = r"T:\病毒分析\CheeseClient 太难吃的死奶酪病毒（需解压2次）"
EXT = os.path.join(BASE, r"CheeseClient 警告！！！此文件为病毒，请勿在实体机运行_extracted\CheeseClient 1.1.4_extracted")

def sha256_md5(data):
    return hashlib.md5(data).hexdigest(), hashlib.sha256(data).hexdigest()

for rel in [
    r"CheeseClient 警告！！！此文件为病毒，请勿在实体机运行.zip",
    r"警告！！！此文件为病毒，请勿在实体机运行",
    r"CheeseClient 警告！！！此文件为病毒，请勿在实体机运行_extracted\CheeseClient 1.1.4.zip",
    r"CheeseClient 警告！！！此文件为病毒，请勿在实体机运行_extracted\CheeseClient 1.1.4_extracted\Plain Craft Launcher.exe",
    r"CheeseClient 警告！！！此文件为病毒，请勿在实体机运行_extracted\CheeseClient 1.1.4_extracted\modpack.mrpack",
    r"CheeseClient 警告！！！此文件为病毒，请勿在实体机运行_extracted\CheeseClient 1.1.4_extracted\PCL\Setup.ini",
]:
    fp = os.path.join(BASE, rel)
    with open(fp, "rb") as f:
        d = f.read()
    m, s = sha256_md5(d)
    print(f"{os.path.basename(fp)}: {len(d)} B | MD5={m} | SHA256={s}")

mrpack = os.path.join(EXT, "modpack.mrpack")
with zipfile.ZipFile(mrpack) as zf:
    for zi in zf.infolist():
        d = zf.read(zi.filename)
        print(f"  [mrpack] {zi.filename} ({len(d)} B)")
        if zi.filename.endswith(".png"):
            iend = d.find(b"IEND")
            print(f"    PNG IEND@{iend}, trailing={len(d)-(iend+8)}")
        else:
            print("    " + d.decode("utf-8", "replace").strip().replace("\n", "\n    "))

pcl_path = os.path.join(EXT, "Plain Craft Launcher.exe")
with open(pcl_path, "rb") as f:
    pcl = f.read()
pe = pefile.PE(data=pcl, fast_load=False)
bsjb = pcl.find(b"BSJB")
ver_len = struct.unpack("<I", pcl[bsjb+12:bsjb+16])[0]
pos = bsjb + 16 + ver_len + 2
num_streams = struct.unpack("<H", pcl[pos:pos+2])[0]
pos += 2
for _ in range(num_streams):
    s_off, s_size = struct.unpack("<II", pcl[pos:pos+8])
    pos += 8
    end = pcl.index(b'\x00', pos)
    s_name = pcl[pos:end].decode('ascii', 'ignore')
    pos = (end + 4) & ~3
    if s_name == "#Strings":
        toks = [t.decode('utf-8','ignore') for t in pcl[bsjb+s_off:bsjb+s_off+s_size].split(b'\x00') if t]
        dlls = sorted(set(t for t in toks if t.lower().endswith(".dll")))
        print("PCL2 P/Invoke DLLs:", dlls)
urls = set(m.group().decode('utf-16le', 'ignore') for m in re.finditer(rb'(?:h\x00t\x00t\x00p\x00s?\x00:\x00/\x00/\x00)(?:[\x21-\x7e]\x00){4,120}', pcl))
print(f"PCL2 unique UTF-16 URLs: {len(urls)}, embedded MZ: {len(re.findall(b'MZ\\x90\\x00', pcl[0x200:]))}, embedded ZIP: {len(re.findall(b'PK\\x03\\x04', pcl))}")
