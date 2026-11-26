from __future__ import annotations

import importlib.util
import json
import os
import random
import re
import sys
from dataclasses import dataclass, field
import pygame
from typing import Any, Callable, Dict, List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "Assets")
MUSIC_DIR = os.path.join(ASSETS_DIR, "Music")
MUSIC_INDEX_PATH = os.path.join(MUSIC_DIR, "index.json")
SOLOUD_LIB_DIR = os.path.join(BASE_DIR, "Libraries", "Soloud")

_SOLOUD_MODULE: Optional[Any] = None
_SOLOUD_LOAD_ATTEMPTED: bool = False
_SOLOUD_INIT_ATTEMPTED: bool = False
HAS_SOLOUD: bool = False


def _patch_soloud_py(soloud_py_path: str) -> bool:
    """Memperbaiki indentasi tab/spasi serta konstanta WAVE_SQUARE pada wrapper soloud.py."""
    try:
        with open(soloud_py_path, "r", encoding="utf-8") as f:
            src = f.read()

        cleaned = re.sub(r"^[ \t]*WAVE_SQUARE\s*=\s*0[ \t]*\r?\n", "", src, flags=re.MULTILINE)

        match = re.search(r"^(class Soloud\b[^\r\n]*:\r?\n)([ \t]+)", cleaned, flags=re.MULTILINE)
        if match:
            header, member_indent = match.group(1), match.group(2)
            patched = (
                cleaned[: match.start()]
                + f"{header}{member_indent}WAVE_SQUARE = 0\n{member_indent}"
                + cleaned[match.end() :]
            )
        else:
            patched = re.sub(
                r"^(class Soloud\b[^\r\n]*:)",
                r"\1\n\tWAVE_SQUARE = 0",
                cleaned,
                count=1,
                flags=re.MULTILINE,
            )

        if patched != src:
            with open(soloud_py_path, "w", encoding="utf-8") as f:
                f.write(patched)
            return True
    except Exception as patch_err:
        print(f"[SoLoud] Warning: Gagal mem-patch soloud.py: {patch_err}")
    return False


