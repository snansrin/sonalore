import tempfile
import unittest
from pathlib import Path
from sonalore.core import save,load
from sonalore.semantic_memory import search_semantic,CACHE,unit
from sonalore.archive import move_to_trash


class FakeEmbedder:
    signature='fake'
    def __init__(self): self.calls=[]
    def encode(self,texts):
        self.calls.append(texts)
        return [unit(([1,0] if 'bakım' in t or 'onarım' in t else [0,1])+[0]*14) for t in texts]


class SemanticTests(unittest.TestCase):
    def test_semantic_match_cache_edit_and_trash(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d); p=home/'reports'/'a'; p.mkdir(parents=True)
            (p/'report.html').touch()
            def rows(text): save(p/'transcript.json',dict(rows=[dict(id='S1',start=0,text=text)]))
            rows('onarım planı')
            embed=FakeEmbedder()
            hits,info=search_semantic(home,'bakım',embedder=embed)
            self.assertEqual(hits[0]['ident'],'S1')
            self.assertEqual(info['scanned'],1)
            self.assertNotIn('onarım',str(load(home/CACHE)))
            search_semantic(home,'bakım',embedder=embed)
            self.assertEqual(len(embed.calls),3) # cached source, new query
            rows('bütçe planı')
            hits,_=search_semantic(home,'bakım',embedder=embed)
            self.assertEqual(hits,[])
            self.assertEqual(len(load(home/CACHE)['vectors']),1)
            move_to_trash(home,p)
            self.assertFalse((home/CACHE).exists())
            self.assertEqual(search_semantic(home,'bakım',embedder=embed)[0],[])

    def test_invalid_vectors(self):
        for v in ([0]*16,[float('nan')]*16,[1,2]):
            with self.assertRaises(ValueError): unit(v)
