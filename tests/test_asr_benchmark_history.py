import tempfile
import unittest
from pathlib import Path
from sonalore.asr_benchmark_history import store_session,read_sessions,session_summary,validate_session


def fixture():
    def device(name,compute,seconds,wer):
        return dict(model='small',device=name,compute=compute,audio_seconds=5,runs=[
            dict(seconds=seconds+1,wer=wer,cer=wer,words=10),
            dict(seconds=seconds,wer=wer,cer=wer,words=10)],transcript='private')
    return dict(version=1,model='small',language='tr',audio_seconds=5,with_reference=True,
                requested=['cpu','cuda'],results=[device('cpu','int8',4,.1),device('cuda','float16',1,.2)],
                audio_path='private.wav')


class ASRHistoryTests(unittest.TestCase):
    def test_roundtrip_whitelists_and_comparison(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            entry=store_session(home,fixture())
            rows,invalid=read_sessions(home)
            self.assertEqual(invalid,0)
            self.assertEqual(len(rows),1)
            self.assertNotIn('private',str(rows))
            self.assertIn('4.00×',session_summary(entry))
            self.assertIn('daha kötü',session_summary(entry))

    def test_partial_and_invalid_results(self):
        data=fixture()
        data['results']=data['results'][:1]
        self.assertIn('karşılaştırma yapılamaz',session_summary(data))
        data['results']*=2
        with self.assertRaises(ValueError):
            validate_session(data)