def get_soloud_module() -> Optional[Any]:
    """Memuat wrapper soloud.py beserta DLL native-nya sekali saja (anti-spam per frame)."""
    global _SOLOUD_MODULE, _SOLOUD_LOAD_ATTEMPTED, HAS_SOLOUD
    if _SOLOUD_MODULE is not None:
        return _SOLOUD_MODULE
    if _SOLOUD_LOAD_ATTEMPTED:
        return None

    _SOLOUD_LOAD_ATTEMPTED = True

    if not os.path.isdir(SOLOUD_LIB_DIR):
        print(f"[SoLoud] Warning: Direktori library tidak ditemukan: {SOLOUD_LIB_DIR}")
        return None

    if hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(SOLOUD_LIB_DIR)
        except Exception:
            pass
    if SOLOUD_LIB_DIR not in os.environ.get("PATH", ""):
        os.environ["PATH"] = SOLOUD_LIB_DIR + os.pathsep + os.environ.get("PATH", "")
    if SOLOUD_LIB_DIR not in sys.path:
        sys.path.insert(0, SOLOUD_LIB_DIR)

    soloud_py_path = os.path.join(SOLOUD_LIB_DIR, "soloud.py")
    if not os.path.isfile(soloud_py_path):
        print(f"[SoLoud] Warning: File wrapper '{soloud_py_path}' tidak ditemukan.")
        return None

    def _exec_soloud() -> Any:
        spec = importlib.util.spec_from_file_location("_cc_soloud_native", soloud_py_path)
        if spec is None or spec.loader is None:
            raise ImportError("Gagal membuat module spec untuk soloud.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["_cc_soloud_native"] = mod
        spec.loader.exec_module(mod)
        return mod

    try:
        try:
            mod = _exec_soloud()
        except (TabError, SyntaxError, AttributeError) as err:
            if isinstance(err, (TabError, SyntaxError)) or "WAVE_SQUARE" in str(err):
                _patch_soloud_py(soloud_py_path)
                mod = _exec_soloud()
            else:
                raise

        _SOLOUD_MODULE = mod
        HAS_SOLOUD = True
        return mod
    except Exception as e:
        sys.modules.pop("_cc_soloud_native", None)
        HAS_SOLOUD = False
        print(f"[SoLoud] Warning: Gagal memuat library SoLoud: {e}")
        return None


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

DEFAULT_FADE_MS = 450


def get_soloud_engine() -> Optional[Any]:
    """Mengembalikan instance global Soloud yang dipakai bersama oleh MusicManager & SFXManager."""
    global _SOLOUD_INIT_ATTEMPTED
    soloud_mod = get_soloud_module()
    if soloud_mod is None:
        return None
    with CacheEngine._SOLOUD_LOCK:
        if CacheEngine._SOLOUD_ENGINE is not None:
            return CacheEngine._SOLOUD_ENGINE
        if _SOLOUD_INIT_ATTEMPTED:
            return None

        _SOLOUD_INIT_ATTEMPTED = True
        try:
            if pygame.mixer.get_init():
                pygame.mixer.quit()
        except Exception:
            pass
        try:
            engine = soloud_mod.Soloud()
            err = engine.init()
            if err != 0:
                print(f"[SoLoud] Gagal inisialisasi engine (kode error: {err})")
                return None
            try:
                engine.set_max_active_voice_count(32)
            except Exception:
                pass
            CacheEngine._SOLOUD_ENGINE = engine
            return engine
        except Exception as e:
            print(f"[SoLoud] Exception saat init engine: {e}")
            return None


def shutdown_soloud_engine():
    """Menghentikan seluruh suara dan melepas resource C++ SoLoud saat aplikasi ditutup."""
    global _SOLOUD_INIT_ATTEMPTED
    with CacheEngine._SOLOUD_LOCK:
        engine = CacheEngine._SOLOUD_ENGINE
        if engine is not None:
            try:
                engine.stop_all()
                engine.deinit()
            except Exception:
                pass
            CacheEngine._SOLOUD_ENGINE = None
        _SOLOUD_INIT_ATTEMPTED = False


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

        if expanded:
            title_s = RenderCache.text(track.display_title, size=12, color=PALETTE["text_primary"], bold=True, max_width=avail_text_w)
            surf.blit(title_s, (text_x, py + 7))

            cred_s = RenderCache.text(f"CREDITS // {track.credits}", size=10, color=PALETTE["accent_gold"], bold=True, max_width=avail_text_w)
            surf.blit(cred_s, (text_x, py + 25))
        else:
            compact_txt = f"{track.display_title}  •  {track.credits}"
            comp_s = RenderCache.text(compact_txt, size=10, color=PALETTE["text_secondary"], bold=True, max_width=avail_text_w)
            surf.blit(comp_s, (text_x, py + (pill_h - comp_s.get_height()) // 2))


# ==============================================================================
# MUSIC MANAGER (SOLOUD WAVSTREAM ENGINE)
# ==============================================================================
class MusicManager:
    def __init__(
        self,
        default_volume: Optional[float] = None,
        fade_ms: int = DEFAULT_FADE_MS,
        preload: bool = False,
    ):
        self.fade_ms = max(0, int(fade_ms))
        self.current_key: Optional[str] = None
        self.current_track: Optional[MusicTrack] = None
        self._is_paused: bool = False

        # SoLoud voice, stream & filter references (menjaga object C++ dari GC saat aktif/fade)
        self._engine = get_soloud_engine()
        self._voice_handle: int = 0
        self._active_stream: Optional[Any] = None
        self._active_filter: Optional[Any] = None
        self._fading_streams: List[Tuple[int, Any, Any]] = []
        self._current_loop: bool = True
        self._dsp_preset: str = "default"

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

        if preload:
            self.preload_tracks()

    def _ensure_engine(self) -> Optional[Any]:
        if self._engine is None:
            self._engine = get_soloud_engine()
        return self._engine

    def _cleanup_fading_streams(self):
        if not self._fading_streams:
            return
        engine = self._ensure_engine()
        if engine is None:
            self._fading_streams.clear()
            return
        alive: List[Tuple[int, Any, Any]] = []
        for handle, stream, flt in self._fading_streams:
            try:
                if engine.is_valid_voice_handle(handle):
                    alive.append((handle, stream, flt))
            except Exception:
                pass
        self._fading_streams = alive

    # ==========================================================================
    # SOLOUD NATIVE DSP PRESETS
    # ==========================================================================
    def _apply_dsp_to_stream(self, stream: Optional[Any]):
        """Menerapkan filter DSP native SoLoud ke WavStream sesuai preset aktif."""
        if stream is None:
            return
        soloud_mod = get_soloud_module()
        if soloud_mod is None:
            return

        preset = self._dsp_preset
        try:
            if preset in ("pause", "muffled", "lowpass", "modal", "dialogue"):
                biquad_cls = getattr(soloud_mod, "BiquadResonantFilter", None)
                if biquad_cls is not None:
                    flt = biquad_cls()
                    lowpass_type = getattr(biquad_cls, "LOWPASS", 1)
                    flt.set_params(lowpass_type, 1100.0, 1.5)
                    stream.set_filter(0, flt)
                    self._active_filter = flt
                    return

            # Preset "combat", "battle", "boss", "menu", "default", "normal", "clear":
            # Bersihkan muffle filter agar frekuensi penuh & jernih.
            stream.set_filter(0, None)
            self._active_filter = None
        except Exception:
            self._active_filter = None

    def set_dsp_preset(self, preset: Optional[str] = "default"):
        """Mengatur preset filter audio BGM (idempoten, aman dipanggil di dalam loop draw())."""
        normalized = str(preset or "default").strip().lower()
        if normalized == self._dsp_preset:
            return
        self._dsp_preset = normalized
        self._apply_dsp_to_stream(self._active_stream)

    def get_dsp_preset(self) -> str:
        return self._dsp_preset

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
        """Memvalidasi file audio trek kategori tertentu."""
        targets = self.get_tracks_by_category(category) if category else self.get_all_tracks()
        for track in targets:
            resolved = track.resolved_path or _resolve_music_path(track.url)
            track.resolved_path = resolved
            track.file_exists = os.path.isfile(resolved)

    def clear_cache(self):
        self._cleanup_fading_streams()

    # ==========================================================================
    # PLAYBACK & PLAYLIST ENGINE (SOLOUD WAVSTREAM)
    # ==========================================================================
    def play(
        self,
        key: str,
        loop: Optional[bool] = None,
        fade_ms: Optional[int] = None,
        force_restart: bool = False,
    ) -> bool:
        track_meta = self.resolve_track(key)
        if not track_meta:
            print(f"[MusicManager] Warning: Track '{key}' tidak ditemukan di database musik!")
            return False

        canonical_key = track_meta.name
        if not force_restart and self.current_key == canonical_key and self.is_playing():
            return True

        cat_tracks = self._by_category.get(track_meta.sub_domain, [])
        if canonical_key in cat_tracks and canonical_key not in self._playlist:
            self._playlist = list(cat_tracks)
            self._playlist_index = self._playlist.index(canonical_key)
        elif canonical_key in self._playlist:
            self._playlist_index = self._playlist.index(canonical_key)

        soloud_mod = get_soloud_module()
        engine = self._ensure_engine()
        if engine is None or soloud_mod is None:
            self.current_key = canonical_key
            self.current_track = track_meta
            self._emit_track_changed()
            return False

        resolved = track_meta.resolved_path or _resolve_music_path(track_meta.url)
        if not os.path.isfile(resolved):
            print(f"[MusicManager] Warning: File audio '{resolved}' tidak ditemukan.")
            return False

        fade_time = self.fade_ms if fade_ms is None else max(0, int(fade_ms))
        fade_sec = fade_time / 1000.0
        use_loop = track_meta.default_loop if loop is None else bool(loop)

        try:
            self._cleanup_fading_streams()

            if self._voice_handle and engine.is_valid_voice_handle(self._voice_handle):
                if fade_sec > 0.0 and self._active_stream is not None:
                    engine.fade_volume(self._voice_handle, 0.0, fade_sec)
                    engine.schedule_stop(self._voice_handle, fade_sec)
                    self._fading_streams.append((self._voice_handle, self._active_stream, self._active_filter))
                else:
                    engine.stop(self._voice_handle)

            stream = soloud_mod.WavStream()
            err = stream.load(resolved)
            if err != 0:
                print(f"[MusicManager] Warning: SoLoud gagal memuat '{resolved}' (kode: {err}).")
                return False

            stream.set_looping(1 if use_loop else 0)
            self._apply_dsp_to_stream(stream)
            effective_vol = max(0.0, min(1.0, self.volume * track_meta.volume_scale))

            if fade_sec > 0.0:
                handle = engine.play_background(stream, aVolume=0.0)
                engine.fade_volume(handle, effective_vol, fade_sec)
            else:
                handle = engine.play_background(stream, aVolume=effective_vol)

            engine.set_looping(handle, 1 if use_loop else 0)
            engine.set_protect_voice(handle, 1)

            self._active_stream = stream
            self._voice_handle = handle
            self._current_loop = use_loop
            self.current_key = canonical_key
            self.current_track = track_meta
            self._is_paused = False
            self._emit_track_changed()
            return True
        except Exception as e:
            print(f"[MusicManager] Warning: Gagal memutar '{track_meta.url}': {e}")
            self.current_key = None
            self.current_track = None
            self._active_stream = None
            self._active_filter = None
            self._voice_handle = 0
            self._emit_track_changed()
            return False

    def play_category(
        self,
        category: str,
        shuffle: bool = False,
        loop: bool = True,
        fade_ms: Optional[int] = None,
        keep_if_already_in_category: bool = False,
    ) -> bool:
        tracks = self.get_tracks_by_category(category)
        if not tracks:
            print(f"[MusicManager] Warning: Kategori musik '{category}' kosong atau tidak ditemukan.")
            return False

        canons = [t.name for t in tracks]
        if keep_if_already_in_category and self.current_key in canons and self.is_playing():
            return True

        self._playlist = list(canons)
        if shuffle:
            random.shuffle(self._playlist)
        self._playlist_index = 0
        self._playlist_loop = loop
        return self.play(self._playlist[0], loop=loop, fade_ms=fade_ms)

    def play_for_campaign(self, campaign_item: Dict[str, Any], fade_ms: Optional[int] = None) -> bool:
        if not isinstance(campaign_item, dict):
            return False

        schema = campaign_item.get("schema") if isinstance(campaign_item.get("schema"), dict) else {}

        for src in (schema, campaign_item):
            for key in ("Music", "BGM", "music", "bgm", "Soundtrack"):
                val = src.get(key)
                if isinstance(val, str) and val.strip():
                    if self.play(val.strip(), fade_ms=fade_ms):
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
            for k in key_candidates:
                if self.play(f"{cat}.{k}", fade_ms=fade_ms):
                    return True

        for k in key_candidates:
            if self.play(k, fade_ms=fade_ms):
                return True

        for cat in cat_candidates:
            if self.play_category(cat, shuffle=False, loop=True, fade_ms=fade_ms):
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
        engine = self._ensure_engine()
        if engine is not None and self._voice_handle and engine.is_valid_voice_handle(self._voice_handle):
            engine.set_pause(self._voice_handle, 1)
            self._is_paused = True

    def resume(self):
        engine = self._ensure_engine()
        if engine is not None and self._is_paused and self._voice_handle and engine.is_valid_voice_handle(self._voice_handle):
            engine.set_pause(self._voice_handle, 0)
            self._is_paused = False

    def is_playing(self) -> bool:
        if not self._voice_handle or self._is_paused:
            return False
        engine = self._ensure_engine()
        if engine is None:
            return False
        return bool(engine.is_valid_voice_handle(self._voice_handle))

    def get_position_sec(self) -> float:
        if not self._voice_handle:
            return 0.0
        engine = self._ensure_engine()
        if engine is None or not engine.is_valid_voice_handle(self._voice_handle):
            return 0.0
        return float(engine.get_stream_position(self._voice_handle))

    def stop(self, fade_ms: Optional[int] = None):
        fade_time = self.fade_ms if fade_ms is None else max(0, int(fade_ms))
        fade_sec = fade_time / 1000.0
        engine = self._ensure_engine()

        if engine is not None and self._voice_handle and engine.is_valid_voice_handle(self._voice_handle):
            if fade_sec > 0.0 and self._active_stream is not None:
                engine.fade_volume(self._voice_handle, 0.0, fade_sec)
                engine.schedule_stop(self._voice_handle, fade_sec)
                self._fading_streams.append((self._voice_handle, self._active_stream, self._active_filter))
            else:
                engine.stop(self._voice_handle)

        self._voice_handle = 0
        self._active_stream = None
        self._active_filter = None
        self.current_key = None
        self.current_track = None
        self._is_paused = False
        self._emit_track_changed()

    def set_volume(self, volume: float):
        self.volume = max(0.0, min(1.0, float(volume)))
        if not self._voice_handle:
            return
        engine = self._ensure_engine()
        if engine is not None and engine.is_valid_voice_handle(self._voice_handle):
            scale = self.current_track.volume_scale if self.current_track else 1.0
            engine.set_volume(self._voice_handle, max(0.0, min(1.0, self.volume * scale)))

    # ==========================================================================
    # FRAME UPDATE & NOW-PLAYING OVERLAY DELEGATION
    # ==========================================================================
    def update(self, dt: float):
        self.overlay.update(dt)
        self._cleanup_fading_streams()

        if (
            self.current_track is not None
            and not self._is_paused
            and not self._playlist_loop
            and len(self._playlist) > 1
            and self._voice_handle
        ):
            engine = self._ensure_engine()
            if engine is not None and not engine.is_valid_voice_handle(self._voice_handle):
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