import os
import subprocess
import sys
import time
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from sonalore.runtime import check_cuda, CUDAUnavailable, cuda_problem, cpu_retry, native_crash, failure_details
from sonalore.desktop import command
from scripts.windows_start import console_python, launch_command


class RuntimeTests(unittest.TestCase):
    def test_shortcut_refresh_on_first_launch_after_icon_change(self):
        from sonalore import ui_theme
        with (patch.object(ui_theme.sys, 'platform', 'win32'),
              patch.dict(os.environ, {'SONALORE_SHORTCUT_ICON': 'SonaLore-quill-v3.ico'}),
              patch.object(ui_theme.subprocess, 'Popen') as popen):
            ui_theme.refresh_windows_shortcut()
            self.assertEqual(popen.call_args.args[0][-1], '--shortcut-only')
            with patch.dict(os.environ, {'SONALORE_SHORTCUT_ICON': ui_theme.APP_ICON.name}):
                popen.reset_mock()
                ui_theme.refresh_windows_shortcut()
                popen.assert_not_called()

    def test_cuda_preflight(self):
        fake = SimpleNamespace(get_cuda_device_count=lambda: 0)
        with patch.dict(sys.modules, {'ctranslate2': fake}):
            with self.assertRaises(CUDAUnavailable): check_cuda('float16')
        fake = SimpleNamespace(get_cuda_device_count=lambda: 1, get_supported_compute_types=lambda _: {'float32', 'float16'})
        with patch.dict(sys.modules, {'ctranslate2': fake}), patch('sonalore.runtime.check_windows_cuda_libraries'):
            check_cuda('float16')
            with self.assertRaises(CUDAUnavailable): check_cuda('int8')
        self.assertTrue(cuda_problem('Library cublas64_12.dll is not found'))
        self.assertFalse(cuda_problem('Model file not found'))
        self.assertTrue(native_crash(-1073741819))
        self.assertFalse(native_crash(1))

    def test_windows_dll_failure_blocks_cuda(self):
        from sonalore.runtime import check_windows_cuda_libraries
        fake = SimpleNamespace(get_cuda_device_count=lambda: 1, get_supported_compute_types=lambda _: {'float16'})
        with patch('sonalore.runtime.sys.platform','win32'), patch.dict(os.environ,{'PATH':''}), patch('ctypes.WinDLL',side_effect=OSError('missing'),create=True):
            with self.assertRaisesRegex(CUDAUnavailable,'cublasLt64_12.dll'):
                check_windows_cuda_libraries()
            with patch.dict(sys.modules,{'ctranslate2':fake}):
                with self.assertRaises(CUDAUnavailable): check_cuda('float16')
        with patch('sonalore.runtime.sys.platform','win32'), patch('ctypes.WinDLL',create=True) as dll:
            check_windows_cuda_libraries()
            self.assertEqual([x.args[0] for x in dll.call_args_list],['cublasLt64_12.dll','cublas64_12.dll','cudnn64_9.dll'])

    def test_retry_preserves_settings(self):
        args = command([Path('kayıt #1 (1).m4a')], 'large-v3-turbo', 'tr', 'cuda', 'qwen2.5:3b', True, True, False, 'precision', 'Atlas')
        retry = cpu_retry(args)
        self.assertEqual(retry, command([Path('kayıt #1 (1).m4a')], 'large-v3-turbo', 'tr', 'cpu', 'qwen2.5:3b', True, True, False, 'precision', 'Atlas'))
        self.assertIsNone(cpu_retry(retry))
        self.assertEqual(args[args.index('--device')+1], 'cuda')
        self.assertIn('DLL', failure_details(['HATA DLL\n','noise'], 1))
        self.assertIn('1', failure_details([], 1))

    def test_windowed_command(self):
        p = Path('some folder') / 'pythonw.exe'
        self.assertEqual(console_python(p), p.with_name('python.exe'))
        self.assertEqual(launch_command(Path('repo path'), p), [str(p.with_name('python.exe')), '-u', str(Path('repo path/scripts/launch.py')), 'desktop'])

    def test_startup_exits_after_ready(self):
        from scripts import windows_start
        with tempfile.TemporaryDirectory() as d:
            home = Path(d); release = home/'release'
            code = 'import pathlib, sys, time; print("@desktop-ready", flush=True); p=pathlib.Path(sys.argv[1]); end=time.monotonic()+10\nwhile not p.exists() and time.monotonic()<end: time.sleep(.02)'
            real_popen = subprocess.Popen
            children = []
            def start(*args, **kwargs):
                proc = real_popen(*args, **kwargs); children.append(proc); return proc
            try:
                with patch('sonalore.privacy.private_home', return_value=home), patch.object(windows_start, 'launch_command', return_value=[sys.executable, '-u', '-c', code, str(release)]), patch.object(windows_start.subprocess, 'Popen', side_effect=start), patch('tkinter.Tk', side_effect=AssertionError('Startup must not create a window')):
                    self.assertEqual(windows_start.main(), 0)
                self.assertEqual(len(children), 1)
                self.assertIsNone(children[0].poll(), 'Silent bootstrap must exit before desktop child')
                self.assertIn('@desktop-ready', next((home/'logs').glob('startup-*.log')).read_text(encoding='utf-8'))
            finally:
                release.touch()
                for proc in children:
                    try: proc.wait(timeout=5)
                    except subprocess.TimeoutExpired: proc.kill(); proc.wait()

    def test_startup_failure_without_window(self):
        from scripts import windows_start
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            with patch('sonalore.privacy.private_home', return_value=home), patch.object(windows_start, 'launch_command', return_value=[sys.executable, '-u', '-c', 'import sys; print("startup error"); sys.exit(2)']), patch.object(windows_start, 'show_error') as error, patch('tkinter.Tk', side_effect=AssertionError('Startup must not create a window')):
                self.assertEqual(windows_start.main(), 2)
                error.assert_called_once()
                self.assertIn('startup error', error.call_args.args[0])

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_player_shutdown(self):
        from sonalore.desktop import Studio
        proc = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'])
        app = SimpleNamespace(player=proc)
        try:
            Studio.stop_player(app)
            self.assertIsNone(app.player)
            self.assertIsNotNone(proc.poll())
        finally:
            if proc.poll() is None: proc.kill(); proc.wait()

    @unittest.skipUnless(os.name == 'nt', 'Windows shortcut only')
    def test_windows_shortcut(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d)
            subprocess.run(['cscript.exe', '//nologo', str(root/'SonaLore.vbs'), '--shortcut-only', str(dest)], check=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
            link = dest/'SonaLore Studio.lnk'
            self.assertTrue(link.is_file())
            env = dict(os.environ, SONALORE_TEST_LINK=str(link))
            r = subprocess.run(['powershell.exe', '-NoProfile', '-Command', '$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:SONALORE_TEST_LINK); $s.TargetPath; $s.Arguments; $s.IconLocation'], env=env, capture_output=True, text=True, errors='replace', timeout=20, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertIn('wscript.exe', r.stdout.lower())
            self.assertIn('SonaLore.vbs', r.stdout)
            self.assertIn('SonaLore-quill-v5.ico', r.stdout)

    @unittest.skipUnless(os.environ.get('DISPLAY') or os.name == 'nt', 'desktop display needed')
    def test_gui_failure_and_retry(self):
        from sonalore.desktop import Studio
        from sonalore.ui_theme import create_root
        with tempfile.TemporaryDirectory() as d:
            home = Path(d); root = create_root()
            try:
                app = Studio(root, home); root.update()
                args = command([home/'record.wav'], 'small', 'tr', 'cuda')
                app.job_args, app.job_cwd, app.kind = args, home, 'analysis'
                app.job_lines, app.gpu_failed = ['HATA CUDA DLL missing', 'CUDA: GPU error'], True
                with patch('sonalore.desktop.messagebox.askyesno', return_value=True), patch.object(app, 'spawn') as spawn:
                    app.show_failure(1)
                    spawn.assert_called_once_with(cpu_retry(args), home, 'analysis')
                    self.assertEqual(app.device.get(), 'cpu')
                app.gpu_failed = False; app.job_lines = ['HATA model missing']
                with patch('sonalore.desktop.messagebox.showerror') as error, patch.object(app,'spawn') as spawn:
                    app.show_failure(1); error.assert_called_once(); spawn.assert_not_called()
                with patch('sonalore.desktop.messagebox.showerror') as error:
                    app.spawn([sys.executable, '-c', 'import sys; print("HATA test failure"); sys.exit(1)'], home, 'analysis')
                    deadline = time.monotonic()+15
                    while app.job and time.monotonic()<deadline:
                        root.update(); time.sleep(.02)
                    self.assertIsNone(app.job); error.assert_called_once()
                    self.assertIn('test failure', app.status.get())
                    self.assertEqual(app.tabs.index('current'), 3)
            finally: root.destroy()
