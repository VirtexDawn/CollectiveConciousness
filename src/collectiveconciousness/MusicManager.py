import io
import os
import random
from collections import OrderedDict
import pygame
from typing import Optional, Dict, List, Any

from .Database.Database import setup_database, seed_domain, read_db

# ==============================================================================
# PATHS & AUDIO CONSTANTS
# ==============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "Assets")
MUSIC_DIR = os.path.join(ASSETS_DIR, "Music")

DEFAULT_FADE_MS = 500
MAX_CACHED_TRACKS = 6  # Bounded LRU cache (hemat RAM, bebas disk I/O saat loop/toggle)

# Global LRU RAM Cache untuk menyimpan raw bytes file OGG
_MUSIC_BYTES_CACHE: "OrderedDict[str, bytes]" = OrderedDict()


def _resolve_music_path(raw_url: str) -> str:
    """
    Menyelesaikan path audio relatif terhadap `Assets/Music/` (misal 'Distrokid/Novo.ogg')
    sekaligus mendukung format lama ('Music/NIC/Calm.ogg') maupun path penuh.
    """
    normalized = raw_url.strip().replace("\\", "/").lstrip("/")

    if normalized.startswith("Assets/Music/"):
        normalized = normalized[len("Assets/Music/"):]
    elif normalized.startswith("Music/"):
        normalized = normalized[len("Music/"):]

    # Prioritas 1: Relatif di dalam src/collectiveconciousness/Assets/Music/
    music_candidate = os.path.join(MUSIC_DIR, *normalized.split("/"))
    if os.path.isfile(music_candidate):
        return music_candidate

    # Prioritas 2: Relatif di dalam src/collectiveconciousness/Assets/
    asset_candidate = os.path.join(ASSETS_DIR, *normalized.split("/"))
    if os.path.isfile(asset_candidate):
        return asset_candidate

    # Prioritas 3: Path absolut / langsung
    if os.path.isfile(raw_url):
        return os.path.abspath(raw_url)

    return music_candidate


