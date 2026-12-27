from unittest.mock import patch
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sample as s

class Tests(unittest.TestCase):
    def test_plan(self):
        for p in 'OS':
            jobs=s.schedule(p)
            self.assertEqual(len(jobs),192)
            self.assertEqual(len({s.raw(j) for j in jobs}),192)
            self.assertEqual(len({s.body(j) for j in jobs}),16)
        for x,y in zip(s.schedule('O'),s.schedule('S')):
            self.assertEqual(s.body(x),s.body(y))
            a,b=[json.loads(s.body(dict(x,spelling=k))) for k in ('canonical','lower')]
            self.assertEqual(a.pop('model').lower(),b.pop('model'))
            self.assertEqual(a,b)
            self.assertEqual(set(a),{'stream','messages','max_tokens'})
            self.assertEqual(a['max_tokens'],4096)

    def test_no_network(self):
        with TemporaryDirectory() as tmp,patch.object(s,'post') as api:
            f=Path(tmp)/'demo'
            s.run('O','offline',f)
            self.assertEqual(len(s.validate('O',f)),192)
            with patch.dict(s.os.environ,{},clear=True):
                self.assertRaises(ValueError,s.run,'S','live',f)
            api.assert_not_called()
            f.write_bytes(f.read_bytes()[:-1])
            self.assertRaises(ValueError,s.validate,'O',f)

    def test_unmatched(self):
        j=s.schedule('O')[0]
        for code,body,label in [(400,b'untrusted','refused'),(200,b'{"model":"secret"}','mismatch'),
                                (200,b'{"base_resp":{"status_code":2013}}','refused')]:
            with patch.object(s,'post',return_value=(code,body)) as p:
                r=s.attempt(j,'live','dummy')
                self.assertEqual(r['state'],label)
                p.assert_called_once()
                self.assertNotIn('secret',str(r))
                self.assertNotIn('untrusted',str(r))

    def test_rejected_and_skipped(self):
        import analysis
        left=s.schedule('O')
        allrows=[s.blank(j) for j in left+s.schedule('S')]
        allrows[0]['state']='refused'
        r=analysis.summarize(allrows)
        h=r[left[0]['spelling']]['overall']['arms'][left[0]['arm']]
        self.assertEqual((h['observed'],h['missing'],h['rejected']),(1,47,1))
        self.assertFalse(r['lower']['all_gates'] or r['canonical']['all_gates'])
