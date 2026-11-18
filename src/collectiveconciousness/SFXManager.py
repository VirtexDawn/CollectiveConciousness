import os
import pygame
from typing import Dict, Optional

# ==============================================================================
# CONFIGURATIONS & GLOBAL OGG SOUND CACHE
# ==============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "Assets")
ASSETS_SFX_DIR = os.path.join(ASSETS_DIR, "SFX")

# Global Singleton Cache untuk menyimpan hasil decode OGG -> PCM Sound di RAM
_SFX_SOUND_CACHE: Dict[str, pygame.mixer.Sound] = {}


def _resolve_sfx_path(raw_path: str) -> str:
    """Menggabungkan base folder Assets/ dengan path relatif 'SFX/...'."""
    normalized = raw_path.replace("\\", "/").lstrip("/")

    # Prioritas 1: Path relatif langsung dari folder Assets/ (contoh: "SFX/UIClick.ogg")
    asset_candidate = os.path.join(ASSETS_DIR, *normalized.split("/"))
    if os.path.exists(asset_candidate):
        return asset_candidate

    # Prioritas 2: Fallback jika diberikan path penuh (misal hasil auto-discovery)
    if os.path.exists(raw_path):
        return os.path.abspath(raw_path)

    return asset_candidate


class SFXManager:
    """Manager SFX Pygame-CE dengan Global Decoded OGG RAM Cache & Auto-Discovery."""

    SFX_CONFIG: Dict[str, str] = {
        "UIClick": "SFX/UIClick.ogg",
    }

    def __init__(
        self,
        default_volume: float = 1.0,
        config: Optional[Dict[str, str]] = None,
        auto_scan: bool = True
    ):
        self.volume = default_volume
        self.config = dict(config or self.SFX_CONFIG)
        self.sounds: Dict[str, pygame.mixer.Sound] = {}

        if not pygame.mixer.get_init():
            try:
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            except Exception as e:
                print(f"[SFXManager] Error init mixer: {e}")

        if auto_scan:
            self._discover_sfx_files()

        self._load_sfx()

    def _discover_sfx_files(self):
        """Memindai otomatis seluruh file .ogg/.wav di Assets/SFX agar modular."""
        if not os.path.isdir(ASSETS_SFX_DIR):
            return

        for root, _, files in os.walk(ASSETS_SFX_DIR):
            for fname in files:
                if fname.lower().endswith((".ogg", ".wav")):
                    key_name = os.path.splitext(fname)[0]
                    if key_name not in self.config:
                        rel_from_assets = os.path.relpath(os.path.join(root, fname), ASSETS_DIR)
                        self.config[key_name] = rel_from_assets.replace("\\", "/")

    def _get_or_decode_sound(self, path: str) -> Optional[pygame.mixer.Sound]:
        """Mengambil Sound PCM dari RAM cache atau men-decode file OGG sekali saja."""
        resolved = _resolve_sfx_path(path)
        if resolved in _SFX_SOUND_CACHE:
            return _SFX_SOUND_CACHE[resolved]

        try:
            sound = pygame.mixer.Sound(resolved)
            _SFX_SOUND_CACHE[resolved] = sound
            return sound
        except Exception as e:
            print(f"[SFXManager] Warning: Gagal memuat/decode file OGG '{resolved}': {e}")
            return None

    def _load_sfx(self):
        for key, path in self.config.items():
            sound = self._get_or_decode_sound(path)
            if sound is not None:
                self.sounds[key] = sound

    def register_sfx(self, key: str, path: str):
        """Mendaftarkan dan langsung men-cache SFX baru ke RAM (cukup tulis 'SFX/NamaFile.ogg')."""
        self.config[key] = path
        sound = self._get_or_decode_sound(path)
        if sound is not None:
            self.sounds[key] = sound

    def clear_cache(self):
        """Membersihkan cache decoded OGG Sound di RAM."""
        _SFX_SOUND_CACHE.clear()
        self.sounds.clear()

    def play(self, key: str, volume_scale: float = 1.0):
        """Memutar SFX dari RAM cache tanpa overhead decode OGG."""
        sound = self.sounds.get(key)
        if sound is None and key in self.config:
            sound = self._get_or_decode_sound(self.config[key])
            if sound is not None:
                self.sounds[key] = sound

        if sound is not None:
            sound.set_volume(max(0.0, min(1.0, self.volume * volume_scale)))
            sound.play()

    def set_volume(self, volume: float):
        self.volume = max(0.0, min(1.0, volume))