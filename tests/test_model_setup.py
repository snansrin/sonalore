"""Provisioning regressions: no real installers, network or model weights in CI."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sonalore import model_setup as setup


class LocalModelSetupTests(unittest.TestCase):
    def test_partial_preparation_is_recorded_and_retry_revalidates(self):
        from sonalore.core import load
        with tempfile.TemporaryDirectory() as d:
            state=Path(d)/'components.json'
            with patch.object(setup,'ensure_ffmpeg') as ffmpeg, \
                 patch.object(setup,'prepare_whisper') as whisper, \
                 patch.object(setup,'prepare_llm',side_effect=RuntimeError('unavailable')) as llm, \
                 patch.object(setup,'prepare_embedding') as embedding, \
                 patch.object(setup,'prepare_speakers') as speakers:
                with self.assertRaises(RuntimeError):
                    setup.prepare_components('small','qwen2.5:3b',state)
                self.assertEqual(load(state)['components'],{
                    'ffmpeg':'ready','whisper':'ready','llm':'failed',
                    'embedding':'unchecked','speakers':'unchecked'})
                embedding.assert_not_called()
                speakers.assert_not_called()
                summary=setup.preparation_summary(state)
                self.assertIn('Son hazırlık başarısız',summary)
                self.assertIn('Whisper (small)',summary)
                self.assertIn('Yerel dil modeli (qwen2.5:3b)',summary)
                llm.side_effect=None
                setup.prepare_components('small','qwen2.5:3b',state)
                self.assertTrue(all(v=='ready' for v in load(state)['components'].values()))
                self.assertEqual(whisper.call_count,2)
                self.assertEqual(ffmpeg.call_count,2)
                embedding.assert_called_once()
                speakers.assert_called_once()

    def test_interrupted_preparation_is_not_reported_as_ready(self):
        from sonalore.core import load
        with tempfile.TemporaryDirectory() as d:
            state=Path(d)/'components.json'
            with patch.object(setup,'ensure_ffmpeg'), patch.object(setup,'prepare_whisper',side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    setup.prepare_components('small','qwen2.5:3b',state)
            self.assertEqual(load(state)['components']['whisper'],'cancelled')
            self.assertEqual(load(state)['components']['llm'],'unchecked')
            self.assertIn('İptal edildi',setup.preparation_summary(state))

    @unittest.skipUnless(__import__('os').environ.get('DISPLAY') or __import__('os').name=='nt','desktop display needed')
    def test_first_setup_consent_is_not_repeated_after_failure(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        from sonalore.core import load
        with tempfile.TemporaryDirectory() as d:
            root=create_root()
            try:
                app=Studio(root,Path(d))
                with patch('sonalore.desktop.messagebox.askyesno',return_value=True) as consent, \
                     patch.object(app,'spawn') as spawn:
                    app.first_model_setup()
                    app.first_model_setup()
                    consent.assert_called_once()
                    spawn.assert_called_once()
                    self.assertIn('--state-file',spawn.call_args.args[0])
                self.assertEqual(load(app.model_setup_marker)['decision'],'attempted')
            finally:
                root.destroy()

    def test_ram_recommendation(self):
        self.assertEqual(setup.recommended_llm(4), 'qwen2.5:1.5b')
        self.assertEqual(setup.recommended_llm(8), 'qwen2.5:3b')
        self.assertEqual(setup.recommended_llm(16), 'qwen2.5:7b')
        self.assertEqual(setup.recommended_llm(0), 'qwen2.5:3b')

    def test_existing_whisper_is_reused_without_network(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory)
            for name in ('model.bin', 'config.json', 'tokenizer.json'):
                (model / name).write_bytes(b'fixture' if name == 'model.bin' else b'{"model": {}}')
            with patch.object(setup, 'stage') as stage:
                self.assertEqual(setup.prepare_whisper(str(model)), model)
                self.assertEqual(setup.prepare_whisper(str(model), offline=True), model)
                stage.assert_not_called()

    def test_corrupt_local_metadata_is_rejected_offline(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path/'model.bin').write_bytes(b'fixture')
            (path/'tokenizer.json').write_text('{"model":{}}')
            (path/'config.json').write_text('{')
            with self.assertRaises(ValueError):
                setup.prepare_whisper(str(path), offline=True)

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

    def test_whisper_engine_loads_once_and_never_claims_download_on_cache_hit(self):
        import sys
        from types import SimpleNamespace
        from unittest.mock import Mock
        from sonalore.core import Engine
        args = SimpleNamespace(model='small', device='cpu', compute_type='int8',
                               offline=False, no_model_download=True, language='tr',
                               vocabulary='', quality='standard')
        whisper = Mock()
        whisper.return_value.transcribe.return_value = ([], SimpleNamespace(language='tr', duration=1))
        with patch.dict(sys.modules, {'faster_whisper': SimpleNamespace(WhisperModel=whisper)}), \
                patch.object(setup, 'prepare_whisper', return_value=Path('local-model')) as prepare, \
                patch('sonalore.core.pcm_input', return_value=[]), \
                patch('sonalore.core.stage') as progress:
            engine = Engine(args)
            engine.transcribe('first.wav')
            engine.transcribe('second.wav')
            prepare.assert_called_once_with('small', offline=True)
            whisper.assert_called_once_with('local-model', device='cpu', compute_type='int8', local_files_only=True)
            self.assertEqual(whisper.return_value.transcribe.call_count, 2)
            self.assertFalse(any('indiriliyor' in call.args[0] for call in progress.call_args_list))

    def test_embedding_ready_skips_pull_and_checks_vector(self):
        with patch.object(setup, 'model_ready', return_value=True), \
                patch.object(setup.subprocess, 'run') as run, \
                patch.object(setup, 'api', return_value={'embeddings': [[1.] * 16]}) as api:
            setup.prepare_embedding()
            run.assert_not_called()
            self.assertEqual(api.call_args.args[0], '/api/embed')

    def test_embedding_invalid_vector_fails(self):
        with patch.object(setup, 'model_ready', return_value=True), \
                patch.object(setup, 'api', return_value={'embeddings': [[0.] * 16]}):
            with self.assertRaises(ValueError):
                setup.prepare_embedding()

    def test_ready_speaker_model_skips_installation(self):
        with patch('sonalore.open_speakers.ready', return_value=True), \
                patch('sonalore.open_speakers.prepare') as prepare:
            setup.prepare_speakers()
            prepare.assert_not_called()

    def test_cloud_models_rejected(self):
        with patch.object(setup, 'ensure_ollama') as ensure:
            with self.assertRaises(ValueError):
                setup.prepare_llm('example:cloud')
            ensure.assert_not_called()


if __name__ == '__main__':
    unittest.main()
