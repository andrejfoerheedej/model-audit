from unittest.mock import patch
from pathlib import Path
import json,tempfile,unittest
import messages as m
import report


class Test(unittest.TestCase):
    def test_all(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(m,'post') as api:
            f=Path(tmp)
            for p in ('O','S'):
                d=f/(p+'.jsonl')
                self.assertEqual(m.collect('offline',p,d),0)
                self.assertEqual(len(m.check(d,p)),144)
            api.assert_not_called()
            for job in m.plan('O'):
                q=m.question(job['item'],job['variant'])
                a,b=[json.loads(m.request(q,k)) for k in '34']
                self.assertNotEqual(a.pop('model'),b.pop('model'))
                self.assertEqual(a,b)
                self.assertEqual(a['output_config']['effort'],'max')

    def test_parsing(self):
        j=m.plan('S')[0]
        data=dict(usage=dict(input_tokens=88,output_tokens=500),stop_reason='end_turn',
                  content=[dict(type='thinking',thinking='sensitive'),dict(type='text',text='C')])
        for model,state in [('MiniMax-M'+j['arm'][-1],'ok'),('unknown','mismatch')]:
            with patch.object(m,'post',return_value=(200,m.raw(dict(data,model=model)))) as api:
                r=m.one(j,'live','dummy')
                self.assertEqual(r['state'],state)
                self.assertNotIn('sensitive',str(r))
                self.assertNotIn('unknown',str(r))
                api.assert_called_once()
        with patch.dict(m.os.environ,{},clear=True),patch.object(m,'post') as api:
            with self.assertRaises(ValueError):m.collect('live','O',None)
            api.assert_not_called()
