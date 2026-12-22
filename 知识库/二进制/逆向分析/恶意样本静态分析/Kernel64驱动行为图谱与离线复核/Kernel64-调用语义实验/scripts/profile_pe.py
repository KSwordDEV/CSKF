"""只读解析 PE 头和节统计。原文件不装入系统，也不从节内容提取可执行文件。"""
import argparse
import hashlib
import json
import math
import struct
from collections import Counter
from pathlib import Path


def histogram(b):
    c = Counter(b)
    return [c[i] for i in range(256)]


def summarize(hist):
    if len(hist)!=256 or any(type(n) is not int or n < 0 for n in hist):
        raise ValueError('需要 256 个非负整数')
    size=sum(hist)
    nonzero=size-hist[0]
    if not size:
        return dict(bytes=0,nonzero=0,percent=None,entropy=None)
    return dict(bytes=size,nonzero=nonzero,percent=round(100*nonzero/size,6),
                entropy=round(-math.fsum((n/size)*math.log2(n/size) for n in hist if n),6))


def info(buf):
    def take(fmt,at):
        if at<0 or at+struct.calcsize('<'+fmt)>len(buf):
            raise ValueError('PE 结构超出文件界限')
        return struct.unpack_from('<'+fmt,buf,at)
    if buf[:2]!=b'MZ':
        raise ValueError('缺少 MZ，输入不是原始 PE 文件')
    off=take('I',60)[0]
    if buf[off:off+4]!=b'PE\0\0':
        raise ValueError('PE 签名错误')
    machine,n=take('HH',off+4)
    opt=take('H',off+20)[0]
    if not (1<=n<=96 and opt>=64 and take('H',off+24)[0] in (0x10b,0x20b)):
        raise ValueError('不支持的 PE 表头或节数')
    table=off+24+opt
    sections=[]
    for i in range(n):
        name,vs,rva,raw,offset=take('8sIIII',table+40*i)
        take('I',table+40*i+36)
        if raw and (not offset or offset+raw>len(buf)):
            raise ValueError(f'第 {i+1} 节缺少完整原始数据')
        # 文件里的原始长度可能大于或小于映像的虚拟长度。这里只计算磁盘实存字节。
        data=buf[offset:offset+raw]
        sections.append(dict(name=name.rstrip(b'\0').decode('ascii','backslashreplace'),
                        rva=hex(rva),virtual_size=vs,raw_size=raw,raw_offset=offset,
                        raw_stats=summarize(histogram(data))))
    return dict(sha256=hashlib.sha256(buf).hexdigest(),size=len(buf),
                machine=hex(machine),sections=sections)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('path',type=Path,nargs='+')
    p.add_argument('--expect',help='可选的 SHA-256，仅用于单一输入')
    a=p.parse_args()
    if a.expect and len(a.path)!=1:
        p.error('--expect 只能和一个输入文件一起使用')
    try:
        results=[]
        for f in a.path:
            if f.stat().st_size>256*1024*1024:
                raise ValueError('此小型内存版脚本处理不超过 256 MiB 的文件')
            item=info(f.read_bytes())
            if a.expect and a.expect.lower()!=item['sha256']:
                raise ValueError('文件摘要不符，本次不沿用原样本结论')
            results.append(item)
        print(json.dumps(results,indent=2,ensure_ascii=False))
    except (OSError,ValueError) as e:
        p.error(str(e))


if __name__=='__main__':
    main()
