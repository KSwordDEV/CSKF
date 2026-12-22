"""逐行显示受控对照与留出检验。没有点名依赖，适用于自备观测文件。"""
import argparse
from pathlib import Path
from infer import REGS, changed, read_table, require, infer

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('point')
    p.add_argument('--file',type=Path,default=Path(__file__).resolve().parents[1]/'data'/'trace.csv')
    p.add_argument('--sample')
    p.add_argument('--image')
    a=p.parse_args()
    try:
        rows=[r for r in read_table(a.file) if r['point']==a.point and (not a.sample or a.sample==r['sample'])]
        require(len({r['sample'] for r in rows})==1,'请指定有效且唯一的样本和点号')
        images=sorted({r['image'] for r in rows})
        im=a.image or images[0]
        curr=[r for r in rows if r['image']==im]
        require(curr,'找不到这一组')
        print('sample',rows[0]['sample'],'point',a.point,'label',rows[0]['label'],'display',im)
        print('case          delta    top                 S1                  S2                  GPR change (input -> output)')
        for r in curr:
            pairs=[]
            for name in changed(r):
                i=REGS.index(name)
                pairs.append(f"{name} {r['regs_in'][i]:016x} -> {r['regs_out'][i]:016x}")
            print(f"{r['case']:12} {r['sp_out']-r['sp_in']:+5}     {r['top']:016x}    {r['entry1']:016x}    {r['entry2']:016x}    {', '.join(pairs) or '-'}")
        item=infer(rows)[0]
        if item['status']!='supported':
            print('unresolved',item['reason'])
            return 1
        print('all images',images,'train',item['train'],'holdout',item['holdout'])
        print('delta',item['sp_delta'],'top',item['top'],'transfer',item['transfer'])
        return 0
    except (ValueError,OSError) as e:
        p.error(str(e))

if __name__=='__main__':
    raise SystemExit(main())
