import json, tempfile, os
from pathlib import Path
import unittest
from unittest.mock import patch
import run


class Checks(unittest.TestCase):
    def test_integer(self):
        for x in [r'\boxed{007}',r'$$\boxed { 7 }$$','007',r'<think>8</think>\boxed{7}.',r'\[\boxed{7}\]']:
            self.assertEqual(run.parse(x),7)
        for x in [r'\boxed{1/7}',r'\boxed{-7}',r'\boxed{7} or 9',r'<think>\boxed{7}','1000','no answer']:
            self.assertIsNone(run.parse(x))

    def test_stream(self):
        data=[b'data: '+json.dumps(dict(model='MiniMax-M4',choices=[dict(delta=dict(content=t),finish_reason=f)])).encode() for t,f in [(r'\box',None),('ed{002}', 'stop')]]
        self.assertEqual(run.decode(data,{}),'incomplete')
        r={}
        self.assertEqual(run.decode(data+[b'data: [DONE]'],r),'ok')
        self.assertEqual(r['choice'],2)

    def test_offline(self):
        with tempfile.TemporaryDirectory() as td,patch.object(run.http.client,'HTTPSConnection') as post:
            run.collect('test.jsonl','offline',str(Path(td)/'fixture.jsonl'))
            a=run.grade('test.jsonl','offline',str(Path(td)/'fixture.jsonl'))
            self.assertEqual(a['totals']['total']['n'],30)
            t=Path(str(Path(td)/'fixture.jsonl')).read_text().splitlines(True)
            Path(str(Path(td)/'broken.jsonl')).write_text(''.join(t[:29]+t[:1]))
            with self.assertRaises(ValueError):run.grade('test.jsonl','offline',str(Path(td)/'broken.jsonl'))
            post.assert_not_called()

    def test_guard(self):
        with patch.dict(run.os.environ,{},clear=True),patch.object(run.http.client,'HTTPSConnection') as post:
            with self.assertRaises(ValueError): run.collect('test.jsonl','live','forbidden.jsonl')
            post.assert_not_called()