class MusicManager:
    """
    Manager Musik Global Pygame-CE:
    - Auto-sync `Assets/Music/index.json` ke tabel SQLite `Music` saat launch jika ada perubahan.
    - Lookup O(1) lewat canonical key (`Lobby.Track_1`), short key (`Track_1`), maupun judul (`Novo`).
    - Bounded LRU OGG Bytes RAM Cache + Transisi Fade mulus.
    """

    def __init__(
        self,
        default_volume: Optional[float] = None,
        fade_ms: int = DEFAULT_FADE_MS,
        preload: bool = False,
        max_cache_tracks: int = MAX_CACHED_TRACKS,
    ):
        self.fade_ms = max(0, int(fade_ms))
        self.max_cache_tracks = max(1, int(max_cache_tracks))
        self.current_key: Optional[str] = None
        self.current_track: Optional[Dict[str, Any]] = None
        self._active_stream: Optional[io.BytesIO] = None

        # Lookup structures (O(1))
        self.tracks: Dict[str, str] = {}                         # canonical_name -> url
        self._track_records: Dict[str, Dict[str, Any]] = {}      # canonical_name -> full DB dict
        self._alias_to_canonical: Dict[str, str] = {}            # lowercase alias -> canonical_name
        self._by_category: Dict[str, List[str]] = {}             # category -> [canonical_name, ...]

        if not pygame.mixer.get_init():
            try:
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            except Exception as e:
                print(f"[MusicManager] Error init mixer: {e}")

        # Sinkronisasi index.json -> database.db on Launch (O(1) skip jika hash tidak berubah)
        setup_database()
        seed_domain("Music", force=False)
        self.reload_index()

        # Ambil volume dari Settings (Sound.Music) jika default_volume tidak diberikan eksplisit
        if default_volume is not None:
            self.volume = max(0.0, min(1.0, float(default_volume)))
        else:
            saved_music_vol = read_db("Settings", sub_domain="Sound", key="Music")
            if isinstance(saved_music_vol, (int, float)):
                self.volume = max(0.0, min(1.0, float(saved_music_vol) / 100.0))
            else:
                self.volume = 0.4

        if preload:
            self.preload_tracks()

    def reload_index(self, force_db_sync: bool = False):
        """Memuat ulang daftar musik dari Database RAM Cache ke indeks O(1) MusicManager."""
        if force_db_sync:
            seed_domain("Music", force=True)

        rows = read_db("Music")
        if not isinstance(rows, list):
            rows = []

        self.tracks.clear()
        self._track_records.clear()
        self._alias_to_canonical.clear()
        self._by_category.clear()

        for row in rows:
            canon = str(row.get("name") or "").strip()
            sub = str(row.get("sub_domain") or "").strip()
            k_name = str(row.get("key_name") or "").strip()
            title = str(row.get("title") or row.get("Name") or "").strip()
            url = str(row.get("url") or row.get("Url") or "").strip()

            if not canon or not url:
                continue

            self.tracks[canon] = url
            self._track_records[canon] = row
            self._by_category.setdefault(sub, []).append(canon)

            # Daftarkan seluruh variasi alias O(1)
            candidates = [
                canon,
                f"{sub}/{k_name}" if sub and k_name else "",
                f"{sub}{k_name}" if sub and k_name else "",
                k_name,
                title,
            ]
            for alias in candidates:
                if alias:
                    self._alias_to_canonical.setdefault(alias.lower(), canon)

        # Alias backward compatibility untuk panggilan lama 'Menu'
        if "menu" not in self._alias_to_canonical:
            if "lobby.track_2" in self._alias_to_canonical:
                self._alias_to_canonical["menu"] = self._alias_to_canonical["lobby.track_2"]
            elif self._by_category.get("Lobby"):
                self._alias_to_canonical["menu"] = self._by_category["Lobby"][0]

    def resolve_track(self, key: str) -> Optional[Dict[str, Any]]:
        """Mengembalikan metadata lengkap track dari key/alias/judul secara O(1)."""
        if not key:
            return None
        canon = self._alias_to_canonical.get(key.strip().lower())
        if canon:
            return self._track_records.get(canon)
        return None

    def get_track_info(self, key: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Mengembalikan info lagu tertentu atau lagu yang sedang diputar (`Name`, `Source`, `Url`)."""
        if key is None:
            return self.current_track
        return self.resolve_track(key)

    def get_tracks_by_category(self, category: str) -> List[Dict[str, Any]]:
        """Mengambil seluruh track dalam satu kategori (misal 'Lobby', 'Tutorial', 'Chapter_1')."""
        canons = self._by_category.get(category, [])
        return [self._track_records[c] for c in canons if c in self._track_records]

    def _get_cached_ogg_bytes(self, track_url: str) -> Optional[bytes]:
        """Mengambil raw bytes file OGG dari Bounded LRU RAM Cache atau membacanya dari disk."""
        resolved = _resolve_music_path(track_url)
        if resolved in _MUSIC_BYTES_CACHE:
            _MUSIC_BYTES_CACHE.move_to_end(resolved)
            return _MUSIC_BYTES_CACHE[resolved]

        try:
            with open(resolved, "rb") as f:
                data = f.read()
            _MUSIC_BYTES_CACHE[resolved] = data
            _MUSIC_BYTES_CACHE.move_to_end(resolved)
            while len(_MUSIC_BYTES_CACHE) > self.max_cache_tracks:
                _MUSIC_BYTES_CACHE.popitem(last=False)
            return data
        except Exception as e:
            print(f"[MusicManager] Warning: Gagal membaca file OGG '{resolved}': {e}")
            return None

    def preload_tracks(self, category: Optional[str] = None):
        """Memuat file OGG ke RAM cache (bisa difilter per kategori agar hemat memori)."""
        if category:
            targets = [t["url"] for t in self.get_tracks_by_category(category) if t.get("url")]
        else:
            targets = list(self.tracks.values())

        for track_url in targets[: self.max_cache_tracks]:
            self._get_cached_ogg_bytes(track_url)

    def clear_cache(self):
        """Membersihkan cache bytes OGG di RAM."""
        _MUSIC_BYTES_CACHE.clear()

    def play(self, key: str, loop: bool = True, fade_ms: Optional[int] = None) -> bool:
        """
        Memutar musik berdasarkan canonical key ('Lobby.Track_1'), short key ('Track_1'),
        atau judul ('Novo') dari RAM OGG Cache dengan transisi fade mulus.
        """
        if not pygame.mixer.get_init():
            return False

        track_meta = self.resolve_track(key)
        if not track_meta:
            print(f"[MusicManager] Warning: Track '{key}' tidak ditemukan di index musik!")
            return False

        canonical_key = track_meta["name"]
        if self.current_key == canonical_key and pygame.mixer.music.get_busy():
            return True

        fade_time = self.fade_ms if fade_ms is None else max(0, int(fade_ms))
        if pygame.mixer.music.get_busy() and fade_time > 0:
            pygame.mixer.music.fadeout(fade_time)

        track_url = track_meta["url"]
        try:
            ogg_bytes = self._get_cached_ogg_bytes(track_url)
            if ogg_bytes is not None:
                stream = io.BytesIO(ogg_bytes)
                try:
                    pygame.mixer.music.load(stream, namehint="ogg")
                except TypeError:
                    pygame.mixer.music.load(stream)
                self._active_stream = stream
            else:
                pygame.mixer.music.load(_resolve_music_path(track_url))
                self._active_stream = None

            pygame.mixer.music.set_volume(self.volume)
            loops_val = -1 if loop else 0
            if fade_time > 0:
                pygame.mixer.music.play(loops=loops_val, fade_ms=fade_time)
            else:
                pygame.mixer.music.play(loops=loops_val)

            self.current_key = canonical_key
            self.current_track = track_meta
            return True
        except Exception as e:
            print(f"[MusicManager] Warning: Gagal memutar '{track_url}': {e}")
            self.current_key = None
            self.current_track = None
            return False

    def play_category(self, category: str, shuffle: bool = False, loop: bool = True, fade_ms: Optional[int] = None) -> bool:
        """Memutar lagu dari kategori tertentu (misal 'Lobby' atau 'Tutorial')."""
        canons = self._by_category.get(category, [])
        if not canons:
            print(f"[MusicManager] Warning: Kategori musik '{category}' kosong atau tidak ditemukan.")
            return False

        chosen = random.choice(canons) if shuffle else canons[0]
        return self.play(chosen, loop=loop, fade_ms=fade_ms)

    def next_track(self, loop: bool = True, fade_ms: Optional[int] = None) -> bool:
        """Berpindah ke track berikutnya di dalam kategori yang sedang aktif."""
        if not self.current_track:
            return False
        sub = self.current_track.get("sub_domain", "")
        canons = self._by_category.get(sub, [])
        if not canons:
            return False
        try:
            idx = canons.index(self.current_key)
            next_canon = canons[(idx + 1) % len(canons)]
        except ValueError:
            next_canon = canons[0]
        return self.play(next_canon, loop=loop, fade_ms=fade_ms)

    def pause(self):
        if pygame.mixer.get_init() and pygame.mixer.music.get_busy():
            pygame.mixer.music.pause()

    def resume(self):
        if pygame.mixer.get_init():
            pygame.mixer.music.unpause()

    def is_playing(self) -> bool:
        return bool(pygame.mixer.get_init() and pygame.mixer.music.get_busy())

    def stop(self, fade_ms: Optional[int] = None):
        """Menghentikan musik yang sedang berjalan dengan transisi fade-out."""
        fade_time = self.fade_ms if fade_ms is None else max(0, int(fade_ms))
        if pygame.mixer.get_init() and pygame.mixer.music.get_busy():
            if fade_time > 0:
                pygame.mixer.music.fadeout(fade_time)
            else:
                pygame.mixer.music.stop()
        self.current_key = None
        self.current_track = None

    def set_volume(self, volume: float):
        """Mengatur volume musik global (range 0.0 sampai 1.0)."""
        self.volume = max(0.0, min(1.0, float(volume)))
        if pygame.mixer.get_init():
            pygame.mixer.music.set_volume(self.volume)


_SHARED_MUSIC_MANAGER: Optional[MusicManager] = None


def get_music_manager() -> MusicManager:
    """Mengembalikan instance global MusicManager."""
    global _SHARED_MUSIC_MANAGER
    if _SHARED_MUSIC_MANAGER is None:
        _SHARED_MUSIC_MANAGER = MusicManager()
    return _SHARED_MUSIC_MANAGER