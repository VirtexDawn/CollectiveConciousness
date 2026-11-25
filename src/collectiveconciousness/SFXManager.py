from __future__ import annotations

import json
import os
import random
from collections import OrderedDict
import pygame
from typing import Any, Dict, List, Optional, Tuple

try:
    import numpy as np
    from pedalboard import (
        Chorus,
        Compressor,
        Delay,
        Distortion,
        Gain,
        HighShelfFilter,
        HighpassFilter,
        Limiter,
        LowShelfFilter,
        LowpassFilter,
        Pedalboard,
        PitchShift,
        Reverb,
    )
    from pedalboard.io import AudioFile
    HAS_PEDALBOARD = True
except Exception:
    np = None  # type: ignore
    Pedalboard = None  # type: ignore
    AudioFile = None  # type: ignore
    HAS_PEDALBOARD = False

from .Database.Database import setup_database, seed_domain, read_db
from .Database import CacheEngine

# ==============================================================================
# PATHS & GLOBAL PEDALBOARD PCM CACHES (SHARED WITH CacheEngine)
# ==============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "Assets")
ASSETS_SFX_DIR = os.path.join(ASSETS_DIR, "SFX")

DEFAULT_SAMPLE_RATE = 44100
DEFAULT_CHANNELS = 2
MAX_SFX_VARIANT_CACHE = 256

MAX_SFX_RAW_CACHE = 16
MAX_SFX_VARIANT_CACHE = 64

_SFX_RAW_AUDIO_CACHE = CacheEngine._SFX_RAW_AUDIO_CACHE
_SFX_SOUND_CACHE = CacheEngine._SFX_SOUND_CACHE
_PEDALBOARD_BOARD_CACHE = CacheEngine._PEDALBOARD_BOARD_CACHE
_CACHE_LOCK = CacheEngine._AUDIO_CACHE_LOCK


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
# PEDALBOARD DSP ENGINE FOR SFX
# ==============================================================================
SFX_DSP_PRESETS: Tuple[str, ...] = (
    "clean",
    "tactical",
    "arena",
    "indoor",
    "radio",
    "comms",
    "muffled",
    "heavy",
)


def _build_sfx_pedalboard(
    preset: str = "tactical",
    pitch_semitones: float = 0.0,
    custom_params: Optional[Dict[str, Any]] = None,
) -> Optional[Any]:
    if not HAS_PEDALBOARD:
        return None

    p = str(preset or "tactical").strip().lower()
    pitch_q = round(float(pitch_semitones), 1)
    custom_sig = f"{pitch_q}:{json.dumps(custom_params, sort_keys=True) if isinstance(custom_params, dict) and custom_params else ''}"
    board_key = ("sfx", p, custom_sig)

    with _CACHE_LOCK:
        cached_board = _PEDALBOARD_BOARD_CACHE.get(board_key)
        if cached_board is not None:
            return cached_board

    plugins: List[Any] = []
    if abs(pitch_q) > 1e-3:
        plugins.append(PitchShift(semitones=pitch_q))

    if p in ("bypass", "clean"):
        plugins.append(Limiter(threshold_db=-0.5, release_ms=60.0))
    elif p in ("arena", "indoor"):
        plugins.extend([
            HighpassFilter(cutoff_frequency_hz=45.0),
            Reverb(room_size=0.48, damping=0.55, wet_level=0.20, dry_level=0.88, width=1.0),
            Compressor(threshold_db=-14.0, ratio=2.8, attack_ms=4.0, release_ms=80.0),
            Limiter(threshold_db=-0.6, release_ms=60.0),
        ])
    elif p in ("radio", "comms"):
        plugins.extend([
            HighpassFilter(cutoff_frequency_hz=450.0),
            LowpassFilter(cutoff_frequency_hz=3100.0),
            Distortion(drive_db=7.5),
            Compressor(threshold_db=-18.0, ratio=4.5, attack_ms=2.0, release_ms=50.0),
            Limiter(threshold_db=-1.0, release_ms=60.0),
        ])
    elif p == "muffled":
        plugins.extend([
            LowpassFilter(cutoff_frequency_hz=850.0),
            Reverb(room_size=0.35, damping=0.70, wet_level=0.18, dry_level=0.85),
            Limiter(threshold_db=-0.8, release_ms=70.0),
        ])
    elif p == "heavy":
        plugins.extend([
            HighpassFilter(cutoff_frequency_hz=35.0),
            LowShelfFilter(cutoff_frequency_hz=130.0, gain_db=3.5, q=0.707),
            Compressor(threshold_db=-12.0, ratio=3.5, attack_ms=3.0, release_ms=75.0),
            Limiter(threshold_db=-0.4, release_ms=55.0),
        ])
    else:
        plugins.extend([
            HighpassFilter(cutoff_frequency_hz=65.0),
            HighShelfFilter(cutoff_frequency_hz=5200.0, gain_db=1.5, q=0.707),
            Compressor(threshold_db=-15.0, ratio=2.5, attack_ms=4.0, release_ms=70.0),
            Limiter(threshold_db=-0.6, release_ms=60.0),
        ])

    if isinstance(custom_params, dict):
        if "Highpass" in custom_params:
            plugins.insert(0, HighpassFilter(cutoff_frequency_hz=float(custom_params["Highpass"])))
        if "Lowpass" in custom_params:
            plugins.insert(0, LowpassFilter(cutoff_frequency_hz=float(custom_params["Lowpass"])))
        if "Reverb" in custom_params:
            wet = max(0.0, min(1.0, float(custom_params["Reverb"])))
            plugins.append(Reverb(room_size=0.45, damping=0.55, wet_level=wet, dry_level=1.0 - wet * 0.35))
        if "Delay" in custom_params:
            d_sec = max(0.01, min(1.5, float(custom_params["Delay"])))
            plugins.append(Delay(delay_seconds=d_sec, feedback=0.22, mix=0.18))
        if "Distortion" in custom_params:
            plugins.append(Distortion(drive_db=float(custom_params["Distortion"])))
        if "Chorus" in custom_params and custom_params["Chorus"]:
            plugins.append(Chorus(rate_hz=1.5, depth=0.25, mix=0.22))
        if "GainDb" in custom_params:
            plugins.append(Gain(gain_db=float(custom_params["GainDb"])))

    board = Pedalboard(plugins)
    with _CACHE_LOCK:
        _PEDALBOARD_BOARD_CACHE[board_key] = board
    return board


