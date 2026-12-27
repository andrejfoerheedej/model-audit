import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import collect as c


class Tests(unittest.TestCase):
    def test_schedule(self):
        for arm in ['O','S']:
            p=c.plan(arm)
            self.assertEqual(len(p),144)
            self.assertEqual(len(set(c.raw(x) for x in p)),144)
            for item in ('B01','B03'):
                orig=c.question(item,'original')
                self.assertEqual(orig,c.bank()[item])
                a=orig['prompt'].splitlines()
                b=c.question(item,'reversed')['prompt'].splitlines()
                self.assertEqual(a[:-10],b[:-10])
                self.assertEqual([l[3:] for l in a[-10:]], [l[3:] for l in b[-10:]][::-1])

    def test_data(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(c,'post') as post:
            file=Path(tmp)/'out.jsonl'
            self.assertEqual(c.collect('offline','O',file),0)
            self.assertEqual(len(c.check(file,'O')),144)
            post.assert_not_called()
            file.write_bytes(file.read_bytes()[:-1])
            with self.assertRaises(ValueError): c.check(file,'O')

    def test_guard(self):
        with patch.dict(c.os.environ,{},clear=True),patch.object(c,'post') as post:
            with self.assertRaises(ValueError):c.collect('live','O',None)
            post.assert_not_called()
