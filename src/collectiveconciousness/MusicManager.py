from __future__ import annotations

import hashlib
import json
import os
import random
import threading
import time
import wave
from dataclasses import dataclass, field
import pygame
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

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

from .Database import CacheEngine
from .Database.Database import setup_database, seed_domain, read_db

try:
    from .Factories.UIFactory import PALETTE, RenderCache
except Exception:
    PALETTE = {
        "glass_dark": (11, 15, 20, 232),
        "glass_panel": (15, 20, 26, 235),
        "card_bg": (20, 26, 34, 236),
        "card_hover": (30, 38, 48, 245),
        "border_subtle": (64, 62, 56, 215),
        "border_gold": (235, 196, 78, 255),
        "accent_gold": (238, 200, 88),
        "text_primary": (244, 240, 232),
        "text_secondary": (196, 190, 178),
        "text_muted": (136, 132, 124),
    }
    RenderCache = None  # type: ignore

# ==============================================================================
# PATHS & AUDIO CONSTANTS
# ==============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "Assets")
MUSIC_DIR = os.path.join(ASSETS_DIR, "Music")
MUSIC_INDEX_PATH = os.path.join(MUSIC_DIR, "index.json")
DSP_DISK_CACHE_DIR = os.path.join(ASSETS_DIR, ".dsp_cache", "music")

DEFAULT_SAMPLE_RATE = 44100
DEFAULT_CHANNELS = 2
DEFAULT_FADE_MS = 450
STREAM_CHUNK_FRAMES = 65536     # ~1.48 detik per potongan -> puncak RAM < 1.5 MB!
MAX_DISK_CACHE_MB = 300         # Batas aman ukuran folder .dsp_cache/music

_PEDALBOARD_BOARD_CACHE = CacheEngine._PEDALBOARD_BOARD_CACHE
_CACHE_LOCK = CacheEngine._AUDIO_CACHE_LOCK

# Melacak file yang sedang diproses agar tidak dikerjakan ganda
_BAKING_INFLIGHT: Set[str] = set()
_BAKING_GUARD = threading.Lock()


def _resolve_music_path(raw_url: str) -> str:
    normalized = str(raw_url or "").strip().replace("\\", "/").lstrip("/")

    if normalized.startswith("Assets/Music/"):
        normalized = normalized[len("Assets/Music/"):]
    elif normalized.startswith("Music/"):
        normalized = normalized[len("Music/"):]

    music_candidate = os.path.join(MUSIC_DIR, *normalized.split("/"))
    if os.path.isfile(music_candidate):
        return music_candidate

    asset_candidate = os.path.join(ASSETS_DIR, *normalized.split("/"))
    if os.path.isfile(asset_candidate):
        return asset_candidate

    if os.path.isfile(raw_url):
        return os.path.abspath(raw_url)

    return music_candidate


def _normalize_token(text: str) -> str:
    return "".join(ch for ch in str(text or "").lower() if ch.isalnum())


# ==============================================================================
# PEDALBOARD DSP ENGINE (CACHED C++ INSTANCES + CHUNKED STREAMING)
# ==============================================================================
MUSIC_DSP_PRESETS: Tuple[str, ...] = (
    "clean",
    "master",
    "lobby",
    "combat",
    "muffled",
    "pause",
    "radio",
    "comms",
    "hall",
    "credits",
)


def _build_music_pedalboard(
    preset: str = "master",
    custom_params: Optional[Dict[str, Any]] = None,
) -> Optional[Any]:
    if not HAS_PEDALBOARD:
        return None

    p = str(preset or "master").strip().lower()
    custom_sig = json.dumps(custom_params, sort_keys=True) if isinstance(custom_params, dict) and custom_params else ""
    board_key = ("music", p, custom_sig)

    with _CACHE_LOCK:
        cached_board = _PEDALBOARD_BOARD_CACHE.get(board_key)
        if cached_board is not None:
            return cached_board

    plugins: List[Any] = []

    if p in ("bypass", "clean"):
        plugins.append(Limiter(threshold_db=-0.5, release_ms=100.0))
    elif p == "lobby":
        plugins.extend([
            HighpassFilter(cutoff_frequency_hz=30.0),
            LowShelfFilter(cutoff_frequency_hz=110.0, gain_db=1.8, q=0.707),
            Reverb(room_size=0.22, damping=0.65, wet_level=0.08, dry_level=0.95, width=1.0),
            Limiter(threshold_db=-0.8, release_ms=110.0),
        ])
    elif p == "combat":
        plugins.extend([
            HighpassFilter(cutoff_frequency_hz=35.0),
            LowShelfFilter(cutoff_frequency_hz=120.0, gain_db=3.0, q=0.707),
            HighShelfFilter(cutoff_frequency_hz=6500.0, gain_db=2.0, q=0.707),
            Compressor(threshold_db=-14.0, ratio=3.2, attack_ms=6.0, release_ms=90.0),
            Limiter(threshold_db=-0.5, release_ms=80.0),
        ])
    elif p in ("muffled", "pause"):
        plugins.extend([
            LowpassFilter(cutoff_frequency_hz=720.0),
            LowShelfFilter(cutoff_frequency_hz=140.0, gain_db=2.5, q=0.707),
            Reverb(room_size=0.45, damping=0.75, wet_level=0.22, dry_level=0.80, width=0.85),
            Gain(gain_db=-3.5),
            Limiter(threshold_db=-1.0, release_ms=120.0),
        ])
    elif p in ("radio", "comms"):
        plugins.extend([
            HighpassFilter(cutoff_frequency_hz=420.0),
            LowpassFilter(cutoff_frequency_hz=3200.0),
            Distortion(drive_db=6.0),
            Compressor(threshold_db=-18.0, ratio=4.5, attack_ms=3.0, release_ms=60.0),
            Limiter(threshold_db=-1.0, release_ms=90.0),
        ])
    elif p in ("hall", "credits"):
        plugins.extend([
            HighpassFilter(cutoff_frequency_hz=30.0),
            Reverb(room_size=0.62, damping=0.50, wet_level=0.22, dry_level=0.88, width=1.0),
            Limiter(threshold_db=-0.8, release_ms=120.0),
        ])
    else:
        plugins.extend([
            HighpassFilter(cutoff_frequency_hz=28.0),
            Compressor(threshold_db=-16.0, ratio=2.2, attack_ms=12.0, release_ms=140.0),
            Limiter(threshold_db=-0.8, release_ms=110.0),
        ])

    if isinstance(custom_params, dict):
        if "Highpass" in custom_params:
            plugins.insert(0, HighpassFilter(cutoff_frequency_hz=float(custom_params["Highpass"])))
        if "Lowpass" in custom_params:
            plugins.insert(0, LowpassFilter(cutoff_frequency_hz=float(custom_params["Lowpass"])))
        if "Pitch" in custom_params and abs(float(custom_params["Pitch"])) > 1e-3:
            plugins.insert(0, PitchShift(semitones=float(custom_params["Pitch"])))
        if "Reverb" in custom_params:
            wet = max(0.0, min(1.0, float(custom_params["Reverb"])))
            plugins.append(Reverb(room_size=0.5, damping=0.55, wet_level=wet, dry_level=1.0 - wet * 0.4))
        if "Delay" in custom_params:
            d_sec = max(0.01, min(2.0, float(custom_params["Delay"])))
            plugins.append(Delay(delay_seconds=d_sec, feedback=0.25, mix=0.20))
        if "Chorus" in custom_params and custom_params["Chorus"]:
            plugins.append(Chorus(rate_hz=1.2, depth=0.25, mix=0.25))
        if "GainDb" in custom_params:
            plugins.append(Gain(gain_db=float(custom_params["GainDb"])))

    board = Pedalboard(plugins)
    with _CACHE_LOCK:
        _PEDALBOARD_BOARD_CACHE[board_key] = board
    return board


