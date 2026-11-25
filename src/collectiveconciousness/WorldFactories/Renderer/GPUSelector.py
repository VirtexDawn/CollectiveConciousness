from __future__ import annotations

import ctypes
import os
import platform
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

try:
    import moderngl  # type: ignore
except ImportError:
    moderngl = None


@dataclass
class GPUDeviceInfo:
    renderer: str
    vendor: str
    version: str
    backend: str
    device_index: Optional[int]
    is_dgpu: bool
    is_igpu: bool
    is_software: bool
    score: int


_SOFTWARE_KEYWORDS = (
    "llvmpipe",
    "softpipe",
    "swrast",
    "swiftshader",
    "microsoft basic render",
    "gdi generic",
    "mesa offscreen",
)

_NVIDIA_DGPU_KEYWORDS = (
    "nvidia",
    "geforce",
    "rtx",
    "gtx",
    "quadro",
    "tesla",
    "titan",
    "nvs",
    "mx1",
    "mx2",
    "mx3",
    "mx4",
    "mx5",
)

_AMD_DGPU_KEYWORDS = (
    "radeon rx",
    "radeon pro",
    "firepro",
    "radeon r9",
    "radeon r7",
    "radeon vii",
    "navi",
)

_INTEL_IGPU_KEYWORDS = (
    "uhd graphics",
    "hd graphics",
    "iris",
    "intel(r) graphics",
    "skylake",
    "kaby lake",
    "coffee lake",
    "comet lake",
    "ice lake",
    "tiger lake",
    "alder lake",
    "raptor lake",
    "meteor lake",
    "lunar lake",
)

_AMD_IGPU_KEYWORDS = (
    "vega 3",
    "vega 6",
    "vega 7",
    "vega 8",
    "vega 10",
    "vega 11",
    "radeon 610m",
    "radeon 660m",
    "radeon 680m",
    "radeon 740m",
    "radeon 760m",
    "radeon 780m",
    "radeon 880m",
    "radeon 890m",
    "cezanne",
    "renoir",
    "rembrandt",
    "phoenix",
    "hawk point",
    "strix",
)


def classify_gpu_renderer(renderer: str, vendor: str = "") -> Tuple[bool, bool, bool, int]:
    """Mengembalikan (is_dgpu, is_igpu, is_software, score)."""
    text = f"{renderer} {vendor}".lower().strip()

    if any(k in text for k in _SOFTWARE_KEYWORDS):
        return (False, False, True, -100)

    # Intel Arc adalah dGPU, sedangkan Intel UHD/Iris adalah iGPU
    if "intel" in text and re.search(r"\barc\b", text):
        return (True, False, False, 110)

    if any(k in text for k in _NVIDIA_DGPU_KEYWORDS):
        return (True, False, False, 125)

    if any(k in text for k in _AMD_DGPU_KEYWORDS) or re.search(r"radeon\s+(tm\s+)?[5678]\d{3}m?\b", text):
        return (True, False, False, 115)

    if any(k in text for k in _INTEL_IGPU_KEYWORDS) or ("intel" in text and "arc" not in text):
        return (False, True, False, 15)

    if any(k in text for k in _AMD_IGPU_KEYWORDS) or "radeon(tm) graphics" in text or "amd radeon graphics" in text:
        return (False, True, False, 18)

    if "apple m" in text:
        return (False, True, False, 40)

    # GPU hardware tidak dikenal
    return (False, False, False, 30)


def apply_dgpu_driver_hints() -> None:
    """Mengaktifkan environment variable & library hint sebelum konteks OpenGL dibuat."""
    sys_name = platform.system()

    if sys_name == "Windows":
        # Meminta Windows Hybrid Graphics mengarahkan proses ke High-Performance GPU
        os.environ.setdefault("SHIM_MCCOMPAT", "0x800000001")
        for dll_name in ("nvapi64.dll", "nvapi.dll", "vcamp140.dll", "vcamp110.dll", "atiadlxx.dll"):
            try:
                ctypes.WinDLL(dll_name)
            except Exception:
                pass

    elif sys_name == "Linux":
        os.environ.setdefault("__NV_PRIME_RENDER_OFFLOAD", "1")
        os.environ.setdefault("__GLX_VENDOR_LIBRARY_NAME", "nvidia")
        os.environ.setdefault("DRI_PRIME", "1")


