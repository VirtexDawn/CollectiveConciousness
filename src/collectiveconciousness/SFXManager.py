from __future__ import annotations

import json
import os
import random
import time
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "Assets")
ASSETS_SFX_DIR = os.path.join(ASSETS_DIR, "SFX")

from .Database.Database import setup_database, seed_domain, read_db
from .MusicManager import get_soloud_engine, get_soloud_module


def _resolve_sfx_path(raw_url: str) -> str:
    """
    Menyelesaikan path SFX relatif terhadap `Assets/SFX/` (misal 'UIClick.ogg')
    sekaligus mendukung format lama ('SFX/UIClick.ogg') maupun path penuh.
    """
    normalized = str(raw_url or "").strip().replace("\\", "/").lstrip("/")

    if normalized.startswith("Assets/SFX/"):
        normalized = normalized[len("Assets/SFX/"):]
    elif normalized.startswith("SFX/"):
        normalized = normalized[len("SFX/"):]

    sfx_candidate = os.path.join(ASSETS_SFX_DIR, *normalized.split("/"))
    if os.path.isfile(sfx_candidate):
        return sfx_candidate

    asset_candidate = os.path.join(ASSETS_DIR, *normalized.split("/"))
    if os.path.isfile(asset_candidate):
        return asset_candidate

    if os.path.isfile(raw_url):
        return os.path.abspath(raw_url)

    return sfx_candidate