def _wav_duration_from_file(wav_path: str) -> float:
    try:
        with wave.open(wav_path, "rb") as wf:
            return float(wf.getnframes()) / float(max(1, wf.getframerate()))
    except Exception:
        return 0.0


def _disk_cache_path(resolved_path: str, sig: str) -> Optional[str]:
    try:
        st = os.stat(resolved_path)
        raw_id = f"{os.path.abspath(resolved_path)}|{st.st_mtime_ns}|{st.st_size}|{sig}".encode("utf-8")
        digest = hashlib.sha256(raw_id).hexdigest()[:24]
        return os.path.join(DSP_DISK_CACHE_DIR, f"{digest}.wav")
    except Exception:
        return None


def _prune_disk_cache_if_needed(max_bytes: int = MAX_DISK_CACHE_MB * 1024 * 1024):
    """Menjaga ukuran folder .dsp_cache/music tetap terkendali."""
    try:
        if not os.path.isdir(DSP_DISK_CACHE_DIR):
            return
        entries = []
        total_size = 0
        for fname in os.listdir(DSP_DISK_CACHE_DIR):
            fpath = os.path.join(DSP_DISK_CACHE_DIR, fname)
            if os.path.isfile(fpath) and fname.endswith(".wav"):
                st = os.stat(fpath)
                total_size += st.st_size
                entries.append((st.st_atime, st.st_size, fpath))
        if total_size <= max_bytes:
            return
        entries.sort(key=lambda x: x[0])
        for _, sz, fpath in entries:
            if total_size <= max_bytes * 0.8:
                break
            try:
                os.remove(fpath)
                total_size -= sz
            except Exception:
                pass
    except Exception:
        pass


# ==============================================================================
# PARSED DATABASE MUSIC MODEL
# ==============================================================================
@dataclass
class MusicTrack:
    id: int
    sub_domain: str
    key_name: str
    name: str
    title: str
    source: str
    url: str
    resolved_path: str = ""
    file_exists: bool = False
    attributes: Dict[str, Any] = field(default_factory=dict)

    @property
    def category(self) -> str:
        return self.sub_domain

    @property
    def credits(self) -> str:
        return self.source or "Unknown Artist"

    @property
    def display_title(self) -> str:
        return self.title or self.key_name or self.name

    @property
    def formatted_banner(self) -> str:
        if self.source:
            return f"{self.display_title}  •  {self.source}"
        return self.display_title

    @property
    def volume_scale(self) -> float:
        raw = self.attributes.get("Volume", self.attributes.get("volume", 1.0))
        try:
            return max(0.0, min(2.0, float(raw)))
        except (TypeError, ValueError):
            return 1.0

    @property
    def default_loop(self) -> bool:
        raw = self.attributes.get("Loop", self.attributes.get("loop", True))
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str):
            return raw.strip().lower() not in ("false", "0", "no")
        return bool(raw)

    @property
    def preferred_dsp(self) -> Optional[str]:
        raw = self.attributes.get("DSP", self.attributes.get("dsp"))
        if isinstance(raw, str) and raw.strip():
            return raw.strip().lower()
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "sub_domain": self.sub_domain,
            "category": self.sub_domain,
            "key_name": self.key_name,
            "name": self.name,
            "title": self.title,
            "Name": self.title,
            "source": self.source,
            "Source": self.source,
            "credits": self.credits,
            "url": self.url,
            "Url": self.url,
            "resolved_path": self.resolved_path,
            "file_exists": self.file_exists,
            "attributes": dict(self.attributes),
        }

    def get(self, key: str, default: Any = None) -> Any:
        return self.to_dict().get(key, default)

    def __getitem__(self, key: str) -> Any:
        data = self.to_dict()
        if key in data:
            return data[key]
        raise KeyError(key)

    def __contains__(self, key: object) -> bool:
        return isinstance(key, str) and key in self.to_dict()

    @classmethod
    def from_db_row(cls, row: Dict[str, Any]) -> Optional["MusicTrack"]:
        if not isinstance(row, dict):
            return None

        sub = str(row.get("sub_domain") or row.get("category") or "Misc").strip()
        k_name = str(row.get("key_name") or "").strip()
        canon = str(row.get("name") or (f"{sub}.{k_name}" if sub and k_name else k_name)).strip()
        if not k_name and "." in canon:
            sub, k_name = canon.split(".", 1)

        title = str(row.get("title") or row.get("Name") or k_name or canon).strip()
        source = str(row.get("source") or row.get("Source") or row.get("Credits") or "").strip()
        url = str(row.get("url") or row.get("Url") or "").strip()

        if not canon or not url:
            return None

        raw_attrs = row.get("attributes")
        attrs: Dict[str, Any] = {}
        if isinstance(raw_attrs, dict):
            attrs = dict(raw_attrs)
        elif isinstance(raw_attrs, str) and raw_attrs.strip():
            try:
                parsed = json.loads(raw_attrs)
                if isinstance(parsed, dict):
                    attrs = parsed
            except Exception:
                attrs = {}

        resolved = _resolve_music_path(url)
        row_id = int(row["id"]) if isinstance(row.get("id"), int) else 0

        return cls(
            id=row_id,
            sub_domain=sub,
            key_name=k_name,
            name=canon,
            title=title,
            source=source,
            url=url,
            resolved_path=resolved,
            file_exists=os.path.isfile(resolved),
            attributes=attrs,
        )


