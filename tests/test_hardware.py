import json
import subprocess
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from sonalore.hardware import choose,probe,resolved_command
from sonalore.runtime import cpu_retry
from sonalore.desktop import command


class HardwareTests(unittest.TestCase):
    def test_cached_selection(self):
        self.assertEqual(choose(['large-v3','large-v3-turbo','small'],True,11000)['model'],'large-v3-turbo')
        self.assertEqual(choose(['large-v3','large-v3-turbo','small'],True,11000,'precision')['model'],'large-v3')
        self.assertEqual(choose(['large-v3','small'],True,3500)['model'],'small')
        self.assertEqual(choose(['large-v3','small'],False,11000)['device'],'cpu')
        self.assertEqual(choose(['base','small'],quality='fast')['model'],'base')
        self.assertEqual(choose([]),dict(model='small',device='cpu',compute='int8',cached=False))
        with self.assertRaises(ValueError): choose([],offline=True)

    def test_probe_is_bounded_and_offline(self):
        response=SimpleNamespace(stdout=json.dumps(dict(cached=['small','unknown'],cuda=True,vram=7000)))
        with patch('sonalore.hardware.subprocess.run',return_value=response) as run:
            self.assertEqual(probe(),dict(cached=['small'],cuda=True,vram=7000))
            self.assertEqual(run.call_args.kwargs['env']['HF_HUB_OFFLINE'],'1')
            self.assertEqual(run.call_args.kwargs['timeout'],18)
        with patch('sonalore.hardware.subprocess.run',side_effect=subprocess.TimeoutExpired('probe',18)):
            self.assertFalse(probe()['cuda'])

    def test_retry_resolves_actual_model(self):
        args=command(['test.wav'],'auto','tr','cpu')
        updated=resolved_command(args,choose(['small'],True,4000))
        self.assertEqual(updated[updated.index('--device')+1],'cuda')
        self.assertEqual(cpu_retry(updated)[updated.index('--device')+1],'cpu')
        self.assertEqual(cpu_retry(updated)[updated.index('--model')+1],'small')
        self.assertEqual(args[args.index('--model')+1],'auto')


    def test_missing_cuda_libraries_select_cpu(self):
        from sonalore.hardware import inspect_local
        from sonalore.runtime import CUDAUnavailable
        import sys
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            model=Path(d)
            for f in ('model.bin','config.json','tokenizer.json'): (model/f).write_bytes(b'x')
            utils=SimpleNamespace(download_model=lambda name,**kwargs: str(model) if name=='small' else '/nonexistent')
            with patch.dict(sys.modules,{'faster_whisper.utils':utils}), patch('sonalore.hardware.shutil.which',return_value='nvidia-smi'), patch('sonalore.hardware.subprocess.run',return_value=SimpleNamespace(stdout='12000\n')), patch('sonalore.runtime.check_cuda',side_effect=CUDAUnavailable('cublas64_12.dll')):
                info=inspect_local()
                self.assertFalse(info['cuda'])
                self.assertEqual(choose(**info)['device'],'cpu')
