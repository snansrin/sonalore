"""Local runtime checks and recoverable analysis failures."""
import sys


class CUDAUnavailable(RuntimeError):
    pass


def cuda_problem(message):
    """Only identify errors with a GPU-specific signal, not generic failures."""
    text = str(message).casefold()
    return any(s in text for s in ('cuda', 'cublas', 'cudnn', 'cudart', 'cufft', 'nvidia driver', 'gpu out of memory', 'gpu memory', 'float16 compute type'))


def check_windows_cuda_libraries():
    """Check the DLLs required by current CUDA 12 / cuDNN 9 builds."""
    if sys.platform != "win32": return
    import ctypes
    for name in ("cublasLt64_12.dll", "cublas64_12.dll", "cudnn64_9.dll"):
        try:
            # Search trusted system/application directories and configured PATH,
            # not the current working directory (which may contain user data).
            ctypes.WinDLL(name, winmode=0x1000)
        except OSError:
            # Native CTranslate2 may use PATH; try only explicit absolute PATH entries.
            import os
            from pathlib import Path
            for folder in os.environ.get("PATH", "").split(os.pathsep):
                path = Path(folder.strip('"'))
                if not path.is_absolute(): continue
                candidate = path / name
                if not candidate.is_file(): continue
                try:
                    ctypes.WinDLL(str(candidate), winmode=0x1000 | 0x100)
                    break
                except OSError:
                    continue
            else:
                raise CUDAUnavailable(f"NVIDIA kütüphanesi yüklenemedi: {name}. CPU modu kullanılabilir.") from None


def check_cuda(compute_type):
    """A device/compute check, not a guarantee of successful model inference."""
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() < 1:
            raise CUDAUnavailable('CUDA destekli NVIDIA cihazı bulunamadı.')
        check_windows_cuda_libraries()
        if compute_type != 'default' and compute_type != 'auto' and compute_type not in ctranslate2.get_supported_compute_types('cuda'):
            raise CUDAUnavailable(f'CUDA cihazı {compute_type} hesaplama türünü desteklemiyor.')
    except CUDAUnavailable:
        raise
    except Exception as exc:
        raise CUDAUnavailable(f'CUDA çalışma ortamı hazır değil: {exc}') from exc


def cpu_retry(args):
    """Return a copy of an analysis command with only device/compute changed."""
    result = list(args)
    if len(result) < 5 or result[1:5] != ['-u', '-m', 'sonalore', 'run']:
        return None
    try:
        device = result.index('--device') + 1
        compute = result.index('--compute-type') + 1
        if result[device] != 'cuda':
            return None
        result[device], result[compute] = 'cpu', 'int8'
        return result
    except (ValueError, IndexError):
        return None


def native_crash(code):
    return (code & 0xffffffff) in {0xc0000005, 0xc000001d, 0xc0000135, 0xc0000142, 0xc0000409}


def failure_details(lines, code):
    errors = [s.strip() for s in lines if s.startswith(('HATA', 'CUDA:'))]
    if not errors:
        errors = [s.strip() for s in lines if s.strip()][-4:]
    return ('\n'.join(errors[-3:]) or f'Alt işlem çıkış kodu: {code}')[:1500]
