import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import measure as m
from score import score


class Tests(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as td, patch.object(m,'post') as send:
            d=Path(td)/'offline'
            d.mkdir()
            self.assertEqual(m.collect('offline','O',d/'fit.jsonl'),0)
            fit=m.validate(d/'fit.jsonl','O')
            self.assertEqual(len(fit),360)
            for p in ('O','S'):
                self.assertEqual(m.collect('offline',p,d/(p+'.jsonl'),fit),0)
                self.assertEqual(len(m.validate(d/(p+'.jsonl'),p,fit)),192)
            send.assert_not_called()
            r=score(d)
            self.assertFalse(r['all_gates'])
            self.assertEqual(r['overall']['specificity_O4'],1)
            lines=(d/'S.jsonl').read_bytes().splitlines(True)
            for bad in (lines[:-1],lines[::-1],[lines[0].replace(b'"state"',b'"text"')]+lines[1:]):
                (d/'S.jsonl').write_bytes(b''.join(bad))
                with self.assertRaises(ValueError): score(d)

    def test_prompts(self):
        import json
        for q in m.bank().values():
            a,b=[json.loads(m.request(q,v)) for v in '34']
            self.assertNotEqual(a.pop('model'),b.pop('model'))
            self.assertEqual(a,b)
        self.assertEqual(m.sketch('B01','<think>C</think> **A**')[0],1)
        self.assertIsNone(m.sketch('B01','A or C'))
        self.assertEqual(m.sketch('I03','Rain.'),m.sketch('I03','<think>test</think>rain.'))

    def test_guards(self):
        with patch.dict(m.os.environ,{},clear=True),patch.object(m,'post') as send:
            with self.assertRaises(ValueError):m.collect('live','O',None)
            send.assert_not_called()
        j=m.plan('O')[0]
        with patch.object(m,'post',return_value=(403,b'private')) as send:
            self.assertEqual(m.sample(j,m.bank()[j['item']],'live','dummy')['state'],'http')
            self.assertEqual(send.call_count,1)
