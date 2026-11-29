import tempfile
import unittest
from pathlib import Path
from scripts.turkish_asr_quality import choose_rows,errors


class TurkishPublicQualityTests(unittest.TestCase):
    def test_reference_selection_distinct_and_reproducible(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test.tsv'
            rows=['1\t1.wav\tİstanbul\tistanbul\tx\t10\tMALE',
                  '1\t2.wav\tİstanbul\tistanbul\tx\t10\tMALE',
                  '2\t3.wav\tIşık\tışık\tx\t10\tFEMALE']
            path.write_text('\n'.join(rows),encoding='utf-8')
            selected=choose_rows(path,2)
            path.write_text('\n'.join(reversed(rows)),encoding='utf-8')
            self.assertEqual(selected,choose_rows(path,2))
            self.assertEqual(set(selected.values()),{'İstanbul','Işık'})
            self.assertEqual(errors('İSTANBUL ışık','istanbul IŞIK')['word_errors'],0)
