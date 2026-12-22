"""把离线前后状态的 JSON Lines 转成 infer.py 接受的表格，可生成无代码的练习数据。"""
import argparse
import csv
from io import StringIO
import json
from pathlib import Path
from infer import REGS, NEED, require, uint

def hx(value):
    if isinstance(value,str):
        return format(uint(value),'x')
    require(type(value) is int and 0<=value<2**64,'数值须在 uint64 范围内')
    return format(value,'x')


def flatten(record):
    # sp 是观测时刻的 RSP，slots 从该时刻的栈顶起，以低地址在前。
    out={k:record[k] for k in ('sample','point','image','case','label')}
    for k in out:
        require(isinstance(out[k],str) and out[k] and (out[k][0].isalnum() or out[k][0] in '_.'),
                '标识符须以文字、数字、点或下划线开始')
    a,b=record['before'],record['after']
    require(len(a['slots'])>=4 and len(b['slots'])>=1,'缺少入口四槽或出口栈顶')
    for key,values in [('in',a),('out',b)]:
        out['sp_'+key]=hx(values['rsp'])
        out['flags_'+key]=hx(values['flags'])
        out['regs_'+key]='.'.join(hx(values['regs'][r]) for r in REGS)
    out['next_ip']=hx(a['slots'][0])
    out['top']=hx(b['slots'][0])
    for i in (1,2,3):
        out['entry'+str(i)]=hx(a['slots'][i])
    return out


def demo():
    """独立合成的普通状态对。只演示判读的输入契约，不模拟保护器。"""
    for j,im in enumerate(('L','R')):
        for case in ('base','s1','s2','s3','reg','test'):
            vals={r:0xd000*(j+1)+i+(0x330 if case=='reg' else 0) for i,r in enumerate(REGS)}
            next_ip=0x3100+j*0x12000
            sp=0x7000+j*0x24000
            slots=[next_ip]+[0x500000+32*j+i+(256 if case=='s'+str(i) else 0) for i in (1,2,3)]
            if case=='test':
                slots[2]+=1<<62
            flags=2 if case!='test' else 0x43
            after=dict(vals)
            after['r10']=slots[2]
            yield dict(sample='classroom',point='demo',image=im,case=case,label='plain',
                       before=dict(rsp=sp,flags=flags,slots=slots,regs=vals),
                       after=dict(rsp=sp,flags=flags,slots=[next_ip],regs=after))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--demo',action='store_true',help='输出 JSONL 练习记录')
    g.add_argument('--input',type=Path,help='按行读取 JSON 对象')
    p.add_argument('--out',type=Path,required=True,help='只创建新文件')
    a=p.parse_args()
    try:
        if a.demo:
            text=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in demo())
        else:
            buf=StringIO()
            w=csv.DictWriter(buf,fieldnames=NEED,lineterminator='\n')
            w.writeheader()
            with a.input.open(encoding='utf-8-sig') as f:
                n=0
                for n,line in enumerate(f,1):
                    try:
                        w.writerow(flatten(json.loads(line)))
                    except (ValueError,KeyError,TypeError,IndexError) as e:
                        raise ValueError(f'第 {n} 行不完整或无效 {e}') from e
                require(n>0,'输入为空')
            text=buf.getvalue()
        with a.out.open('x',encoding='utf-8',newline='') as f:
            f.write(text)
    except (OSError,ValueError) as e:
        p.error(str(e))


if __name__=='__main__':
    main()
