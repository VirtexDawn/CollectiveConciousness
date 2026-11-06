# SFXManager.py
import pygame

class SFXManager:
    SFX_CONFIG = {"UIClick": "src/collectiveconciousness/Sound/SFX/UIClick.ogg"}

    def __init__(self, default_volume: float = 1.0):
        self.volume = default_volume
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        self._load_sfx()

    def _load_sfx(self):
        for key, path in self.SFX_CONFIG.items():
            try:
                self.sounds[key] = pygame.mixer.Sound(path)
            except Exception as e:
                print(f"[SFXManager] Warning: Gagal memuat file '{path}': {e}")

    def play(self, key: str, volume_scale: float = 1.0):
        if key in self.sounds:
            sound = self.sounds[key]
            sound.set_volume(max(0.0, min(1.0, self.volume * volume_scale)))
            sound.play()

    def set_volume(self, volume: float):
        self.volume = max(0.0, min(1.0, volume))