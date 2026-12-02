import unittest
from unittest.mock import patch
from types import SimpleNamespace
from sonalore.hardware import check_load_memory,free_vram_mb
from sonalore.runtime import CUDAUnavailable


class LoadMemoryTests(unittest.TestCase):
    def test_cpu_threshold(self):
        with patch('sonalore.hardware.available_ram_mb',return_value=2023):
            with self.assertRaisesRegex(ValueError,'2024 MiB'):
                check_load_memory('base','cpu','int8')
        with patch('sonalore.hardware.available_ram_mb',return_value=2024):
            check_load_memory('base','cpu','int8')

    def test_gpu_threshold(self):
        with patch('sonalore.hardware.free_vram_mb',return_value=2999):
            with self.assertRaisesRegex(CUDAUnavailable,'3000 MiB'):
                check_load_memory('small','cuda','float16')
        with patch('sonalore.hardware.free_vram_mb',return_value=3000):
            check_load_memory('small','cuda','float16')

    def test_unknown_memory_does_not_block(self):
        with patch('sonalore.hardware.available_ram_mb',return_value=None):
            check_load_memory('base','cpu','int8')
        with patch('sonalore.hardware.free_vram_mb',return_value=None):
            check_load_memory('small','cuda','float16')

    def test_custom_models_and_other_compute_types_unchanged(self):
        with patch('sonalore.hardware.available_ram_mb') as ram, patch('sonalore.hardware.free_vram_mb') as gpu:
            check_load_memory('/custom/model','cpu','int8')
            check_load_memory('small','cuda','int8')
            ram.assert_not_called()
            gpu.assert_not_called()

    def test_vram_probe_is_bounded_and_conservative(self):
        with patch('sonalore.hardware.shutil.which',return_value='nvidia-smi'), patch('sonalore.hardware.subprocess.run',return_value=SimpleNamespace(stdout='7000\n3000\n')) as run:
            self.assertEqual(free_vram_mb(),3000)
            self.assertEqual(run.call_args.kwargs['timeout'],4)
        with patch('sonalore.hardware.shutil.which',return_value=None):
            self.assertIsNone(free_vram_mb())
