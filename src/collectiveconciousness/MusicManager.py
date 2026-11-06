import pygame
from typing import Optional, Dict

# ==============================================================================
# CONFIGURATIONS & AUDIO METRICS
# ==============================================================================
AUDIO_CONFIG = {
    "default_volume": 0.4,
    "fade_ms": 500,  # Durasi transisi halus perpindahan lagu (milidetik)
    "tracks": {
        "Menu1": "src/collectiveconciousness/Sound/Music/Calm.flac",
        "Menu2": "src/collectiveconciousness/Sound/Music/Touhou/PandemicPlanet1.ogg",
        "Menu3": "src/collectiveconciousness/Sound/Music/Touhou/PandemicPlanet2.ogg",
        "Menu4": "src/collectiveconciousness/Sound/Music/JapaneseBeat/GameOverdrive.ogg",
        "Menu7": "src/collectiveconciousness/Sound/Music/JapaneseBeat/MidnightIncantation.ogg",
        "Menu5": "src/collectiveconciousness/Sound/Music/JapaneseBeat/OrchestraOfTheLastMarch.ogg",
        "Menu6": "src/collectiveconciousness/Sound/Music/JapaneseBeat/StormOfTheShogun.ogg",
        "Menu": "src/collectiveconciousness/Sound/Music/UM/UMEndingThemeTheSundayAfterTheStorm.ogg"
    }
}


class MusicManager:
    """Manager Musik Global Pygame-CE dengan Fitur Fade Transisi & Fallback Handling."""

    def __init__(self, default_volume: Optional[float] = None, config: Optional[Dict] = None):
        self.cfg = config or AUDIO_CONFIG
        self.volume = default_volume if default_volume is not None else self.cfg.get("default_volume", 0.4)
        self.current_key: Optional[str] = None
        self.tracks: Dict[str, str] = self.cfg.get("tracks", {})

        # Inisialisasi Mixer jika belum aktif
        if not pygame.mixer.get_init():
            try:
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            except Exception as e:
                print(f"[MusicManager] Error init mixer: {e}")

    def play(self, key: str, loop: bool = True, fade_ms: Optional[int] = None):
        """Memutar musik berdasarkan key dengan transisi fade-in/fade-out otomatis."""
        if self.current_key == key and pygame.mixer.music.get_busy():
            return

        fade_time = fade_ms if fade_ms is not None else self.cfg.get("fade_ms", 500)

        # Fadeout musik yang sedang berjalan sebelum memutar yang baru
        if pygame.mixer.music.get_busy() and fade_time > 0:
            pygame.mixer.music.fadeout(fade_time)

        if key in self.tracks:
            track_path = self.tracks[key]
            try:
                pygame.mixer.music.load(track_path)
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