def _float32_to_pygame_sound(audio_f32: Any) -> Optional[pygame.mixer.Sound]:
    """Mengonversi array float32 `(channels, samples)` langsung ke `pygame.mixer.Sound` PCM int16."""
    if np is None or not pygame.mixer.get_init():
        return None
    clipped = np.clip(audio_f32, -1.0, 1.0)
    interleaved = np.ascontiguousarray(clipped.T if clipped.ndim == 2 else clipped)
    pcm_i16 = (interleaved * 32767.0).astype(np.int16)
    return pygame.mixer.Sound(buffer=pcm_i16.tobytes())


# ==============================================================================
# SFX MANAGER (DATABASE-SEEDED + PEDALBOARD DSP)
# ==============================================================================
class SFXManager:
    """
    Manager SFX Pygame-CE dengan Spotify `Pedalboard` DSP Engine:
    - Auto-sync `Assets/SFX/index.json` ke tabel SQLite `sfx` & lookup O(1) multi-alias.
    - Decode audio native via `pedalboard.io.AudioFile` ke RAM float32 cache.
    - Pre-processed PCM `pygame.mixer.Sound` untuk latensi 0ms + dukungan `pitch_semitones`,
      `pitch_jitter`, dan preset lingkungan (`tactical`, `arena`, `radio`, `muffled`, `heavy`).
    """

    def __init__(
        self,
        default_volume: Optional[float] = None,
        preload: bool = True,
        auto_scan_fallback: bool = False,
        default_dsp: str = "tactical",
        enable_dsp: bool = True,
    ):
        self.sounds: Dict[str, pygame.mixer.Sound] = {}
        self.config: Dict[str, str] = {}
        self._sfx_records: Dict[str, Dict[str, Any]] = {}
        self._alias_to_canonical: Dict[str, str] = {}
        self._by_category: Dict[str, List[str]] = {}
        self._last_applied_vol: Dict[str, float] = {}
        self._last_play_ticks: Dict[str, int] = {}

        # Pedalboard DSP state
        self._dsp_enabled: bool = bool(enable_dsp and HAS_PEDALBOARD)
        self._dsp_preset: str = str(default_dsp or "tactical").strip().lower()
        self._custom_dsp_params: Optional[Dict[str, Any]] = None

        if not pygame.mixer.get_init():
            try:
                pygame.mixer.init(frequency=DEFAULT_SAMPLE_RATE, size=-16, channels=DEFAULT_CHANNELS, buffer=512)
            except Exception as e:
                print(f"[SFXManager] Error init mixer: {e}")

        if pygame.mixer.get_init() and pygame.mixer.get_num_channels() < 16:
            pygame.mixer.set_num_channels(16)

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

    # ==========================================================================
    # PEDALBOARD DSP CONTROLS
    # ==========================================================================
    def is_pedalboard_active(self) -> bool:
        return bool(HAS_PEDALBOARD and self._dsp_enabled)

    def get_dsp_preset(self) -> str:
        return self._dsp_preset

    def get_available_dsp_presets(self) -> List[str]:
        return list(SFX_DSP_PRESETS)

    def set_dsp_enabled(self, enabled: bool):
        new_state = bool(enabled and HAS_PEDALBOARD)
        if self._dsp_enabled == new_state:
            return
        self._dsp_enabled = new_state
        self.sounds.clear()
        self._last_applied_vol.clear()
        self._load_sfx()

    def set_dsp_preset(
        self,
        preset: str,
        custom_params: Optional[Dict[str, Any]] = None,
        rebuild_preloaded: bool = True,
    ):
        """
        Mengubah preset DSP lingkungan SFX (misal `'arena'` saat masuk pertempuran,
        `'tactical'` saat kembali ke menu, `'radio'` untuk transmisi).
        """
        new_preset = str(preset or "tactical").strip().lower()
        if new_preset == self._dsp_preset and custom_params == self._custom_dsp_params:
            return

        self._dsp_preset = new_preset
        self._custom_dsp_params = dict(custom_params) if isinstance(custom_params, dict) else None
        self.sounds.clear()
        self._last_applied_vol.clear()
        if rebuild_preloaded:
            self._load_sfx()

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
    # PEDALBOARD DECODING & SOUND CACHE
    # ==========================================================================
    def _decode_raw_sfx_pcm(self, resolved_path: str) -> Optional[Tuple[Any, int]]:
        if not HAS_PEDALBOARD or AudioFile is None:
            return None

        if resolved_path in _SFX_RAW_AUDIO_CACHE:
            return _SFX_RAW_AUDIO_CACHE[resolved_path]

        if not os.path.isfile(resolved_path):
            return None

        mixer_info = pygame.mixer.get_init()
        target_sr = mixer_info[0] if mixer_info else DEFAULT_SAMPLE_RATE
        target_ch = mixer_info[2] if mixer_info else DEFAULT_CHANNELS

        try:
            with _CACHE_LOCK:
                if resolved_path in _SFX_RAW_AUDIO_CACHE:
                    _SFX_RAW_AUDIO_CACHE.move_to_end(resolved_path)
                    return _SFX_RAW_AUDIO_CACHE[resolved_path]

            if audio is None or audio.size == 0:
                return None

            if audio.ndim == 1:
                audio = audio[np.newaxis, :]

            if audio.shape[0] == 1 and target_ch == 2:
                audio = np.vstack([audio, audio])
            elif audio.shape[0] > target_ch:
                audio = audio[:target_ch, :]

            audio = np.ascontiguousarray(audio, dtype=np.float32)
            with _CACHE_LOCK:
                _SFX_RAW_AUDIO_CACHE[resolved_path] = (audio, target_sr)
                _SFX_RAW_AUDIO_CACHE.move_to_end(resolved_path)
                while len(_SFX_RAW_AUDIO_CACHE) > MAX_SFX_RAW_CACHE:
                    _SFX_RAW_AUDIO_CACHE.popitem(last=False)
            return audio, target_sr
        except Exception as e:
            print(f"[SFXManager] Warning Pedalboard decode '{resolved_path}': {e}")
            return None

    def _resolve_record_dsp(
        self,
        record: Dict[str, Any],
        dsp_preset_override: Optional[str] = None,
        pitch_semitones: float = 0.0,
        custom_dsp_override: Optional[Dict[str, Any]] = None,
    ) -> Tuple[str, float, Optional[Dict[str, Any]], str]:
        attrs = record.get("attributes") if isinstance(record.get("attributes"), dict) else {}

        rec_dsp = attrs.get("DSP") or attrs.get("dsp") or record.get("DSP")
        eff_preset = (
            str(dsp_preset_override).strip().lower()
            if dsp_preset_override
            else (str(rec_dsp).strip().lower() if isinstance(rec_dsp, str) and rec_dsp.strip() else self._dsp_preset)
        )

        base_pitch = float(attrs.get("Pitch", attrs.get("pitch", 0.0)) or 0.0)
        eff_pitch = round(base_pitch + float(pitch_semitones), 1)

        merged_custom: Dict[str, Any] = {}
        for k in ("Highpass", "Lowpass", "Reverb", "Delay", "Distortion", "Chorus", "GainDb"):
            if k in attrs:
                merged_custom[k] = attrs[k]
        if self._custom_dsp_params:
            merged_custom.update(self._custom_dsp_params)
        if custom_dsp_override:
            merged_custom.update(custom_dsp_override)

        custom_arg = merged_custom if merged_custom else None
        sig = f"{eff_preset}:{json.dumps(merged_custom, sort_keys=True)}"
        return eff_preset, eff_pitch, custom_arg, sig

    def _get_or_decode_sound(
        self,
        url: str,
        record: Optional[Dict[str, Any]] = None,
        dsp_preset: Optional[str] = None,
        pitch_semitones: float = 0.0,
        custom_dsp: Optional[Dict[str, Any]] = None,
    ) -> Optional[pygame.mixer.Sound]:
        if not pygame.mixer.get_init():
            return None

        resolved = _resolve_sfx_path(url)
        if not os.path.isfile(resolved):
            print(f"[SFXManager] Warning: File SFX '{resolved}' tidak ditemukan.")
            return None

        rec = record or {}
        if self.is_pedalboard_active():
            eff_preset, eff_pitch, custom_arg, sig = self._resolve_record_dsp(
                rec,
                dsp_preset_override=dsp_preset,
                pitch_semitones=pitch_semitones,
                custom_dsp_override=custom_dsp,
            )
            cache_key = (resolved, sig, eff_pitch)
            if cache_key in _SFX_SOUND_CACHE:
                _SFX_SOUND_CACHE.move_to_end(cache_key)
                return _SFX_SOUND_CACHE[cache_key]

            decoded = self._decode_raw_sfx_pcm(resolved)
            if decoded is not None:
                audio_f32, sr = decoded
                try:
                    board = _build_sfx_pedalboard(
                        preset=eff_preset,
                        pitch_semitones=eff_pitch,
                        custom_params=custom_arg,
                    )
                    processed = board(audio_f32, sr, reset=True) if board is not None else audio_f32
                    sound = _float32_to_pygame_sound(processed)
                    if sound is not None:
                        _SFX_SOUND_CACHE[cache_key] = sound
                        _SFX_SOUND_CACHE.move_to_end(cache_key)
                        while len(_SFX_SOUND_CACHE) > MAX_SFX_VARIANT_CACHE:
                            _SFX_SOUND_CACHE.popitem(last=False)
                        return sound
                except Exception as e:
                    print(f"[SFXManager] Warning Pedalboard DSP '{resolved}': {e}")

        # Fallback: direct pygame.mixer.Sound decode
        raw_key = (resolved, "raw_pygame", 0.0)
        if raw_key in _SFX_SOUND_CACHE:
            _SFX_SOUND_CACHE.move_to_end(raw_key)
            return _SFX_SOUND_CACHE[raw_key]

        try:
            sound = pygame.mixer.Sound(resolved)
            _SFX_SOUND_CACHE[raw_key] = sound
            _SFX_SOUND_CACHE.move_to_end(raw_key)
            while len(_SFX_SOUND_CACHE) > MAX_SFX_VARIANT_CACHE:
                _SFX_SOUND_CACHE.popitem(last=False)
            return sound
        except Exception as e:
            print(f"[SFXManager] Warning: Gagal memuat/decode SFX '{resolved}': {e}")
            return None

    def _load_sfx(self):
        for canon, url in self.config.items():
            rec = self._sfx_records.get(canon, {})
            sound = self._get_or_decode_sound(url, record=rec)
            if sound is not None:
                self.sounds[canon] = sound

    def register_sfx(
        self,
        key: str,
        url: str,
        volume: float = 1.0,
        dsp_preset: Optional[str] = None,
        custom_dsp: Optional[Dict[str, Any]] = None,
    ):
        """Mendaftarkan SFX runtime ke RAM cache dengan opsi preset DSP Pedalboard."""
        canon = key if "." in key else f"Custom.{key}"
        attrs: Dict[str, Any] = {}
        if dsp_preset:
            attrs["DSP"] = dsp_preset
        if custom_dsp:
            attrs.update(custom_dsp)

        rec = {"name": canon, "url": url, "Volume": volume, "attributes": attrs}
        self.config[canon] = url
        self._sfx_records[canon] = rec
        self._alias_to_canonical[canon.lower()] = canon
        self._alias_to_canonical[key.lower()] = canon

        sound = self._get_or_decode_sound(url, record=rec)
        if sound is not None:
            self.sounds[canon] = sound

    def clear_cache(self):
        _SFX_SOUND_CACHE.clear()
        _SFX_RAW_AUDIO_CACHE.clear()
        self.sounds.clear()
        self._last_applied_vol.clear()
        self._last_play_ticks.clear()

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
        dsp_preset: Optional[str] = None,
        custom_dsp: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        Memutar SFX secara instan dari RAM cache dengan dukungan DSP Pedalboard:
        - `pitch_semitones`: Geser nada secara presisi (mis. +2.0 untuk tombol konfirmasi).
        - `pitch_jitter`: Variasi pitch acak `[-jitter, +jitter]` semitone untuk SFX tempur/langkah.
        - `dsp_preset`: Override efek ruang (`'tactical'`, `'arena'`, `'radio'`, `'muffled'`, `'heavy'`).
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

        record = self._sfx_records.get(canon, {})
        jitter_offset = random.uniform(-abs(pitch_jitter), abs(pitch_jitter)) if pitch_jitter > 0.0 else 0.0
        total_pitch = float(pitch_semitones) + jitter_offset
        has_override = (abs(total_pitch) > 1e-3) or (dsp_preset is not None) or (custom_dsp is not None)

        if not has_override:
            sound = self.sounds.get(canon)
            if sound is None and canon in self.config:
                sound = self._get_or_decode_sound(self.config[canon], record=record)
                if sound is not None:
                    self.sounds[canon] = sound
        else:
            url = self.config.get(canon)
            if not url:
                return False
            sound = self._get_or_decode_sound(
                url,
                record=record,
                dsp_preset=dsp_preset,
                pitch_semitones=total_pitch,
                custom_dsp=custom_dsp,
            )

        if sound is None:
            return False

        attrs = record.get("attributes") if isinstance(record.get("attributes"), dict) else {}
        raw_vol = record.get("Volume", attrs.get("Volume", 1.0))
        base_item_vol = float(raw_vol) if isinstance(raw_vol, (int, float)) else 1.0
        target_vol = round(max(0.0, min(1.0, self.volume * base_item_vol * float(volume_scale))), 3)

        if has_override:
            sound.set_volume(target_vol)
        elif self._last_applied_vol.get(canon) != target_vol:
            sound.set_volume(target_vol)
            self._last_applied_vol[canon] = target_vol

        sound.play()
        return True

    def play_random(
        self,
        category: str,
        volume_scale: float = 1.0,
        cooldown_ms: int = 0,
        pitch_jitter: float = 0.0,
        dsp_preset: Optional[str] = None,
    ) -> bool:
        canons = self._by_category.get(category, [])
        if not canons:
            return False
        return self.play(
            random.choice(canons),
            volume_scale=volume_scale,
            cooldown_ms=cooldown_ms,
            pitch_jitter=pitch_jitter,
            dsp_preset=dsp_preset,
        )

    def set_volume(self, volume: float):
        self.volume = max(0.0, min(1.0, float(volume)))
        self._last_applied_vol.clear()

    def warm_pedalboard_presets(self, presets: Optional[Tuple[str, ...]] = None):
        """Mengkompilasi seluruh preset C++ Pedalboard SFX sejak awal."""
        if not self.is_pedalboard_active():
            return
        for p in (presets or SFX_DSP_PRESETS):
            _build_sfx_pedalboard(preset=p, pitch_semitones=0.0)


_SHARED_SFX_MANAGER: Optional[SFXManager] = None


def get_sfx_manager() -> SFXManager:
    """Mengembalikan instance global SFXManager."""
    global _SHARED_SFX_MANAGER
    if _SHARED_SFX_MANAGER is None:
        _SHARED_SFX_MANAGER = SFXManager()
    return _SHARED_SFX_MANAGER