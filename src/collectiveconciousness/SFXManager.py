import os
import random
import pygame
from typing import Dict, Optional, List, Any

from .Database.Database import setup_database, seed_domain, read_db

# ==============================================================================
# PATHS & GLOBAL DECODED PCM SOUND CACHE
# ==============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "Assets")
ASSETS_SFX_DIR = os.path.join(ASSETS_DIR, "SFX")

# Global Cache untuk menyimpan hasil decode OGG/WAV -> PCM Sound di RAM
_SFX_SOUND_CACHE: Dict[str, pygame.mixer.Sound] = {}


def _resolve_sfx_path(raw_url: str) -> str:
    """
    Menyelesaikan path SFX relatif terhadap `Assets/SFX/` (misal 'UIClick.ogg')
    sekaligus mendukung format lama ('SFX/UIClick.ogg') maupun path penuh.
    """
    normalized = raw_url.strip().replace("\\", "/").lstrip("/")

    if normalized.startswith("Assets/SFX/"):
        normalized = normalized[len("Assets/SFX/"):]
    elif normalized.startswith("SFX/"):
        normalized = normalized[len("SFX/"):]

    # Prioritas 1: Relatif di dalam src/collectiveconciousness/Assets/SFX/
    sfx_candidate = os.path.join(ASSETS_SFX_DIR, *normalized.split("/"))
    if os.path.isfile(sfx_candidate):
        return sfx_candidate

    # Prioritas 2: Relatif di dalam src/collectiveconciousness/Assets/
    asset_candidate = os.path.join(ASSETS_DIR, *normalized.split("/"))
    if os.path.isfile(asset_candidate):
        return asset_candidate

    # Prioritas 3: Path absolut / langsung
    if os.path.isfile(raw_url):
        return os.path.abspath(raw_url)

    return sfx_candidate


