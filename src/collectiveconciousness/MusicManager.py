import io
import os
import pygame
from typing import Optional, Dict

# ==============================================================================
# CONFIGURATIONS & AUDIO METRICS
# ==============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "Assets")

AUDIO_CONFIG = {
    "default_volume": 0.4,
    "fade_ms": 500,
    "preload_ogg": True,
    "tracks": {
        "Menu": "Music/NIC/Calm.ogg",
        "NIC_Fleece": "Music/NIC/FleeceSnowkbs.ogg",
        "NIC_Sadpad": "Music/NIC/Sadpad.ogg",
        "NIC_SnowDay": "Music/NIC/SnowDay.ogg",
        "DuskRetainer_1": "Music/Touhou/PandemicPlanet1.ogg",
        "DuskRetainer_2": "Music/Touhou/PandemicPlanet2.ogg",
        "Japanese1": "Music/JapaneseBeat/GameOverdrive.ogg",
        "Japanese2": "Music/JapaneseBeat/MidnightIncantation.ogg",
        "Japanese3": "Music/JapaneseBeat/OrchestraOfTheLastMarch.ogg",
        "Japanese4": "Music/JapaneseBeat/StormOfTheShogun.ogg",
        "Combat1": "Music/UM/UMEndingThemeTheSundayAfterTheStorm.ogg",
        "Novo": "Music/Distrokid/Novo.ogg"
    }
}

# Global RAM Cache untuk menyimpan raw bytes file OGG agar bebas disk I/O saat berganti track
_MUSIC_BYTES_CACHE: Dict[str, bytes] = {}


def _resolve_music_path(raw_path: str) -> str:
    """Menggabungkan base folder Assets/ dengan path relatif 'Music/...'."""
    normalized = raw_path.replace("\\", "/").lstrip("/")

    # Prioritas 1: Path relatif langsung dari folder Assets/ (contoh: "Music/NIC/Calm.ogg")
    asset_candidate = os.path.join(ASSETS_DIR, *normalized.split("/"))
    if os.path.exists(asset_candidate):
        return asset_candidate

    # Prioritas 2: Fallback jika diberikan path penuh atau format lama
    if os.path.exists(raw_path):
        return os.path.abspath(raw_path)

    return asset_candidate


class MusicManager:
    """Manager Musik Global Pygame-CE dengan OGG RAM Bytes Caching & Transisi Fade."""

    def __init__(
        self,
        default_volume: Optional[float] = None,
        config: Optional[Dict] = None,
        preload: Optional[bool] = None
    ):
        self.cfg = config or AUDIO_CONFIG
        self.volume = default_volume if default_volume is not None else self.cfg.get("default_volume", 0.4)
        self.current_key: Optional[str] = None
        self.tracks: Dict[str, str] = self.cfg.get("tracks", {})
        self._active_stream: Optional[io.BytesIO] = None

        if not pygame.mixer.get_init():
            try:
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            except Exception as e:
                print(f"[MusicManager] Error init mixer: {e}")

        should_preload = preload if preload is not None else self.cfg.get("preload_ogg", True)
        if should_preload:
            self.preload_tracks()

    def _get_cached_ogg_bytes(self, track_path: str) -> Optional[bytes]:
        """Mengambil bytes file OGG dari RAM cache atau membacanya sekali ke cache."""
        resolved = _resolve_music_path(track_path)
        if resolved in _MUSIC_BYTES_CACHE:
            return _MUSIC_BYTES_CACHE[resolved]

        try:
            with open(resolved, "rb") as f:
                data = f.read()
            _MUSIC_BYTES_CACHE[resolved] = data
            return data
        except Exception as e:
            print(f"[MusicManager] Warning: Gagal caching file OGG '{resolved}': {e}")
            return None

    def preload_tracks(self):
        """Memuat seluruh file musik OGG ke dalam RAM cache."""
        for _, track_path in self.tracks.items():
            self._get_cached_ogg_bytes(track_path)

    def clear_cache(self):
        """Membersihkan cache bytes OGG di RAM."""
        _MUSIC_BYTES_CACHE.clear()

    def play(self, key: str, loop: bool = True, fade_ms: Optional[int] = None):
        """Memutar musik dari RAM OGG Cache dengan transisi fade-in/fade-out otomatis."""
        if self.current_key == key and pygame.mixer.music.get_busy():
            return

        fade_time = fade_ms if fade_ms is not None else self.cfg.get("fade_ms", 500)

        if pygame.mixer.music.get_busy() and fade_time > 0:
            pygame.mixer.music.fadeout(fade_time)

        if key in self.tracks:
            track_path = self.tracks[key]
            try:
                ogg_bytes = self._get_cached_ogg_bytes(track_path)
                if ogg_bytes is not None:
                    stream = io.BytesIO(ogg_bytes)
                    try:
                        pygame.mixer.music.load(stream, namehint="ogg")
                    except TypeError:
                        pygame.mixer.music.load(stream)
                    # Simpan referensi stream agar tidak di-GC saat SDL_mixer masih streaming
                    self._active_stream = stream
                else:
                    pygame.mixer.music.load(_resolve_music_path(track_path))
                    self._active_stream = None

                pygame.mixer.music.set_volume(self.volume)

                if fade_time > 0:
                    pygame.mixer.music.play(loops=-1 if loop else 0, fade_ms=fade_time)
                else:
                    pygame.mixer.music.play(loops=-1 if loop else 0)

                self.current_key = key
            except Exception as e:
                print(f"[MusicManager] Warning: Gagal memuat/memutar file '{track_path}': {e}")
                self.current_key = None
        else:
            print(f"[MusicManager] Warning: Track Key '{key}' tidak ditemukan di AUDIO_CONFIG!")

    def stop(self, fade_ms: Optional[int] = None):
        """Menghentikan musik yang sedang berjalan dengan transisi fade-out."""
        fade_time = fade_ms if fade_ms is not None else self.cfg.get("fade_ms", 300)
        if pygame.mixer.music.get_busy():
            if fade_time > 0:
                pygame.mixer.music.fadeout(fade_time)
            else:
                pygame.mixer.music.stop()
        self.current_key = None

    def set_volume(self, volume: float):
        """Mengatur volume musik global (range 0.0 sampai 1.0)."""
        self.volume = max(0.0, min(1.0, volume))
        if pygame.mixer.get_init():
            pygame.mixer.music.set_volume(self.volume)