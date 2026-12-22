"""从随包原始观测表复算正文，和配套文件逐条进行交叉检验。"""
import argparse
import csv
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path
import statistics
from infer import infer,read_table,require,changed,summary,REGS
from profile_pe import summarize

DEFAULT=Path(__file__).resolve().parents[1]/'data'


def table(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def histogram_result(folder):
    raw=json.loads((folder/'histograms.json').read_text(encoding='utf-8'))
    identity=json.loads((folder/'identity.json').read_text(encoding='utf-8'))[0]
    sizes={s['name']:s['virtual_size'] for s in identity['sections']}
    out={}
    for group,items in raw.items():
        out[group]={}
        for name,h in items.items():
            s=summarize(h['hist'])
            require(s['bytes']==sizes[name],name+' 长度与 PE 不同')
            out[group][name]=s
    return out


def compare_reference(folder):
    # 同一个非零数，比较两种分母。只改直方图的 0 号桶，不接触映像。
    samples=json.loads((folder/'histograms.json').read_text(encoding='utf-8'))['A']
    out={}
    for r in table(folder/'reference.csv'):
        name=r['section']
        h=samples[name]['hist'].copy()
        n=int(r['vsize'])
        require(n==sum(h),name+' 参考长度不符')
        padded=(n+4095)//4096*4096
        h[0]+=padded-n
        nz=int(r['nonzero_reference'])
        ref=round(100*nz/padded,1)
        require(ref==float(r['percent_in_log']),name+' 参考日志的百分比不符')
        stats=summarize(h)
        out[name]=dict(raw_length=n,aligned_length=padded,percent_virtual=round(100*nz/n,1),
                       percent_aligned=ref,local_aligned_entropy=stats['entropy'],
                       report_entropy=float(r['entropy_in_report']),
                       delta_nonzero=stats['nonzero']-nz)
    return out


def check_bits(rows,index,baseline):
    # 对每次已记录的翻转分别计算期望的输出变化，防止只凭相等的总数误判。
    seen=defaultdict(set)
    destinations=Counter()
    for r in rows:
        p,im,s,b=r['point'],r['image'],'S'+r['slot'],int(r['bit'])
        key=(p,im,s)
        require(0<=b<64 and b not in seen[key],str(key)+' 位号越界或重复')
        seen[key].add(b)
        mask=1<<b
        require(int(r['before'],16)==baseline[(p,im)]['entry'+r['slot']],str(key)+' 基线变化')
        require(int(r['before'],16)^int(r['after'],16)==mask,str(key)+' 输入不是单比特改变')
        model=index[p]
        expect=mask if model['top']==s else 0
        require(int(r['top_delta'],16)==expect,str(key)+' 栈顶响应异常')
        regs=[reg for reg,src in model['transfer'].items() if src==s]
        diff='|'.join(f'{reg}={mask:x}' for reg in REGS if reg in regs) or '-'
        require(diff==r['regs_delta'],f'{p} {im} {s} bit {b} 的寄存器差分有反例')
        require(all(r[k]=='0' for k in ['flags_delta','sp_change','xmm_changed','other_write','past_write']),
                str(key)+' 出现额外副作用')
        destinations[(s,'top' if expect else 'register' if regs else 'neither')]+=1
    expected={(p,i,'S1') for p,i in baseline}
    expected.update((p,i,'S2') for p,i in baseline if p in ('K007','K008','K097','K098'))
    require(set(seen)==expected and all(len(g)==64 for g in seen.values()), '位号覆盖不全')
    return dict(rows=len(rows),batches=len(seen),destinations={a+'_'+b:c for (a,b),c in destinations.items()})


def check_flags(rows,index,baseline):
    bits=(0,2,4,6,7,11)
    planned={2|sum(1<<b for j,b in enumerate(bits) if n&(1<<j)) for n in range(64)}
    seen=defaultdict(set)
    for r in rows:
        p,im=r['point'],r['image']
        model=index[p]
        a,b=int(r['input'],16),int(r['output'],16)
        require(a not in seen[(p,im)],'标志组合重复 '+p)
        seen[(p,im)].add(a)
        require(a==b and int(r['sp_delta'])==model['sp_delta'],p+' 标志或栈差改变')
        n=int(baseline[p,im]['insn_size'])
        top={'N':'P+'+str(n),'N+1':'P+'+str(n+1)}.get(model['top'],model['top'])
        require(top==r['top'] and (','.join(model['transfer']) or '-')==r['changed_gpr'],p+' 终点投影不符')
        require(all(int(r[f])==0 for f in ('changed_xmm','past_write','past_diff','write_other')),p+' 发生额外修改')
    require(set(seen)==set(baseline) and all(x==planned for x in seen.values()),'标志位实验不完整')
    return dict(rows=len(rows),groups=len(seen),combinations=len(planned))


def check_detail(path,raw):
    # 仅在有逐事件数据的观测中展开读写宽度，区分“写过”和“最终不同”。
    records={(r['point'],r['image'],r['case']):r for r in raw}
    seen=set()
    traces={}
    for line in path.read_text(encoding='utf-8').splitlines():
        d=json.loads(line)
        key=d['point'],d['image'],d['case']
        require(key not in seen,'逐事件记录重复')
        seen.add(key)
        r=records[key]
        for field,reg,hashkey in [('before','regs_in','xmm_in_sha256'),('after','regs_out','xmm_out_sha256')]:
            v=d[field]
            require(len(v)==31 and tuple(v[:15])==r[reg], 'GPR '+str(key))
            digest=sha256(b''.join(n.to_bytes(16,'little') for n in v[15:])).hexdigest()
            require(digest==r[hashkey],'XMM '+str(key))
        require(d['stack_in']==r['sp_in'] and d['stack_out']==r['sp_out'],'栈地址不符')
        require(d['inslot']==[r['next_ip']]+[r['entry'+str(i)] for i in (1,2,3)],'输入槽不符')
        require(d['outslot']==[int(r['exit'+str(i)],16) for i in range(4)],'输出槽不符')
        touched={'R':set(),'W':set()}
        for op,region,pos,width in d['ev']:
            if region=='s':
                touched[op].update(range(pos,pos+width))
        require(sorted(touched['W'])==d['write_start'] and sorted(touched['R'])==d['read_set'],'事件与集合不符')
        require(len(touched['R'])==int(r['nr']) and len(touched['W'])==int(r['nw']),'读写长度不符')
        if d['image']=='A' and d['case']=='base':
            traces[d['point']]=dict(events=len(d['ev']),read=len(touched['R']),written=len(touched['W']),
                                   changed=int(r['diff']),slot1_reads=sum(1 for op,z,pos,n in d['ev']
                                   if z=='s' and op=='R' and pos<16 and pos+n>8))
    expect={(p,im,c) for p in ('K001','K007','K008','K017','K097','K098')
            for im in ('A','B') for c in ('base','s1','s2','coupled')}
    require(seen==expect,'示例事件不齐全')
    return dict(records=len(seen),examples=traces)


def count_by(items):
    return dict(sorted(Counter(items).items()))


def run(folder):
    raw=list(read_table(folder/'trace.csv'))
    ctrl=list(read_table(folder/'control.csv'))
    a,b=infer(raw),infer(ctrl)
    for it in a+b:
        require(it['status']=='supported',it['point']+' '+it.get('reason',''))
    require(all(int(r['pre_call_sp'],16)-8==r['sp_in'] for r in ctrl),'普通调用的栈口径不正确')
    index={i['point']:i for i in a}
    require(len(index)==len(a),'内置实验点重名')
    grouped=defaultdict(set)
    for r in raw:
        grouped[r['point'],r['image']].add(r['case'])
        d=r['sp_out']-r['sp_in']
        require(d in (0,8,16) and int(r['exit'+str(d//8)],16)==r['top'],'按栈差读取的栈顶不符')
        require(0<=int(r['diff'])<=int(r['nw']),'差异量超过写入覆盖范围')
        require(all(int(r[k])==0 for k in ('past_write','past_diff','write_other')),'观测到额外写入')
    planned=set('base s1 s2 s3 reg align zero fill coupled coupled2 test'.split())
    require(set(grouped)=={(p,im) for p in index for im in ('A','B')} and all(c==planned for c in grouped.values()),'主实验不完整')
    baseline={(r['point'],r['image']):r for r in raw if r['case']=='base'}
    pre=table(folder/'precheck.csv')
    require(len(pre)==len(index) and {r['point'] for r in pre}==set(index),'前序证据不完整')
    misses=[]
    hits=[]
    no_context=[]
    for r in pre:
        pt=r['point']
        m=index[pt]
        if r['byte_guess']!='-' and not m['transfer']:
            misses.append(pt)
        if r['context_op']=='push':
            require(m['transfer']=={r['context_arg']:'S1'},pt+' 前序和实验冲突')
            hits.append(pt)
        elif m['transfer']:
            no_context.append(pt)
    extra=table(folder/'context.csv')
    require(len(extra)==len(index) and {r['point'] for r in extra}==set(index),'扩充前序证据不全')
    confirmed=[]
    for row in extra:
        pt=row['point']
        transfer=index[pt]['transfer']
        if row['previous_op']=='push':
            require(transfer=={row['previous_reg']:'S1'},pt+' 保存寄存器与干预结果不符')
            confirmed.append(pt)
        if pt in misses:
            require(row['displacement']=='+0x50' and row['previous_op'] in ('lea','mov'),pt+' 位移反例不符')
    coarse=[r for r in raw if r['case'] in ('coupled','coupled2')]
    for r in coarse:
        for reg,src in index[r['point']]['transfer'].items():
            require(src=='S1' and r['entry1']==r['regs_in'][REGS.index(reg)],'保存条件未满足')
        require(not changed(r),'耦合对照出现未解释的变化')
    groups={}
    for p,m in index.items():
        r=baseline[p,'A']
        groups.setdefault(m['top'],[]).append(r)
    def mem(g):
        w=[int(x['nw']) for x in g]
        return dict(n=len(w),min=min(w),median=statistics.median(w),max=max(w),
                    low=min(int(x['write_lo']) for x in g),high=max(int(x['write_hi']) for x in g))
    one=[r for r in raw if r['case']=='base' and r['image']=='A']
    out={'driver':summary(a),'control':summary(b),
         'control_by_symbol':count_by(m['label'] for m in b),
         'symbol_top':count_by(i['label']+' / '+i['top'] for i in a),
         'changes':{case:sum(bool(changed(x)) for x in raw if x['case']==case and x['image']=='A')
                    for case in ('zero','base','coupled','coupled2')},
         'predecessors':{'byte_candidates':sum(r['byte_guess']!='-' for r in pre),
                         'routine_push':sum(r['linear_op']=='push' for r in pre),'context_push':len(hits),
                         'contradicted':misses,'initial_gaps':no_context,'extended_push':len(confirmed),
                         'extension':sorted(set(confirmed)-set(hits)),
                         'remaining_transfers_without_predecessor':sorted(set(no_context)-set(confirmed))},
         'written_bytes':{top:mem(g) for top,g in groups.items()},
         'stack_A_base':{'written':sum(int(r['nw']) for r in one),'different':sum(int(r['diff']) for r in one),
                         'rows_with_difference':sum(r['nw']!=r['diff'] for r in one)},
         'bits':check_bits(table(folder/'slots.csv'),index,baseline),
         'flags':check_flags(table(folder/'flags.csv'),index,baseline),
         'events':check_detail(folder/'detail.jsonl',raw),
         'sections':histogram_result(folder),'reference':compare_reference(folder)}
    return out,a+b


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,default=DEFAULT)
    p.add_argument('--out',type=Path,help='可选，需指定一个尚不存在的目录')
    a=p.parse_args()
    try:
        results,points=run(a.data)
        if a.out:
            a.out.mkdir(parents=True,exist_ok=False)
            for filename,obj in [('summary.json',results),('points.json',points)]:
                (a.out/filename).write_text(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
        for k in ['driver','control','changes','predecessors','bits','flags','stack_A_base']:
            print(k,json.dumps(results[k],ensure_ascii=False,sort_keys=True))
        print('PASS')
    except (ValueError,OSError,csv.Error,KeyError,IndexError,TypeError) as e:
        p.error(str(e))


if __name__=='__main__':
    main()