# ==============================================================================
# SFX MANAGER (DATABASE-SEEDED + SOLOUD WAV ENGINE)
# ==============================================================================
class SFXManager:
    """
    Manager SFX berbasis SoLoud:
    - Auto-sync `Assets/SFX/index.json` ke tabel SQLite `sfx` & lookup O(1) multi-alias.
    - Preload aset ke `soloud.Wav` untuk pemutaran polifonik berlatensi rendah.
    - Mendukung `pitch_semitones`, `pitch_jitter`, dan stereo `pan` secara native lewat SoLoud.
    """

    def __init__(
        self,
        default_volume: Optional[float] = None,
        preload: bool = True,
        auto_scan_fallback: bool = False,
    ):
        self.sounds: Dict[str, Any] = {}
        self.config: Dict[str, str] = {}
        self._sfx_records: Dict[str, Dict[str, Any]] = {}
        self._alias_to_canonical: Dict[str, str] = {}
        self._by_category: Dict[str, List[str]] = {}
        self._last_play_ms: Dict[str, float] = {}
        self._engine = get_soloud_engine()

        setup_database()
        seed_domain("SFX", force=False)
        self.reload_index(auto_scan_fallback=auto_scan_fallback)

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

    def _ensure_engine(self) -> Optional[Any]:
        if self._engine is None:
            self._engine = get_soloud_engine()
        return self._engine

    # ==========================================================================
    # DATABASE INDEXING & QUERY API
    # ==========================================================================
    def reload_index(self, force_db_sync: bool = False, auto_scan_fallback: bool = False):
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

            parsed_row = dict(row)
            raw_attrs = parsed_row.get("attributes")
            if isinstance(raw_attrs, str) and raw_attrs.strip():
                try:
                    parsed_row["attributes"] = json.loads(raw_attrs)
                except Exception:
                    parsed_row["attributes"] = {}
            elif not isinstance(raw_attrs, dict):
                parsed_row["attributes"] = {}

            self.config[canon] = url
            self._sfx_records[canon] = parsed_row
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
        if not os.path.isdir(ASSETS_SFX_DIR):
            return

        for root, _, files in os.walk(ASSETS_SFX_DIR):
            for fname in files:
                if fname.lower().endswith((".ogg", ".wav", ".mp3", ".flac")):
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
                            "attributes": {},
                        }
                        self._alias_to_canonical[canon.lower()] = canon
                        self._alias_to_canonical[stem.lower()] = canon
                        self._by_category.setdefault("Misc", []).append(canon)

    def get_sfx_info(self, key: str) -> Optional[Dict[str, Any]]:
        if not key:
            return None
        canon = self._alias_to_canonical.get(key.strip().lower())
        return self._sfx_records.get(canon) if canon else None

    def get_categories(self) -> List[str]:
        return list(self._by_category.keys())

    # ==========================================================================
    # SOLOUD WAV DECODING & CACHE
    # ==========================================================================
    def _load_wav_source(self, url: str) -> Optional[Any]:
        soloud_mod = get_soloud_module()
        if soloud_mod is None:
            return None

        resolved = _resolve_sfx_path(url)
        if not os.path.isfile(resolved):
            print(f"[SFXManager] Warning: File SFX '{resolved}' tidak ditemukan.")
            return None

        try:
            wav = soloud_mod.Wav()
            err = wav.load(resolved)
            if err != 0:
                print(f"[SFXManager] Warning: SoLoud gagal memuat SFX '{resolved}' (kode: {err}).")
                return None
            return wav
        except Exception as e:
            print(f"[SFXManager] Warning: Gagal memuat SFX '{resolved}': {e}")
            return None

    def _load_sfx(self):
        for canon, url in self.config.items():
            if canon not in self.sounds:
                wav = self._load_wav_source(url)
                if wav is not None:
                    self.sounds[canon] = wav

    def register_sfx(
        self,
        key: str,
        url: str,
        volume: float = 1.0,
    ):
        """Mendaftarkan SFX runtime ke cache SoLoud."""
        canon = key if "." in key else f"Custom.{key}"
        rec = {"name": canon, "url": url, "Volume": volume, "attributes": {}}
        self.config[canon] = url
        self._sfx_records[canon] = rec
        self._alias_to_canonical[canon.lower()] = canon
        self._alias_to_canonical[key.lower()] = canon

        wav = self._load_wav_source(url)
        if wav is not None:
            self.sounds[canon] = wav

    def stop_all(self):
        engine = self._ensure_engine()
        if engine is None:
            return
        for wav in self.sounds.values():
            try:
                engine.stop_audio_source(wav)
            except Exception:
                pass

    def clear_cache(self):
        self.stop_all()
        self.sounds.clear()
        self._last_play_ms.clear()

    # ==========================================================================
    # PLAYBACK ENGINE
    # ==========================================================================
    def play(
        self,
        key: str,
        volume_scale: float = 1.0,
        cooldown_ms: int = 0,
        pitch_semitones: float = 0.0,
        pitch_jitter: float = 0.0,
        pan: float = 0.0,
    ) -> bool:
        """
        Memutar SFX secara instan dari cache `soloud.Wav`:
        - `pitch_semitones`: Geser nada via `set_relative_play_speed` (mis. +2.0 untuk konfirmasi).
        - `pitch_jitter`: Variasi pitch acak `[-jitter, +jitter]` semitone untuk SFX tempur/langkah.
        - `pan`: Posisi stereo `-1.0` (kiri) sampai `1.0` (kanan).
        """
        engine = self._ensure_engine()
        if not key or engine is None:
            return False

        canon = self._alias_to_canonical.get(key.strip().lower())
        if not canon:
            return False

        if cooldown_ms > 0:
            now_ms = time.monotonic() * 1000.0
            last_t = self._last_play_ms.get(canon, -float(cooldown_ms) - 1.0)
            if (now_ms - last_t) < cooldown_ms:
                return False
            self._last_play_ms[canon] = now_ms

        wav = self.sounds.get(canon)
        if wav is None and canon in self.config:
            wav = self._load_wav_source(self.config[canon])
            if wav is not None:
                self.sounds[canon] = wav

        if wav is None:
            return False

        record = self._sfx_records.get(canon, {})
        attrs = record.get("attributes") if isinstance(record.get("attributes"), dict) else {}
        raw_vol = record.get("Volume", attrs.get("Volume", 1.0))
        base_item_vol = float(raw_vol) if isinstance(raw_vol, (int, float)) else 1.0
        target_vol = max(0.0, min(1.0, self.volume * base_item_vol * float(volume_scale)))

        base_pitch = float(attrs.get("Pitch", attrs.get("pitch", 0.0)) or 0.0)
        jitter_offset = random.uniform(-abs(pitch_jitter), abs(pitch_jitter)) if pitch_jitter > 0.0 else 0.0
        total_pitch = base_pitch + float(pitch_semitones) + jitter_offset
        clamped_pan = max(-1.0, min(1.0, float(pan)))

        try:
            if abs(total_pitch) > 1e-3:
                speed = max(0.1, min(4.0, 2.0 ** (total_pitch / 12.0)))
                handle = engine.play(wav, aVolume=target_vol, aPan=clamped_pan, aPaused=1)
                engine.set_relative_play_speed(handle, speed)
                engine.set_pause(handle, 0)
            else:
                engine.play(wav, aVolume=target_vol, aPan=clamped_pan, aPaused=0)
            return True
        except Exception as e:
            print(f"[SFXManager] Warning: Gagal memutar SFX '{canon}': {e}")
            return False

    def play_random(
        self,
        category: str,
        volume_scale: float = 1.0,
        cooldown_ms: int = 0,
        pitch_jitter: float = 0.0,
        pan: float = 0.0,
    ) -> bool:
        canons = self._by_category.get(category, [])
        if not canons:
            return False
        return self.play(
            random.choice(canons),
            volume_scale=volume_scale,
            cooldown_ms=cooldown_ms,
            pitch_jitter=pitch_jitter,
            pan=pan,
        )

    def set_volume(self, volume: float):
        self.volume = max(0.0, min(1.0, float(volume)))


_SHARED_SFX_MANAGER: Optional[SFXManager] = None


def get_sfx_manager() -> SFXManager:
    """Mengembalikan instance global SFXManager."""
    global _SHARED_SFX_MANAGER
    if _SHARED_SFX_MANAGER is None:
        _SHARED_SFX_MANAGER = SFXManager()
    return _SHARED_SFX_MANAGER