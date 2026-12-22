"""仅比较离线 CSV 中已经采集的状态，不读取程序字节或接触运行中的进程。"""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

REGS = 'rax rbx rcx rdx rdi rsi rbp r8 r9 r10 r11 r12 r13 r14 r15'.split()
NEED = 'sample point image case label sp_in sp_out next_ip top entry1 entry2 entry3 regs_in regs_out flags_in flags_out'.split()
NUM = 'sp_in sp_out next_ip top entry1 entry2 entry3 flags_in flags_out'.split()
CASES = {'base','s1','s2','s3','reg','test'}


def require(ok, msg):
    # 不能使用会被 python -O 删除的 assert 来校验输入。
    if not ok:
        raise ValueError(msg)


def uint(t):
    if not isinstance(t, str) or not re.fullmatch(r'(?:0[xX])?[0-9a-fA-F]{1,16}', t):
        raise ValueError('需要 64 位无符号十六进制数')
    return int(t, 16)


def read_table(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        table = csv.DictReader(f)
        fields = table.fieldnames or []
        missing = set(NEED) - set(fields)
        require(not missing, '缺列 ' + ', '.join(sorted(missing)))
        require(len(fields)==len(set(fields)), '重复列名')
        seen = set()
        for line, raw in enumerate(table, 2):
            try:
                require(None not in raw and None not in raw.values(), 'CSV 列数不符')
                row = raw.copy()
                for key in ('sample','point','image','case','label'):
                    require(re.fullmatch(r'[\w.][\w. /!:()-]{0,120}', row[key]), '名称格式错误 '+key)
                for key in NUM:
                    row[key] = uint(row[key])
                for key in ('regs_in','regs_out'):
                    row[key] = tuple(uint(x) for x in raw[key].split('.'))
                    require(len(row[key])==len(REGS), '需要 15 个通用寄存器，RSP 单列')
                k = tuple(row[x] for x in ('sample','point','image','case'))
                require(k not in seen, '重复记录 '+str(k))
                seen.add(k)
                yield row
            except ValueError as e:
                raise ValueError(f'{path} 第 {line} 行 ' + str(e)) from e
        require(seen, '空表不能推断语义')


def changed(r):
    return [name for name,a,b in zip(REGS,r['regs_in'],r['regs_out']) if a!=b]


def choose(rows, key, candidates):
    """只在训练集挑表达式。多个解时拒绝猜测，另用留出数据检验唯一解。"""
    fits = [name for name,fn in candidates.items() if all(key(r)==fn(r) for r in rows)]
    if len(fits)!=1:
        return None
    return fits[0]


def slots():
    return {f'S{i}':(lambda r,i=i:r[f'entry{i}']) for i in (1,2,3)}


def investigate(rows):
    # 绝对地址和导出名不参与规则选择。训练使用字典序第一组，另一组整体留出。
    images=sorted({r['image'] for r in rows})
    require(len(images)>=2, '至少需要两组观测')
    require(len({r['label'] for r in rows})==1, '终点标签不一致')
    groups={im:{r['case']:r for r in rows if r['image']==im} for im in images}
    for im,tests in groups.items():
        require(CASES <= set(tests), '缺实验 '+im+' '+','.join(sorted(CASES-set(tests))))
        b=tests['base']
        for i in range(1,4):
            # 排除交换了多个槽、寄存器一起变化或写成同值的伪干预。
            t=tests['s'+str(i)]
            cols=['regs_in','flags_in','next_ip','sp_in','entry1','entry2','entry3']
            diff=[col for col in cols if b[col]!=t[col]]
            require(diff==['entry'+str(i)], '单槽对照失效 '+im+' s'+str(i))
        reg=tests['reg']
        require(all(a!=b0 for a,b0 in zip(reg['regs_in'],b['regs_in'])), '寄存器对照不充分')
        require(all(reg[k]==b[k] for k in ['flags_in','next_ip','sp_in','entry1','entry2','entry3']), 'reg 对照混入了其他变量')
    # 相同数据改名复制不算第二次观测。检查至少一项基线输入确实不同。
    require(len({tuple(g['base'][k] for k in ('sp_in','next_ip','regs_in','entry1','entry2','entry3','flags_in'))
                 for g in groups.values()})>=2, '第二组基线没有独立变化')
    train=[groups[images[0]][k] for k in ('base','s1','s2','s3','reg')]
    sp={r['sp_out']-r['sp_in'] for r in train}
    require(len(sp)==1, '训练组栈差不稳定')
    delta=next(iter(sp))
    # N 是观测文件所给的普通续接点，不假定 CALL 长度为 5 或 6。
    tops={'N':lambda r:r['next_ip'], 'N+1':lambda r:r['next_ip']+1, **slots()}
    origin=choose(train,lambda r:r['top'],tops)
    require(origin, '栈顶没有唯一支持的来源')
    transfer={}
    for i,reg in enumerate(REGS):
        pool={'self':lambda r,i=i:r['regs_in'][i], **slots()}
        src=choose(train,lambda r,i=i:r['regs_out'][i],pool)
        require(src,'寄存器 '+reg+' 无唯一来源')
        if src!='self':
            transfer[reg]=src
    # 对训练时没见过的输入逐条验算。不允许新增例外规则去迎合留出组。
    for r in rows:
        why=f"{r['image']}/{r['case']}"
        require(r['sp_out']-r['sp_in']==delta, why+' 栈差反例')
        require(r['top']==tops[origin](r),why+' 栈顶反例')
        expect=list(r['regs_in'])
        for name,src in transfer.items():
            expect[REGS.index(name)]=slots()[src](r)
        require(tuple(expect)==r['regs_out'],why+' 寄存器反例')
        require(r['flags_in']==r['flags_out'],why+' 标志位反例')
        for key in ('past_write','past_diff','write_other'):
            if key in r:
                require(r[key]=='0',why+' 出现模型之外的写入 '+key)
        if 'xmm_in_sha256' in r or 'xmm_out_sha256' in r:
            require(re.fullmatch('[a-f0-9]{64}',r.get('xmm_in_sha256','')) and
                    r['xmm_in_sha256']==r.get('xmm_out_sha256'),why+' XMM 对照不一致')
    return {'status':'supported','sp_delta':delta,'top':origin,'transfer':transfer,
            'train':len(train),'holdout':len(rows)-len(train),'images':len(images)}


def infer(rows):
    groups=defaultdict(list)
    for r in rows:
        groups[(r['sample'],r['point'])].append(r)
    require(groups, '没有观测数据')
    result=[]
    for (sample,point),rs in sorted(groups.items()):
        x=dict(sample=sample,point=point,label=rs[0]['label'],n=len(rs))
        try:
            x.update(investigate(rs))
        except ValueError as e:
            x.update(status='unresolved',reason=str(e))
        result.append(x)
    return result


def summary(items):
    def key(it):
        if it['status']!='supported':
            return 'unresolved'
        return f"delta={it['sp_delta']:+d} top={it['top']}"
    return dict(points=len(items), observations=sum(i['n'] for i in items),
                train=sum(i.get('train',0) for i in items),holdout=sum(i.get('holdout',0) for i in items),
                groups=dict(sorted(Counter(key(i) for i in items).items())),
                slot_to_reg=dict(sorted(Counter(r for i in items for r in i.get('transfer',{})).items())))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('file',type=Path)
    p.add_argument('--json',type=Path,help='另存判断与反例，避免覆盖原始表')
    p.add_argument('--point',help='单独查看一个观测点')
    a=p.parse_args()
    try:
        allrows=list(read_table(a.file))
        items=infer([r for r in allrows if not a.point or r['point']==a.point])
        out={'summary':summary(items),'points':items}
        if a.json:
            with a.json.open('x',encoding='utf-8') as f:
                json.dump(out,f,ensure_ascii=False,indent=2)
        print(json.dumps(out if a.point else out['summary'],ensure_ascii=False,indent=2))
        for it in items:
            if it['status']=='unresolved':
                print(it['sample'],it['point'],it['reason'])
        return 1 if any(it['status']=='unresolved' for it in items) else 0
    except (ValueError,OSError,csv.Error) as e:
        p.error(str(e))


if __name__=='__main__':
    raise SystemExit(main())