class SFXManager:
    """
    Manager SFX Pygame-CE:
    - Auto-sync `Assets/SFX/index.json` ke tabel SQLite `SFX` saat launch jika ada perubahan.
    - Lookup O(1) lewat canonical key (`UI.Click`), gabungan (`UIClick`), maupun short key (`Click`).
    - Pre-decoded PCM `pygame.mixer.Sound` RAM cache dengan volume tracking & anti-spam cooldown.
    """

    def __init__(
        self,
        default_volume: Optional[float] = None,
        preload: bool = True,
        auto_scan_fallback: bool = False,
    ):
        self.sounds: Dict[str, pygame.mixer.Sound] = {}
        self.config: Dict[str, str] = {}                         # canonical_name -> url
        self._sfx_records: Dict[str, Dict[str, Any]] = {}        # canonical_name -> full DB dict
        self._alias_to_canonical: Dict[str, str] = {}            # lowercase alias -> canonical_name
        self._by_category: Dict[str, List[str]] = {}             # category -> [canonical_name, ...]
        self._last_applied_vol: Dict[str, float] = {}            # canonical_name -> last float volume
        self._last_play_ticks: Dict[str, int] = {}               # canonical_name -> pygame.time.get_ticks()

        if not pygame.mixer.get_init():
            try:
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            except Exception as e:
                print(f"[SFXManager] Error init mixer: {e}")

        if pygame.mixer.get_init() and pygame.mixer.get_num_channels() < 16:
            pygame.mixer.set_num_channels(16)

        # Sinkronisasi index.json -> database.db on Launch (O(1) skip jika hash tidak berubah)
        setup_database()
        seed_domain("SFX", force=False)
        self.reload_index(auto_scan_fallback=auto_scan_fallback)

        # Ambil volume dari Settings (Sound.SFX) jika default_volume tidak diberikan eksplisit
        if default_volume is not None:
            self.volume = max(0.0, min(1.0, float(default_volume)))
        else:
            saved_sfx_vol = read_db("Settings", sub_domain="Sound", key="SFX")
            if isinstance(saved_sfx_vol, (int, float)):
                self.volume = max(0.0, min(1.0, float(saved_sfx_vol) / 100.0))
            else:
                self.volume = 1.0

        if preload:
            self._load_sfx()

    def reload_index(self, force_db_sync: bool = False, auto_scan_fallback: bool = False):
        """Memuat ulang daftar SFX dari Database RAM Cache ke indeks O(1) SFXManager."""
        if force_db_sync:
            seed_domain("SFX", force=True)

        rows = read_db("SFX")
        if not isinstance(rows, list):
            rows = []

        self.config.clear()
        self._sfx_records.clear()
        self._alias_to_canonical.clear()
        self._by_category.clear()

        for row in rows:
            canon = str(row.get("name") or "").strip()
            sub = str(row.get("sub_domain") or "").strip()
            k_name = str(row.get("key_name") or "").strip()
            url = str(row.get("url") or row.get("Url") or "").strip()

            if not canon or not url:
                continue

            self.config[canon] = url
            self._sfx_records[canon] = row
            self._by_category.setdefault(sub, []).append(canon)

            candidates = [
                canon,
                f"{sub}/{k_name}" if sub and k_name else "",
                f"{sub}{k_name}" if sub and k_name else "",
                k_name,
            ]
            for alias in candidates:
                if alias:
                    self._alias_to_canonical.setdefault(alias.lower(), canon)

        if auto_scan_fallback:
            self._discover_unindexed_sfx()

    def _discover_unindexed_sfx(self):
        """Opsional: memindai file .ogg/.wav yang belum tercatat di Assets/SFX/index.json."""
        if not os.path.isdir(ASSETS_SFX_DIR):
            return

        for root, _, files in os.walk(ASSETS_SFX_DIR):
            for fname in files:
                if fname.lower().endswith((".ogg", ".wav")):
                    stem = os.path.splitext(fname)[0]
                    if stem.lower() not in self._alias_to_canonical:
                        rel_from_sfx = os.path.relpath(os.path.join(root, fname), ASSETS_SFX_DIR).replace("\\", "/")
                        canon = f"Misc.{stem}"
                        self.config[canon] = rel_from_sfx
                        self._sfx_records[canon] = {
                            "sub_domain": "Misc",
                            "key_name": stem,
                            "name": canon,
                            "url": rel_from_sfx,
                        }
                        self._alias_to_canonical[canon.lower()] = canon
                        self._alias_to_canonical[stem.lower()] = canon
                        self._by_category.setdefault("Misc", []).append(canon)

    def _get_or_decode_sound(self, url: str) -> Optional[pygame.mixer.Sound]:
        """Mengambil Sound PCM dari RAM cache atau men-decode file OGG/WAV sekali saja."""
        if not pygame.mixer.get_init():
            return None

        resolved = _resolve_sfx_path(url)
        if resolved in _SFX_SOUND_CACHE:
            return _SFX_SOUND_CACHE[resolved]

        if not os.path.isfile(resolved):
            print(f"[SFXManager] Warning: File SFX '{resolved}' tidak ditemukan.")
            return None

        try:
            sound = pygame.mixer.Sound(resolved)
            _SFX_SOUND_CACHE[resolved] = sound
            return sound
        except Exception as e:
            print(f"[SFXManager] Warning: Gagal memuat/decode SFX '{resolved}': {e}")
            return None

    def _load_sfx(self):
        for canon, url in self.config.items():
            sound = self._get_or_decode_sound(url)
            if sound is not None:
                self.sounds[canon] = sound

    def register_sfx(self, key: str, url: str, volume: float = 1.0):
        """Mendaftarkan SFX runtime ke RAM cache (cukup tulis 'NamaFile.ogg')."""
        canon = key if "." in key else f"Custom.{key}"
        self.config[canon] = url
        self._sfx_records[canon] = {"name": canon, "url": url, "Volume": volume}
        self._alias_to_canonical[canon.lower()] = canon
        self._alias_to_canonical[key.lower()] = canon

        sound = self._get_or_decode_sound(url)
        if sound is not None:
            self.sounds[canon] = sound

    def clear_cache(self):
        """Membersihkan cache decoded OGG Sound di RAM."""
        _SFX_SOUND_CACHE.clear()
        self.sounds.clear()
        self._last_applied_vol.clear()
        self._last_play_ticks.clear()

    def play(self, key: str, volume_scale: float = 1.0, cooldown_ms: int = 0) -> bool:
        """
        Memutar SFX dari RAM cache secara instan tanpa overhead decode OGG.
        Mendukung key seperti 'UI.Click', 'UIClick', maupun 'Click'.
        """
        if not key or not pygame.mixer.get_init():
            return False

        canon = self._alias_to_canonical.get(key.strip().lower())
        if not canon:
            return False

        if cooldown_ms > 0:
            now = pygame.time.get_ticks()
            last_t = self._last_play_ticks.get(canon, -cooldown_ms - 1)
            if (now - last_t) < cooldown_ms:
                return False
            self._last_play_ticks[canon] = now

        sound = self.sounds.get(canon)
        if sound is None and canon in self.config:
            sound = self._get_or_decode_sound(self.config[canon])
            if sound is not None:
                self.sounds[canon] = sound

        if sound is None:
            return False

        record = self._sfx_records.get(canon, {})
        base_item_vol = float(record.get("Volume", 1.0)) if isinstance(record.get("Volume"), (int, float)) else 1.0
        target_vol = round(max(0.0, min(1.0, self.volume * base_item_vol * float(volume_scale))), 3)

        if self._last_applied_vol.get(canon) != target_vol:
            sound.set_volume(target_vol)
            self._last_applied_vol[canon] = target_vol

        sound.play()
        return True

    def play_random(self, category: str, volume_scale: float = 1.0, cooldown_ms: int = 0) -> bool:
        """Memutar satu SFX secara acak dari kategori tertentu (misal 'Combat' atau 'UI')."""
        canons = self._by_category.get(category, [])
        if not canons:
            return False
        return self.play(random.choice(canons), volume_scale=volume_scale, cooldown_ms=cooldown_ms)

    def set_volume(self, volume: float):
        self.volume = max(0.0, min(1.0, float(volume)))
        self._last_applied_vol.clear()


_SHARED_SFX_MANAGER: Optional[SFXManager] = None


def get_sfx_manager() -> SFXManager:
    """Mengembalikan instance global SFXManager."""
    global _SHARED_SFX_MANAGER
    if _SHARED_SFX_MANAGER is None:
        _SHARED_SFX_MANAGER = SFXManager()
    return _SHARED_SFX_MANAGER