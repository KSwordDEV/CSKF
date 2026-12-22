"""故意打坏副本，确认分析程序能够发现反例。只有临时文件会被改动。"""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from convert import demo,flatten
from infer import NEED, infer, read_table
from reproduce import DEFAULT, run
from profile_pe import info,summarize


def parse(rows):
    with tempfile.TemporaryDirectory() as folder:
        p=Path(folder)/'exercise.csv'
        with p.open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=NEED)
            w.writeheader()
            for record in rows:
                w.writerow(flatten(record))
        return list(read_table(p))


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw=list(read_table(DEFAULT/'trace.csv'))
        cls.r=run(DEFAULT)

    def setUp(self):
        self.rows=[r.copy() for r in self.raw if r['point']=='K007']

    def bad(self,rows,part):
        entry=infer(rows)[0]
        self.assertEqual(entry['status'],'unresolved')
        self.assertIn(part,entry['reason'])

    def test_expected_files(self):
        for name,res in zip(('summary','points'),self.r):
            self.assertEqual(res,json.loads((DEFAULT.parent/'results'/(name+'.json')).read_text(encoding='utf-8')))

    def test_known_pair_and_corner_cases(self):
        models={m['point']:m for m in self.r[1]}
        self.assertEqual(models['K007']['transfer'],{'rcx':'S1'})
        self.assertEqual(models['K008']['top'],'N+1')
        self.assertEqual(models['K097']['top'],'S1')
        self.assertEqual(models['K098']['top'],'S2')

    def test_keeps_displacement_separate(self):
        models={m['point']:m for m in self.r[1]}
        for p in ('K006','K040','K042','K085'):
            self.assertFalse(models[p]['transfer'])
            self.assertEqual(models[p]['top'],'N+1')

    def test_other_input_with_new_relation(self):
        self.assertEqual(infer(parse(demo()))[0]['transfer'],{'r10':'S2'})

    def test_missing(self):
        self.bad(self.rows[:-1],'缺实验')

    def test_same_image_renamed(self):
        a=[r for r in self.rows if r['image']=='A']
        self.bad(a+[dict(r,image='B') for r in a],'第二组')

    def test_frozen_slots(self):
        self.bad([dict(r,entry1=0,entry2=0,entry3=0) for r in self.rows],'单槽')

    def test_two_changes(self):
        next(r for r in self.rows if r['case']=='s1')['entry3']^=4
        self.bad(self.rows,'单槽')

    def test_unknown_top(self):
        self.bad([dict(r,top=r['next_ip']+3) for r in self.rows],'唯一')

    def test_register_upper_half_lost(self):
        last=self.rows[-1]
        v=list(last['regs_out'])
        v[2]^=1<<63
        last['regs_out']=tuple(v)
        self.bad(self.rows,'寄存器反例')

    def test_stack_delta(self):
        self.rows[-1]['sp_out']+=8
        self.bad(self.rows,'栈差反例')

    def test_flag(self):
        self.rows[-1]['flags_out']^=0x40
        self.bad(self.rows,'标志位')

    def test_external_write(self):
        self.rows[-1]['write_other']='1'
        self.bad(self.rows,'写入')

    def test_xmm(self):
        self.rows[-1]['xmm_out_sha256']='0'*64
        self.bad(self.rows,'XMM')

    def test_repeated_row(self):
        rows=list(demo())
        with self.assertRaisesRegex(ValueError,'重复记录'):
            parse(rows+[rows[1]])

    def test_corrupt_pe(self):
        for bad in (b'not a PE',b'MZ',b'MZ'+b'\0'*120):
            with self.assertRaises(ValueError):
                info(bad)

    def test_empty_is_not_zero_entropy(self):
        self.assertIsNone(summarize([0]*256)['entropy'])
        self.assertEqual(summarize([1]+[0]*255)['entropy'],0)

    def test_holdout_top(self):
        x=self.rows[-1]
        x['top']+=1
        self.bad(self.rows,'栈顶反例')


if __name__=='__main__':
    unittest.main(verbosity=2)