# ==============================================================================
# NOW-PLAYING HUD OVERLAY
# ==============================================================================
class NowPlayingOverlay:
    def __init__(self, music_mgr: "MusicManager"):
        self.music_mgr = music_mgr
        self._reveal_timer: float = 0.0
        self._anim_progress: float = 0.0
        self._pill_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._next_btn_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._elapsed: float = 0.0

    def notify_track_started(self, _track: Optional[MusicTrack]):
        self._reveal_timer = 5.5

    def update(self, dt: float):
        self._elapsed += dt
        if self._reveal_timer > 0.0:
            self._reveal_timer = max(0.0, self._reveal_timer - dt)

        mouse = pygame.mouse.get_pos()
        is_hovered = self._pill_rect.width > 0 and self._pill_rect.collidepoint(mouse)
        target = 1.0 if (self._reveal_timer > 0.0 or is_hovered) else 0.0
        speed = 6.5 if target > self._anim_progress else 4.0
        self._anim_progress += (target - self._anim_progress) * min(1.0, dt * speed)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if self._pill_rect.width <= 0 or not self.music_mgr.current_track:
            return False

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._next_btn_rect.collidepoint(event.pos):
                self.music_mgr.next_track()
                self._reveal_timer = 5.5
                return True
            if self._pill_rect.collidepoint(event.pos):
                self._reveal_timer = 5.5
                return True
        return False

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], placement: str = "menu"):
        track = self.music_mgr.current_track
        if track is None or RenderCache is None:
            self._pill_rect = pygame.Rect(0, 0, 0, 0)
            return

        sw, sh = bounds
        expanded = self._anim_progress > 0.25

        pill_w = int(260 + 130 * self._anim_progress)
        pill_h = int(32 + 18 * self._anim_progress)

        if placement == "gameplay":
            px = sw - pill_w - 24
            py = 56
        else:
            px = (sw - pill_w) // 2
            py = sh - 56 - pill_h - 12

        self._pill_rect = pygame.Rect(px, py, pill_w, pill_h)
        border_col = PALETTE["border_gold"] if expanded else PALETTE["border_subtle"]
        fill_col = PALETTE["glass_dark"] if expanded else PALETTE["glass_panel"]

        surf.blit(
            RenderCache.box(pill_w, pill_h, fill_col, border=border_col, border_w=1, radius=3, top_highlight=expanded),
            (px, py),
        )

        eq_x = px + 12
        eq_base_y = py + pill_h // 2 + 6
        is_active = self.music_mgr.is_playing()
        for idx, phase in enumerate((0.0, 1.7, 3.1)):
            if is_active:
                bar_h = 4 + int(8 * (0.5 + 0.5 * abs(pygame.math.Vector2(1, 0).rotate((self._elapsed * 240.0) + phase * 60.0).y)))
            else:
                bar_h = 3
            pygame.draw.rect(surf, PALETTE["accent_gold"], (eq_x + idx * 4, eq_base_y - bar_h, 2, bar_h))

        btn_size = 22
        self._next_btn_rect = pygame.Rect(px + pill_w - btn_size - 8, py + (pill_h - btn_size) // 2, btn_size, btn_size)
        mouse = pygame.mouse.get_pos()
        btn_hov = self._next_btn_rect.collidepoint(mouse)
        surf.blit(
            RenderCache.box(
                btn_size,
                btn_size,
                PALETTE["card_hover"] if btn_hov else PALETTE["card_bg"],
                border=PALETTE["border_gold"] if btn_hov else PALETTE["border_subtle"],
                border_w=1,
                radius=2,
            ),
            self._next_btn_rect.topleft,
        )
        skip_lbl = RenderCache.text(">>", size=9, color=PALETTE["accent_gold"] if btn_hov else PALETTE["text_secondary"], bold=True)
        surf.blit(skip_lbl, (self._next_btn_rect.centerx - skip_lbl.get_width() // 2, self._next_btn_rect.centery - skip_lbl.get_height() // 2))

        text_x = eq_x + 18
        avail_text_w = max(80, self._next_btn_rect.x - text_x - 8)

        dsp_mode = self.music_mgr.get_dsp_preset()
        dsp_badge = f" [{dsp_mode.upper()}]" if (self.music_mgr.is_pedalboard_active() and dsp_mode not in ("master", "clean")) else ""

        if expanded:
            title_s = RenderCache.text(f"{track.display_title}{dsp_badge}", size=12, color=PALETTE["text_primary"], bold=True, max_width=avail_text_w)
            surf.blit(title_s, (text_x, py + 7))

            cred_s = RenderCache.text(f"CREDITS // {track.credits}", size=10, color=PALETTE["accent_gold"], bold=True, max_width=avail_text_w)
            surf.blit(cred_s, (text_x, py + 25))
        else:
            compact_txt = f"{track.display_title}  •  {track.credits}"
            comp_s = RenderCache.text(compact_txt, size=10, color=PALETTE["text_secondary"], bold=True, max_width=avail_text_w)
            surf.blit(comp_s, (text_x, py + (pill_h - comp_s.get_height()) // 2))


# ==============================================================================
# MUSIC MANAGER (ZERO-RAM-BLOAT DISK STREAMING + CHUNKED PEDALBOARD DSP)
# ==============================================================================
class MusicManager:
    def __init__(
        self,
        default_volume: Optional[float] = None,
        fade_ms: int = DEFAULT_FADE_MS,
        preload: bool = False,
        default_dsp: str = "master",
        enable_dsp: bool = True,
        enable_disk_cache: bool = True,
    ):
        self.fade_ms = max(0, int(fade_ms))
        self.current_key: Optional[str] = None
        self.current_track: Optional[MusicTrack] = None
        self._is_paused: bool = False

        # Playback position tracking
        self._current_loop: bool = True
        self._current_duration_sec: float = 0.0
        self._play_offset_sec: float = 0.0

        # Pedalboard DSP state
        self._dsp_enabled: bool = bool(enable_dsp and HAS_PEDALBOARD)
        self._dsp_preset: str = str(default_dsp or "master").strip().lower()
        self._custom_dsp_params: Optional[Dict[str, Any]] = None
        self._enable_disk_cache: bool = bool(enable_disk_cache)

        # Playlist / Queue state
        self._playlist: List[str] = []
        self._playlist_index: int = -1
        self._playlist_loop: bool = True

        # Observer listeners
        self._track_listeners: List[Callable[[Optional[MusicTrack]], None]] = []

        # Lookup structures (O(1))
        self.tracks: Dict[str, str] = {}
        self._track_records: Dict[str, MusicTrack] = {}
        self._alias_to_canonical: Dict[str, str] = {}
        self._by_category: Dict[str, List[str]] = {}

        if not pygame.mixer.get_init():
            try:
                pygame.mixer.init(frequency=DEFAULT_SAMPLE_RATE, size=-16, channels=DEFAULT_CHANNELS, buffer=512)
            except Exception as e:
                print(f"[MusicManager] Error init mixer: {e}")

        self.sync_and_reload(force=False)

        if default_volume is not None:
            self.volume = max(0.0, min(1.0, float(default_volume)))
        else:
            saved_music_vol = read_db("Settings", sub_domain="Sound", key="Music")
            if isinstance(saved_music_vol, (int, float)):
                self.volume = max(0.0, min(1.0, float(saved_music_vol) / 100.0))
            else:
                self.volume = 0.4

        self.overlay = NowPlayingOverlay(self)
        self.subscribe_track_change(self.overlay.notify_track_started)

        if self.is_pedalboard_active():
            self.warm_pedalboard_presets()

        if preload:
            self.preload_tracks()

    # ==========================================================================
    # PEDALBOARD DSP & CHUNKED DISK-STREAMING ENGINE (RAM < 2 MB)
    # ==========================================================================
    def is_pedalboard_active(self) -> bool:
        return bool(HAS_PEDALBOARD and self._dsp_enabled)

    def get_dsp_preset(self) -> str:
        return self._dsp_preset

    def get_available_dsp_presets(self) -> List[str]:
        return list(MUSIC_DSP_PRESETS)

    def warm_pedalboard_presets(self, presets: Optional[Tuple[str, ...]] = None):
        """Mengkompilasi filter C++ Pedalboard ke cache RAM (< 3 ms, < 1 MB)."""
        if not self.is_pedalboard_active():
            return
        for p in (presets or MUSIC_DSP_PRESETS):
            _build_music_pedalboard(preset=p)

    def _default_preset_for_track(self, track: MusicTrack) -> str:
        if track.preferred_dsp:
            return track.preferred_dsp
        norm_cat = _normalize_token(track.sub_domain)
        if norm_cat == "lobby":
            return "lobby"
        if norm_cat == "credits":
            return "credits"
        if norm_cat.startswith("chapter"):
            return "combat"
        return "master"

    def _make_dsp_signature(
        self,
        track: MusicTrack,
        preset_override: Optional[str] = None,
    ) -> Tuple[str, Optional[Dict[str, Any]], str]:
        effective_preset = preset_override or track.preferred_dsp or self._dsp_preset
        merged_custom: Dict[str, Any] = {}
        for k in ("Highpass", "Lowpass", "Pitch", "Reverb", "Delay", "Chorus", "GainDb"):
            if k in track.attributes:
                merged_custom[k] = track.attributes[k]
        if self._custom_dsp_params and preset_override is None:
            merged_custom.update(self._custom_dsp_params)

        custom_arg = merged_custom if merged_custom else None
        sig = f"{effective_preset}:{json.dumps(merged_custom, sort_keys=True)}"
        return effective_preset, custom_arg, sig

    def _bake_track_to_disk_chunked(
        self,
        track: MusicTrack,
        preset_override: Optional[str] = None,
        yield_for_fps: bool = True,
    ) -> Optional[str]:
        """
        Memproses audio secara streaming per potongan 65.536 frame (~1.5 detik)
        langsung ke file WAV di disk sehingga puncak penggunaan RAM < 2 MB
        dan tidak mengganggu 60 FPS main thread.
        """
        if not self.is_pedalboard_active() or not self._enable_disk_cache:
            return None

        resolved = track.resolved_path or _resolve_music_path(track.url)
        if not os.path.isfile(resolved):
            return None

        eff_preset, custom_arg, sig = self._make_dsp_signature(track, preset_override=preset_override)
        d_path = _disk_cache_path(resolved, sig)
        if not d_path:
            return None

        if os.path.isfile(d_path) and os.path.getsize(d_path) > 44:
            return d_path

        with _BAKING_GUARD:
            if d_path in _BAKING_INFLIGHT:
                return None
            _BAKING_INFLIGHT.add(d_path)

        tmp_path = f"{d_path}.{threading.get_ident()}.tmp"
        try:
            os.makedirs(DSP_DISK_CACHE_DIR, exist_ok=True)
            mixer_info = pygame.mixer.get_init()
            target_sr = mixer_info[0] if mixer_info else DEFAULT_SAMPLE_RATE
            target_ch = mixer_info[2] if mixer_info else DEFAULT_CHANNELS

            board = _build_music_pedalboard(preset=eff_preset, custom_params=custom_arg)
            if board is None:
                return None

            with AudioFile(resolved) as src_af:
                reader_ctx = src_af.resampled_to(target_sr) if src_af.samplerate != target_sr else None
                af = reader_ctx.__enter__() if reader_ctx is not None else src_af
                try:
                    with wave.open(tmp_path, "wb") as wf:
                        wf.setnchannels(target_ch)
                        wf.setsampwidth(2)
                        wf.setframerate(target_sr)

                        is_first_chunk = True
                        while af.tell() < af.frames:
                            chunk = af.read(STREAM_CHUNK_FRAMES)
                            if chunk is None or chunk.size == 0:
                                break
                            if chunk.ndim == 1:
                                chunk = chunk[np.newaxis, :]
                            if chunk.shape[0] == 1 and target_ch == 2:
                                chunk = np.vstack([chunk, chunk])
                            elif chunk.shape[0] > target_ch:
                                chunk = chunk[:target_ch, :]

                            processed = board(chunk, target_sr, reset=is_first_chunk)
                            is_first_chunk = False

                            clipped = np.clip(processed, -1.0, 1.0)
                            interleaved = np.ascontiguousarray(clipped.T)
                            pcm_i16 = (interleaved * 32767.0).astype(np.int16)
                            wf.writeframes(pcm_i16.tobytes())

                            # Beri ruang CPU ke main thread 60 FPS
                            if yield_for_fps:
                                time.sleep(0.002)
                finally:
                    if reader_ctx is not None:
                        reader_ctx.__exit__(None, None, None)

            os.replace(tmp_path, d_path)
            _prune_disk_cache_if_needed()
            return d_path
        except Exception as e:
            print(f"[MusicManager] Warning Pedalboard stream bake '{track.name}': {e}")
            try:
                if os.path.isfile(tmp_path):
                    os.remove(tmp_path)
            except Exception:
                pass
            return None
        finally:
            with _BAKING_GUARD:
                _BAKING_INFLIGHT.discard(d_path)

    def _bake_single_track_async(self, track: MusicTrack, preset_override: Optional[str] = None):
        """Memproses 1 lagu aktif saja di background (hemat CPU & RAM)."""
        if not self.is_pedalboard_active() or not self._enable_disk_cache:
            return
        t = threading.Thread(
            target=self._bake_track_to_disk_chunked,
            args=(track, preset_override, True),
            name=f"BakeMusic_{track.key_name}",
            daemon=True,
        )
        t.start()

    def set_dsp_enabled(self, enabled: bool, reprocess_active: bool = True):
        new_state = bool(enabled and HAS_PEDALBOARD)
        if self._dsp_enabled == new_state:
            return
        self._dsp_enabled = new_state
        if reprocess_active and self.current_key and self.is_playing():
            self._hot_swap_active_dsp(keep_position=True)

    def set_dsp_preset(
        self,
        preset: str,
        custom_params: Optional[Dict[str, Any]] = None,
        keep_position: bool = True,
    ):
        """
        Mengubah preset DSP Pedalboard (misal `'muffled'` saat pause, `'combat'` saat resume).
        Jika file WAV preset sudah ada di disk, langsung di-swap instan; jika belum,
        di-bake secara ringan tanpa memblokir 60 FPS.
        """
        new_preset = str(preset or "master").strip().lower()
        if new_preset == self._dsp_preset and custom_params == self._custom_dsp_params:
            return

        self._dsp_preset = new_preset
        self._custom_dsp_params = dict(custom_params) if isinstance(custom_params, dict) else None

        if self.is_pedalboard_active() and self.current_key and self.is_playing():
            self._hot_swap_active_dsp(keep_position=keep_position)

    def _get_estimated_position_sec(self) -> float:
        if not pygame.mixer.get_init():
            return self._play_offset_sec
        pos_ms = pygame.mixer.music.get_pos()
        if pos_ms < 0:
            return self._play_offset_sec
        total = self._play_offset_sec + (pos_ms / 1000.0)
        if self._current_duration_sec > 0.1 and self._current_loop:
            return total % self._current_duration_sec
        return total

    def _hot_swap_active_dsp(self, keep_position: bool = True):
        if not self.current_track or not pygame.mixer.get_init():
            return

        resolved = self.current_track.resolved_path or _resolve_music_path(self.current_track.url)
        if not os.path.isfile(resolved):
            return

        target_path = resolved
        duration_sec = 0.0

        if self.is_pedalboard_active() and self._enable_disk_cache:
            eff_preset, _custom_arg, sig = self._make_dsp_signature(self.current_track)
            d_path = _disk_cache_path(resolved, sig)
            if d_path and os.path.isfile(d_path) and os.path.getsize(d_path) > 44:
                target_path = d_path
                duration_sec = _wav_duration_from_file(d_path)
            else:
                self._bake_single_track_async(self.current_track, preset_override=eff_preset)
                return

        pos_sec = self._get_estimated_position_sec() if keep_position else 0.0
        try:
            self._current_duration_sec = duration_sec
            pygame.mixer.music.load(target_path)

            effective_vol = max(0.0, min(1.0, self.volume * self.current_track.volume_scale))
            pygame.mixer.music.set_volume(effective_vol)
            loops_val = -1 if self._current_loop else 0

            try:
                pygame.mixer.music.play(loops=loops_val, start=max(0.0, pos_sec), fade_ms=90)
                self._play_offset_sec = max(0.0, pos_sec)
            except Exception:
                pygame.mixer.music.play(loops=loops_val, fade_ms=90)
                self._play_offset_sec = 0.0
        except Exception as e:
            print(f"[MusicManager] Warning saat hot-swap DSP: {e}")

    # ==========================================================================
    # DATABASE SEEDING & PARSING
    # ==========================================================================
    @staticmethod
    def _load_raw_index_fallback() -> List[Dict[str, Any]]:
        if not os.path.isfile(MUSIC_INDEX_PATH):
            return []
        try:
            with open(MUSIC_INDEX_PATH, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
        except Exception as e:
            print(f"[MusicManager] Warning: Gagal membaca fallback index.json: {e}")
            return []

        rows: List[Dict[str, Any]] = []
        if isinstance(raw_data, dict):
            idx = 1
            for sub_domain, entries in raw_data.items():
                if not isinstance(entries, dict):
                    continue
                for key_name, meta in entries.items():
                    if not isinstance(meta, dict):
                        continue
                    rows.append({
                        "id": idx,
                        "sub_domain": str(sub_domain),
                        "key_name": str(key_name),
                        "name": f"{sub_domain}.{key_name}",
                        "title": str(meta.get("Name") or meta.get("title") or key_name),
                        "source": str(meta.get("Source") or meta.get("source") or ""),
                        "url": str(meta.get("Url") or meta.get("url") or ""),
                        "attributes": meta.get("Attributes") or {},
                    })
                    idx += 1
        return rows

    def sync_and_reload(self, force: bool = False):
        setup_database()
        seed_domain("Music", force=force)

        rows = read_db("Music")
        if not isinstance(rows, list) or len(rows) == 0:
            seed_domain("Music", force=True)
            rows = read_db("Music")

        if not isinstance(rows, list) or len(rows) == 0:
            rows = self._load_raw_index_fallback()

        self._parse_rows(rows)

    def reload_index(self, force_db_sync: bool = False):
        self.sync_and_reload(force=force_db_sync)

    def _register_alias(self, alias: str, canonical: str):
        clean = str(alias or "").strip().lower()
        if clean:
            self._alias_to_canonical.setdefault(clean, canonical)
            norm = _normalize_token(clean)
            if norm:
                self._alias_to_canonical.setdefault(norm, canonical)

    def _parse_rows(self, rows: List[Dict[str, Any]]):
        self.tracks.clear()
        self._track_records.clear()
        self._alias_to_canonical.clear()
        self._by_category.clear()

        for row in rows:
            track = MusicTrack.from_db_row(row)
            if track is None:
                continue

            canon = track.name
            sub = track.sub_domain
            k_name = track.key_name

            self.tracks[canon] = track.url
            self._track_records[canon] = track
            self._by_category.setdefault(sub, []).append(canon)

            stem = os.path.splitext(os.path.basename(track.url))[0]
            candidates = [
                canon,
                f"{sub}/{k_name}" if sub and k_name else "",
                f"{sub}{k_name}" if sub and k_name else "",
                k_name,
                track.title,
                stem,
            ]
            for alias in candidates:
                self._register_alias(alias, canon)

        if "menu" not in self._alias_to_canonical:
            if "lobby.track_2" in self._alias_to_canonical:
                self._alias_to_canonical["menu"] = self._alias_to_canonical["lobby.track_2"]
            elif self._by_category.get("Lobby"):
                self._alias_to_canonical["menu"] = self._by_category["Lobby"][0]

        if self.current_key and self.current_key in self._track_records:
            self.current_track = self._track_records[self.current_key]

    # ==========================================================================
    # METADATA, CREDITS & QUERY API
    # ==========================================================================
    def resolve_track(self, key: str) -> Optional[MusicTrack]:
        if not key:
            return None
        raw = str(key).strip().lower()
        canon = self._alias_to_canonical.get(raw) or self._alias_to_canonical.get(_normalize_token(raw))
        if canon:
            return self._track_records.get(canon)
        return None

    def get_track_info(self, key: Optional[str] = None) -> Optional[MusicTrack]:
        if key is None:
            return self.current_track
        return self.resolve_track(key)

    def get_now_playing(self) -> Optional[Dict[str, Any]]:
        if self.current_track is None:
            return None
        t = self.current_track
        return {
            "key": t.name,
            "category": t.sub_domain,
            "title": t.display_title,
            "credits": t.credits,
            "formatted": t.formatted_banner,
            "dsp_preset": self._dsp_preset,
            "pedalboard_active": self.is_pedalboard_active(),
            "is_playing": self.is_playing(),
            "is_paused": self._is_paused,
        }

    def get_categories(self) -> List[str]:
        return list(self._by_category.keys())

    def get_tracks_by_category(self, category: str) -> List[MusicTrack]:
        canons = self._by_category.get(category, [])
        if not canons:
            norm_cat = _normalize_token(category)
            for cat_key, cat_list in self._by_category.items():
                if _normalize_token(cat_key) == norm_cat:
                    canons = cat_list
                    break
        return [self._track_records[c] for c in canons if c in self._track_records]

    def get_all_tracks(self) -> List[MusicTrack]:
        return list(self._track_records.values())

    def get_all_credits(self, category: Optional[str] = None) -> List[Dict[str, str]]:
        source_tracks = self.get_tracks_by_category(category) if category else self.get_all_tracks()
        return [
            {
                "category": t.sub_domain,
                "key": t.name,
                "title": t.display_title,
                "credits": t.credits,
                "formatted": t.formatted_banner,
            }
            for t in source_tracks
        ]

    # ==========================================================================
    # EVENT LISTENERS
    # ==========================================================================
    def subscribe_track_change(self, callback: Callable[[Optional[MusicTrack]], None]):
        if callable(callback) and callback not in self._track_listeners:
            self._track_listeners.append(callback)

    def unsubscribe_track_change(self, callback: Callable[[Optional[MusicTrack]], None]):
        if callback in self._track_listeners:
            self._track_listeners.remove(callback)

    def _emit_track_changed(self):
        for cb in list(self._track_listeners):
            try:
                cb(self.current_track)
            except Exception as e:
                print(f"[MusicManager] Warning listener error: {e}")

    def preload_tracks(self, category: Optional[str] = None):
        """Pre-bake kategori tertentu ke disk cache dengan puncak RAM < 2 MB."""
        targets = self.get_tracks_by_category(category) if category else self.get_all_tracks()
        for track in targets:
            self._bake_track_to_disk_chunked(
                track,
                preset_override=self._default_preset_for_track(track),
                yield_for_fps=False,
            )

    def clear_cache(self, clear_disk: bool = False):
        CacheEngine.clear_audio_dsp_cache("music")
        if clear_disk and os.path.isdir(DSP_DISK_CACHE_DIR):
            for fname in os.listdir(DSP_DISK_CACHE_DIR):
                try:
                    os.remove(os.path.join(DSP_DISK_CACHE_DIR, fname))
                except Exception:
                    pass

    # ==========================================================================
    # PLAYBACK & PLAYLIST ENGINE (DISK-STREAMED, 0-DELAY, ~0 MB RAM)
    # ==========================================================================
    def play(
        self,
        key: str,
        loop: Optional[bool] = None,
        fade_ms: Optional[int] = None,
        force_restart: bool = False,
        dsp_preset: Optional[str] = None,
        custom_dsp: Optional[Dict[str, Any]] = None,
    ) -> bool:
        track_meta = self.resolve_track(key)
        if not track_meta:
            print(f"[MusicManager] Warning: Track '{key}' tidak ditemukan di database musik!")
            return False

        if dsp_preset is not None:
            self._dsp_preset = str(dsp_preset).strip().lower()
        if custom_dsp is not None:
            self._custom_dsp_params = dict(custom_dsp)

        canonical_key = track_meta.name
        if not force_restart and self.current_key == canonical_key and self.is_playing():
            return True

        cat_tracks = self._by_category.get(track_meta.sub_domain, [])
        if canonical_key in cat_tracks and canonical_key not in self._playlist:
            self._playlist = list(cat_tracks)
            self._playlist_index = self._playlist.index(canonical_key)
        elif canonical_key in self._playlist:
            self._playlist_index = self._playlist.index(canonical_key)

        if not pygame.mixer.get_init():
            self.current_key = canonical_key
            self.current_track = track_meta
            self._emit_track_changed()
            return False

        resolved = track_meta.resolved_path or _resolve_music_path(track_meta.url)
        if not os.path.isfile(resolved):
            print(f"[MusicManager] Warning: File audio '{resolved}' tidak ditemukan.")
            return False

        # Tentukan file path yang di-stream langsung dari disk oleh SDL_mixer
        play_path = resolved
        duration_sec = 0.0

        if self.is_pedalboard_active() and self._enable_disk_cache:
            eff_preset, _custom_arg, sig = self._make_dsp_signature(track_meta)
            d_path = _disk_cache_path(resolved, sig)
            if d_path and os.path.isfile(d_path) and os.path.getsize(d_path) > 44:
                play_path = d_path
                duration_sec = _wav_duration_from_file(d_path)
            else:
                # Putar OGG asli langsung (0 ms delay, 60 FPS utuh), lalu bake 1 lagu ini ke disk
                self._bake_single_track_async(track_meta, preset_override=eff_preset)

        fade_time = self.fade_ms if fade_ms is None else max(0, int(fade_ms))
        use_loop = track_meta.default_loop if loop is None else bool(loop)

        try:
            if pygame.mixer.music.get_busy():
                pygame.mixer.music.stop()

            self._current_duration_sec = duration_sec
            self._current_loop = use_loop
            self._play_offset_sec = 0.0

            # Stream langsung dari path file (tidak menyalin megabita ke RAM Python)
            pygame.mixer.music.load(play_path)

            effective_vol = max(0.0, min(1.0, self.volume * track_meta.volume_scale))
            pygame.mixer.music.set_volume(effective_vol)
            loops_val = -1 if use_loop else 0

            if fade_time > 0:
                pygame.mixer.music.play(loops=loops_val, fade_ms=fade_time)
            else:
                pygame.mixer.music.play(loops=loops_val)

            self.current_key = canonical_key
            self.current_track = track_meta
            self._is_paused = False
            self._emit_track_changed()
            return True
        except Exception as e:
            print(f"[MusicManager] Warning: Gagal memutar '{track_meta.url}': {e}")
            self.current_key = None
            self.current_track = None
            self._emit_track_changed()
            return False

    def play_category(
        self,
        category: str,
        shuffle: bool = False,
        loop: bool = True,
        fade_ms: Optional[int] = None,
        keep_if_already_in_category: bool = False,
        dsp_preset: Optional[str] = None,
    ) -> bool:
        tracks = self.get_tracks_by_category(category)
        if not tracks:
            print(f"[MusicManager] Warning: Kategori musik '{category}' kosong atau tidak ditemukan.")
            return False

        if dsp_preset is None:
            norm_cat = _normalize_token(category)
            if norm_cat == "lobby":
                dsp_preset = "lobby"
            elif norm_cat == "credits":
                dsp_preset = "credits"
            elif norm_cat.startswith("chapter"):
                dsp_preset = "combat"
            else:
                dsp_preset = "master"

        canons = [t.name for t in tracks]
        if keep_if_already_in_category and self.current_key in canons and self.is_playing():
            self.set_dsp_preset(dsp_preset, keep_position=True)
            return True

        self._playlist = list(canons)
        if shuffle:
            random.shuffle(self._playlist)
        self._playlist_index = 0
        self._playlist_loop = loop
        return self.play(self._playlist[0], loop=loop, fade_ms=fade_ms, dsp_preset=dsp_preset)

    def play_for_campaign(self, campaign_item: Dict[str, Any], fade_ms: Optional[int] = None) -> bool:
        if not isinstance(campaign_item, dict):
            return False

        schema = campaign_item.get("schema") if isinstance(campaign_item.get("schema"), dict) else {}

        explicit_dsp: Optional[str] = None
        for src in (schema, campaign_item):
            raw_dsp = src.get("DSP") or src.get("dsp")
            if isinstance(raw_dsp, str) and raw_dsp.strip():
                explicit_dsp = raw_dsp.strip().lower()
                break

        for src in (schema, campaign_item):
            for key in ("Music", "BGM", "music", "bgm", "Soundtrack"):
                val = src.get(key)
                if isinstance(val, str) and val.strip():
                    if self.play(val.strip(), fade_ms=fade_ms, dsp_preset=explicit_dsp):
                        return True

        cat_candidates: List[str] = []
        for raw_cat in (
            campaign_item.get("campaign_key"),
            campaign_item.get("category"),
            campaign_item.get("CampaignName"),
            schema.get("Category"),
        ):
            if isinstance(raw_cat, str) and raw_cat.strip():
                cat_candidates.append(raw_cat.strip())

        cid = campaign_item.get("CampaignID")
        if cid is not None:
            try:
                cid_int = int(cid)
                if cid_int == 0:
                    cat_candidates.append("Tutorial")
                elif cid_int >= 1:
                    cat_candidates.append(f"Chapter_{cid_int}")
            except (TypeError, ValueError):
                pass

        key_candidates: List[str] = []
        for raw_k in (
            campaign_item.get("key_name"),
            campaign_item.get("key"),
            campaign_item.get("raw_key"),
            campaign_item.get("title"),
            schema.get("Key"),
        ):
            if isinstance(raw_k, str) and raw_k.strip():
                key_candidates.append(raw_k.strip())

        for cat in cat_candidates:
            target_dsp = explicit_dsp or ("combat" if _normalize_token(cat).startswith("chapter") else "master")
            for k in key_candidates:
                if self.play(f"{cat}.{k}", fade_ms=fade_ms, dsp_preset=target_dsp):
                    return True

        for k in key_candidates:
            if self.play(k, fade_ms=fade_ms, dsp_preset=explicit_dsp):
                return True

        for cat in cat_candidates:
            if self.play_category(cat, shuffle=False, loop=True, fade_ms=fade_ms, dsp_preset=explicit_dsp):
                return True

        return False

    def next_track(self, loop: bool = True, fade_ms: Optional[int] = None) -> bool:
        if not self._playlist and self.current_track:
            self._playlist = list(self._by_category.get(self.current_track.sub_domain, []))
        if not self._playlist:
            self._playlist = list(self.tracks.keys())
        if not self._playlist:
            return False

        if self.current_key in self._playlist:
            idx = self._playlist.index(self.current_key)
            next_idx = (idx + 1) % len(self._playlist)
        else:
            next_idx = 0

        self._playlist_index = next_idx
        return self.play(self._playlist[next_idx], loop=loop, fade_ms=fade_ms, force_restart=True)

    def prev_track(self, loop: bool = True, fade_ms: Optional[int] = None) -> bool:
        if not self._playlist and self.current_track:
            self._playlist = list(self._by_category.get(self.current_track.sub_domain, []))
        if not self._playlist:
            return False

        if self.current_key in self._playlist:
            idx = self._playlist.index(self.current_key)
            prev_idx = (idx - 1) % len(self._playlist)
        else:
            prev_idx = 0

        self._playlist_index = prev_idx
        return self.play(self._playlist[prev_idx], loop=loop, fade_ms=fade_ms, force_restart=True)

    def pause(self):
        if pygame.mixer.get_init() and pygame.mixer.music.get_busy():
            pygame.mixer.music.pause()
            self._is_paused = True

    def resume(self):
        if pygame.mixer.get_init() and self._is_paused:
            pygame.mixer.music.unpause()
            self._is_paused = False

    def is_playing(self) -> bool:
        return bool(pygame.mixer.get_init() and pygame.mixer.music.get_busy() and not self._is_paused)

    def stop(self, fade_ms: Optional[int] = None):
        fade_time = self.fade_ms if fade_ms is None else max(0, int(fade_ms))
        if pygame.mixer.get_init() and pygame.mixer.music.get_busy():
            if fade_time > 0:
                pygame.mixer.music.fadeout(fade_time)
            else:
                pygame.mixer.music.stop()
        self.current_key = None
        self.current_track = None
        self._is_paused = False
        self._play_offset_sec = 0.0
        self._emit_track_changed()

    def set_volume(self, volume: float):
        self.volume = max(0.0, min(1.0, float(volume)))
        if pygame.mixer.get_init():
            scale = self.current_track.volume_scale if self.current_track else 1.0
            pygame.mixer.music.set_volume(max(0.0, min(1.0, self.volume * scale)))

    # ==========================================================================
    # FRAME UPDATE & NOW-PLAYING OVERLAY DELEGATION
    # ==========================================================================
    def update(self, dt: float):
        self.overlay.update(dt)

        if (
            self.current_track is not None
            and not self._is_paused
            and not self._playlist_loop
            and len(self._playlist) > 1
            and pygame.mixer.get_init()
            and not pygame.mixer.music.get_busy()
        ):
            self.next_track(loop=False)

    def handle_overlay_event(self, event: pygame.event.Event) -> bool:
        return self.overlay.handle_event(event)

    def draw_now_playing(self, surf: pygame.Surface, bounds: Tuple[int, int], placement: str = "menu"):
        self.overlay.draw(surf, bounds, placement=placement)


_SHARED_MUSIC_MANAGER: Optional[MusicManager] = None


def get_music_manager() -> MusicManager:
    global _SHARED_MUSIC_MANAGER
    if _SHARED_MUSIC_MANAGER is None:
        _SHARED_MUSIC_MANAGER = MusicManager()
    return _SHARED_MUSIC_MANAGER