def detect_system_has_dgpu() -> Tuple[bool, List[str]]:
    """Mendeteksi apakah perangkat keras sistem memiliki dGPU terpasang."""
    detected_names: List[str] = []
    has_dgpu = False
    sys_name = platform.system()

    if sys_name == "Windows":
        try:
            import winreg  # type: ignore

            class_guid = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, class_guid) as root_key:
                for idx in range(16):
                    try:
                        sub_name = winreg.EnumKey(root_key, idx)
                    except OSError:
                        break
                    if not sub_name.isdigit():
                        continue
                    try:
                        with winreg.OpenKey(root_key, sub_name) as dev_key:
                            desc, _ = winreg.QueryValueEx(dev_key, "DriverDesc")
                            desc_str = str(desc).strip()
                            if desc_str:
                                detected_names.append(desc_str)
                                is_d, _, _, _ = classify_gpu_renderer(desc_str)
                                if is_d:
                                    has_dgpu = True
                    except OSError:
                        continue
        except Exception:
            pass

    elif sys_name == "Linux":
        try:
            proc = subprocess.run(
                ["lspci", "-nn"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            for line in proc.stdout.splitlines():
                if any(tag in line for tag in ("VGA compatible controller", "3D controller", "Display controller")):
                    detected_names.append(line.strip())
                    is_d, _, _, _ = classify_gpu_renderer(line)
                    if is_d:
                        has_dgpu = True
        except Exception:
            pass

    if not has_dgpu:
        try:
            proc = subprocess.run(
                ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                capture_output=True,
                text=True,
                timeout=1.5,
                check=False,
            )
            for line in proc.stdout.splitlines():
                gpu_name = line.strip()
                if gpu_name:
                    detected_names.append(gpu_name)
                    has_dgpu = True
        except Exception:
            pass

    return has_dgpu, detected_names


def register_windows_high_perf_preference() -> bool:
    """Mendaftarkan python.exe ke Windows Graphics Settings (GpuPreference=2 -> dGPU)."""
    if platform.system() != "Windows":
        return False
    try:
        import winreg  # type: ignore

        exe_path = os.path.abspath(sys.executable)
        reg_path = r"Software\Microsoft\DirectX\UserGpuPreferences"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, reg_path) as key:
            try:
                cur_val, _ = winreg.QueryValueEx(key, exe_path)
            except FileNotFoundError:
                cur_val = ""
            if "GpuPreference=2;" in str(cur_val):
                return False
            winreg.SetValueEx(key, exe_path, 0, winreg.REG_SZ, "GpuPreference=2;")
            return True
    except Exception:
        return False


def _try_create_mgl_context(
    backend: Optional[str] = None,
    device_index: Optional[int] = None,
) -> Tuple[Optional[Any], Optional[GPUDeviceInfo]]:
    if moderngl is None:
        return None, None

    ctx: Any = None
    try:
        kwargs = {"standalone": True}
        if backend is not None:
            kwargs["backend"] = backend
        if device_index is not None:
            kwargs["device_index"] = device_index

        if hasattr(moderngl, "create_context"):
            ctx = moderngl.create_context(**kwargs)
        else:
            ctx = moderngl.create_standalone_context()

        info_dict = getattr(ctx, "info", {}) or {}
        renderer = str(info_dict.get("GL_RENDERER", "Unknown Renderer"))
        vendor = str(info_dict.get("GL_VENDOR", "Unknown Vendor"))
        version = str(info_dict.get("GL_VERSION", "Unknown Version"))

        is_dgpu, is_igpu, is_sw, score = classify_gpu_renderer(renderer, vendor)
        dev_info = GPUDeviceInfo(
            renderer=renderer,
            vendor=vendor,
            version=version,
            backend=backend or "default",
            device_index=device_index,
            is_dgpu=is_dgpu,
            is_igpu=is_igpu,
            is_software=is_sw,
            score=score,
        )
        return ctx, dev_info
    except Exception:
        if ctx is not None:
            try:
                ctx.release()
            except Exception:
                pass
        return None, None


def create_dgpu_moderngl_context(
    prefer_dgpu: bool = True,
    strict_no_igpu_if_dgpu_present: bool = False,
) -> Tuple[Optional[Any], Optional[GPUDeviceInfo]]:
    """
    Membuat konteks ModernGL standalone dengan prioritas dGPU.
    - Jika dGPU terdeteksi & berhasil dibuat, konteks iGPU akan dilepas dan tidak dipakai.
    - Jika sistem hanya memiliki iGPU (tidak ada dGPU), iGPU tetap dipakai secara normal.
    """
    if moderngl is None:
        return None, None

    if prefer_dgpu:
        apply_dgpu_driver_hints()

    system_has_dgpu, system_gpus = detect_system_has_dgpu()
    candidates: List[Tuple[Any, GPUDeviceInfo]] = []

    # 1. Coba backend default OS terlebih dahulu
    default_ctx, default_info = _try_create_mgl_context(backend=None, device_index=None)
    if default_ctx is not None and default_info is not None:
        if default_info.is_dgpu or not prefer_dgpu:
            return default_ctx, default_info
        candidates.append((default_ctx, default_info))

    # 2. Jika default masih iGPU / software padahal dGPU ada (atau sedang probing), cek backend EGL multi-device
    if prefer_dgpu and (system_has_dgpu or not candidates):
        for dev_idx in range(8):
            egl_ctx, egl_info = _try_create_mgl_context(backend="egl", device_index=dev_idx)
            if egl_ctx is None or egl_info is None:
                if dev_idx > 1 and not candidates:
                    break
                continue
            if egl_info.is_dgpu:
                for old_ctx, _ in candidates:
                    try:
                        old_ctx.release()
                    except Exception:
                        pass
                return egl_ctx, egl_info
            candidates.append((egl_ctx, egl_info))

    if not candidates:
        return None, None

    # Pilih kandidat dengan skor tertinggi, lalu lepas sisanya
    candidates.sort(key=lambda item: item[1].score, reverse=True)
    best_ctx, best_info = candidates[0]
    for extra_ctx, _ in candidates[1:]:
        try:
            extra_ctx.release()
        except Exception:
            pass

    # 3. Jika dGPU terdeteksi di sistem tetapi WGL Windows mengunci python.exe ke iGPU:
    if prefer_dgpu and system_has_dgpu and best_info.is_igpu:
        reg_updated = register_windows_high_perf_preference()
        print(
            f"[GLPipeline] dGPU terdeteksi ({', '.join(system_gpus)}), tetapi driver WGL masih memakai iGPU ({best_info.renderer})."
        )
        if reg_updated:
            print(
                f"[GLPipeline] Preferensi High-Performance GPU telah didaftarkan untuk '{sys.executable}'. Restart aplikasi agar WGL beralih ke dGPU."
            )
        if strict_no_igpu_if_dgpu_present:
            try:
                best_ctx.release()
            except Exception:
                pass
            return None, best_info

    return best_ctx, best_info