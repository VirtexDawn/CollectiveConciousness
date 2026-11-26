import os
import sys
from pathlib import Path

# Daftarkan direktori Soloud agar soloud_x64.dll selalu ditemukan oleh ctypes
_SOLOUD_DIR = Path(__file__).resolve().parent / "Soloud"

if _SOLOUD_DIR.is_dir():
    _soloud_dir_str = str(_SOLOUD_DIR)
    if _soloud_dir_str not in os.environ.get("PATH", ""):
        os.environ["PATH"] = _soloud_dir_str + os.pathsep + os.environ.get("PATH", "")
    if sys.platform == "win32" and hasattr(os, "add_dll_directory"):
        os.add_dll_directory(_soloud_dir_str)

# Ekspor modul dan seluruh kelas wrapper OOP dari soloud.py
from .Soloud import soloud
from .Soloud.soloud import (
    BassboostFilter,
    BiquadResonantFilter,
    Bus,
    DCRemovalFilter,
    EchoFilter,
    FFTFilter,
    FlangerFilter,
    FreeverbFilter,
    LofiFilter,
    Monotone,
    Noise,
    Openmpt,
    Queue,
    RobotizeFilter,
    Sfxr,
    Soloud,
    Speech,
    TedSid,
    Vic,
    Vizsn,
    Wav,
    WaveShaperFilter,
    WavStream,
)

__all__ = [
    "soloud",
    "Soloud",
    "BassboostFilter",
    "BiquadResonantFilter",
    "Bus",
    "DCRemovalFilter",
    "EchoFilter",
    "FFTFilter",
    "FlangerFilter",
    "FreeverbFilter",
    "LofiFilter",
    "Monotone",
    "Noise",
    "Openmpt",
    "Queue",
    "RobotizeFilter",
    "Sfxr",
    "Speech",
    "TedSid",
    "Vic",
    "Vizsn",
    "Wav",
    "WaveShaperFilter",
    "WavStream",
]