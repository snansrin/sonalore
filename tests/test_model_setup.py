"""Provisioning regressions: no real installers, network or model weights in CI."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sonalore import model_setup as setup


class LocalModelSetupTests(unittest.TestCase):
    def test_ram_recommendation(self):
        self.assertEqual(setup.recommended_llm(4), 'qwen2.5:1.5b')
        self.assertEqual(setup.recommended_llm(8), 'qwen2.5:3b')
        self.assertEqual(setup.recommended_llm(16), 'qwen2.5:7b')
        self.assertEqual(setup.recommended_llm(0), 'qwen2.5:3b')

    def test_existing_whisper_is_reused_without_network(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory)
            for name in ('model.bin', 'config.json', 'tokenizer.json'):
                (model / name).write_bytes(b'fixture')
            with patch.object(setup, 'stage') as stage:
                self.assertEqual(setup.prepare_whisper(str(model)), model)
                self.assertEqual(setup.prepare_whisper(str(model), offline=True), model)
                stage.assert_not_called()

    def test_incomplete_whisper_is_not_ready_and_offline_never_downloads(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory)
            (model / 'model.bin').write_bytes(b'fixture')
            self.assertIsNone(setup.whisper_path(str(model)))
            with self.assertRaisesRegex(ValueError, 'yerelde bulunamadı'):
                setup.prepare_whisper(str(model), offline=True)

    def test_ready_llm_skips_installer_and_pull(self):
        with patch.object(setup, 'model_ready', return_value=True), \
                patch.object(setup, 'ensure_ollama') as ensure, \
                patch.object(setup.subprocess, 'run') as run, \
                patch.object(setup, 'api', return_value={'done': True}):
            setup.prepare_llm('qwen2.5:7b')
            ensure.assert_not_called()
            run.assert_not_called()

    def test_server_restart_rechecks_existing_model(self):
        with patch.object(setup, 'model_ready', side_effect=[False, True, True]), \
                patch.object(setup, 'ensure_ollama', return_value='ollama') as ensure, \
                patch.object(setup.subprocess, 'run') as run, \
                patch.object(setup, 'api', return_value={'done': True}):
            setup.prepare_llm('qwen2.5:3b')
            ensure.assert_called_once()
            run.assert_not_called()

    def test_missing_llm_is_pulled_once_and_verified(self):
        with patch.object(setup, 'require_space'), \
                patch.object(setup, 'model_ready', side_effect=[False, False, True]), \
                patch.object(setup, 'ensure_ollama', return_value='ollama'), \
                patch.object(setup.subprocess, 'run') as run, \
                patch.object(setup, 'api', return_value={'done': True}):
            setup.prepare_llm('qwen2.5:3b')
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0], ['ollama', 'pull', 'qwen2.5:3b'])
            self.assertEqual(run.call_args.kwargs['env']['OLLAMA_HOST'], '127.0.0.1:11434')
            self.assertEqual(run.call_args.kwargs['env']['OLLAMA_NO_CLOUD'], '1')

    def test_failed_verification_is_not_success(self):
        with patch.object(setup, 'require_space'), \
                patch.object(setup, 'model_ready', return_value=False), \
                patch.object(setup, 'ensure_ollama', return_value='ollama'), \
                patch.object(setup.subprocess, 'run'):
            with self.assertRaisesRegex(RuntimeError, 'doğrulanamadı'):
                setup.prepare_llm('qwen2.5:3b')

    def test_existing_ffmpeg_tools_are_not_reinstalled(self):
        with patch.object(setup, 'refresh_windows_path'), \
                patch.object(setup.shutil, 'which', side_effect=lambda name: name), \
                patch.object(setup, 'install_winget') as install, \
                patch.object(setup.subprocess, 'run') as run:
            setup.ensure_ffmpeg()
            install.assert_not_called()
            self.assertEqual(run.call_count, 3)

    def test_insufficient_space_stops_download(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(setup.shutil, 'disk_usage', return_value=SimpleNamespace(free=1)):
                with self.assertRaisesRegex(RuntimeError, 'Yetersiz disk'):
                    setup.require_space(directory, 2)

    def test_consent_required(self):
        with patch.object(setup, 'prepare_whisper') as whisper, \
                patch.object(setup, 'prepare_llm') as llm:
            with self.assertRaises(SystemExit):
                setup.main(['--llm', 'qwen2.5:3b'])
            whisper.assert_not_called()
            llm.assert_not_called()

    def test_cloud_models_rejected(self):
        with patch.object(setup, 'ensure_ollama') as ensure:
            with self.assertRaises(ValueError):
                setup.prepare_llm('example:cloud')
            ensure.assert_not_called()


if __name__ == '__main__':
    unittest.main()
