import io
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock,patch
from sonalore.asr_benchmark import wav_seconds,run_device,checked_result,reference_text


def wav():
    stream=io.BytesIO()
    with wave.open(stream,'wb') as output:
        output.setparams((1,2,16000,0,'NONE','not compressed'))
        output.writeframes(bytes(32000))
    return stream.getvalue()


class ASRBenchmarkTests(unittest.TestCase):
    def test_bounded_format(self):
        self.assertEqual(wav_seconds(wav()),1)
        for value in (b'',bytes(1024*1024+1),wav()[:-2]):
            with self.assertRaises(ValueError):
                wav_seconds(value)
        self.assertEqual(reference_text('Merhaba'.encode()),'Merhaba')
        with self.assertRaises(ValueError):
            reference_text(b'   ')

    def test_two_passes_reuse_one_offline_engine_and_do_not_return_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            audio=Path(tmp)/'fixture.wav'; audio.write_bytes(wav())
            engine=Mock()
            engine.transcribe.return_value={'language':'tr','rows':[{'text':'Merhaba dünya'}]}
            factory=Mock(return_value=engine)
            clock=iter([0.,2.,3.,4.]).__next__
            with patch('sonalore.asr_benchmark.available_ram_mb',return_value=16000):
                value=run_device(audio,'small','cpu','tr','Merhaba dünya',engine_factory=factory,clock=clock)
            self.assertEqual(engine.transcribe.call_count,2)
            self.assertTrue(factory.call_args.args[0].offline)
            self.assertEqual([r['seconds'] for r in value['runs']],[2,1])
            self.assertEqual([r['wer'] for r in value['runs']],[0,0])
            self.assertNotIn('Merhaba',str(value))
            self.assertEqual(checked_result(value,'small','cpu',1,True),value)
            with self.assertRaises(ValueError):
                checked_result(value,'small','cpu',1,False)

    def test_memory_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            audio=Path(tmp)/'fixture.wav'; audio.write_bytes(wav())
            factory=Mock()
            with patch('sonalore.asr_benchmark.available_ram_mb',return_value=100):
                with self.assertRaises(ValueError):
                    run_device(audio,'small','cpu','tr',engine_factory=factory)
            factory.assert_not_called()
