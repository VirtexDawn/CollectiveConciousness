import os
import hashlib
import urllib.request
import pygame
from typing import Optional, Tuple, Dict, List, Union


class PortraitMapper:
    """Mengelola pemuatan, resolusi path/URL, caching, dan penskalaan aset gambar (Portrait, Background, & Icons)."""

    _DATABASE_DIR = os.path.dirname(os.path.abspath(__file__))
    _PACKAGE_DIR = os.path.dirname(_DATABASE_DIR)                    # .../src/collectiveconciousness
    _PROJECT_ROOT = os.path.dirname(os.path.dirname(_PACKAGE_DIR))  # .../

    SUPPORTED_EXTS: Tuple[str, ...] = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
    PORTRAIT_FILENAMES: Tuple[str, ...] = ("Portrait", "portrait")

    def __init__(self, default_dir: Optional[str] = None):
        if default_dir:
            self.default_dir = os.path.normpath(default_dir)
        else:
            self.default_dir = os.path.join(self._PACKAGE_DIR, "Assets")

        self.background_dir = os.path.join(self.default_dir, "Background")
        self.portrait_dir = os.path.join(self.default_dir, "Portrait")
        self.icons_dir = os.path.join(self.default_dir, "Icons")
        self._url_cache_dir = os.path.join(self.portrait_dir, "_url_cache")

        self.cache: Dict[str, pygame.Surface] = {}
        self._scaled_cache: Dict[Tuple[str, Tuple[int, int], bool], pygame.Surface] = {}
        self._portrait_path_cache: Dict[str, Optional[str]] = {}
        self._icon_path_cache: Dict[str, Optional[str]] = {}

    def _download_url_if_needed(self, url: str) -> Optional[str]:
        """Mengunduh gambar dari URL HTTP/HTTPS ke cache lokal jika diberikan URL web pada JSON."""
        try:
            os.makedirs(self._url_cache_dir, exist_ok=True)
            url_hash = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
            ext = os.path.splitext(url.split("?")[0])[1].lower()
            if ext not in self.SUPPORTED_EXTS:
                ext = ".jpg"
            local_file = os.path.join(self._url_cache_dir, f"{url_hash}{ext}")
            if not os.path.exists(local_file):
                urllib.request.urlretrieve(url, local_file)
            return local_file if os.path.exists(local_file) else None
        except Exception as e:
            print(f"[PortraitMapper] Warning: Gagal mengunduh Portrait URL '{url}': {e}")
            return None

    def resolve_path(self, filepath: str, subdir: Optional[str] = None) -> str:
        """
        Menyelesaikan path file aset secara fleksibel (independen terhadap CWD):
        - Mendukung path absolut, relatif terhadap project root, maupun relatif terhadap `Assets/`.
        - Otomatis memigrasikan path lama `Decals/` ke `Assets/`.
        """
        if not filepath:
            return filepath

        raw_str = filepath.strip()
        if raw_str.startswith(("http://", "https://")):
            downloaded = self._download_url_if_needed(raw_str)
            return downloaded or raw_str

        norm_slash = raw_str.replace("\\", "/")
        while norm_slash.startswith("./"):
            norm_slash = norm_slash[2:]

        if "Decals/" in norm_slash:
            rel_after_decals = norm_slash.split("Decals/", 1)[1]
            norm_slash = f"src/collectiveconciousness/Assets/{rel_after_decals}"

        candidates: List[str] = []
        clean_path = os.path.normpath(norm_slash)

        if os.path.isabs(clean_path):
            candidates.append(clean_path)
        else:
            if norm_slash.startswith("src/collectiveconciousness/"):
                rel_pkg = norm_slash[len("src/collectiveconciousness/"):]
                candidates.append(os.path.join(self._PACKAGE_DIR, os.path.normpath(rel_pkg)))
                candidates.append(os.path.join(self._PROJECT_ROOT, clean_path))
            elif norm_slash.startswith("collectiveconciousness/"):
                rel_pkg = norm_slash[len("collectiveconciousness/"):]
                candidates.append(os.path.join(self._PACKAGE_DIR, os.path.normpath(rel_pkg)))
            else:
                if subdir:
                    candidates.append(os.path.join(self.default_dir, subdir, clean_path))
                candidates.append(os.path.join(self.default_dir, clean_path))
                if not subdir:
                    candidates.append(os.path.join(self.background_dir, clean_path))
                    candidates.append(os.path.join(self.portrait_dir, clean_path))
                    candidates.append(os.path.join(self.icons_dir, clean_path))
            candidates.append(clean_path)

        for cand in candidates:
            if os.path.isfile(cand):
                return cand
            if os.path.isdir(cand):
                found_in_dir = self._find_portrait_in_folder(cand)
                if found_in_dir:
                    return found_in_dir
            base, ext = os.path.splitext(cand)
            if not ext:
                for valid_ext in self.SUPPORTED_EXTS:
                    with_ext = base + valid_ext
                    if os.path.isfile(with_ext):
                        return with_ext

        return candidates[0] if candidates else clean_path

    def _find_portrait_in_folder(self, folder_path: str) -> Optional[str]:
        """Mencari file `Portrait.jpg` (atau ekstensi gambar lain) di dalam folder unit."""
        if not os.path.isdir(folder_path):
            return None

        for base_name in self.PORTRAIT_FILENAMES:
            for ext in self.SUPPORTED_EXTS:
                candidate = os.path.join(folder_path, f"{base_name}{ext}")
                if os.path.isfile(candidate):
                    return candidate

        try:
            for entry in sorted(os.listdir(folder_path)):
                if os.path.splitext(entry)[1].lower() in self.SUPPORTED_EXTS:
                    full = os.path.join(folder_path, entry)
                    if os.path.isfile(full):
                        return full
        except OSError:
            pass
        return None

    def resolve_icon_path(self, icon_name: str) -> Optional[str]:
        """Mencari file ikon dari `src/collectiveconciousness/Assets/Icons/<icon_name>.png`."""
        if not icon_name:
            return None

        raw_name = str(icon_name).strip()
        if raw_name in self._icon_path_cache:
            cached = self._icon_path_cache[raw_name]
            if cached and os.path.isfile(cached):
                return cached

        resolved = self.resolve_path(raw_name, subdir="Icons")
        if resolved and os.path.isfile(resolved):
            self._icon_path_cache[raw_name] = resolved
            return resolved

        target_stem = os.path.splitext(os.path.basename(raw_name))[0].lower()
        if os.path.isdir(self.icons_dir):
            try:
                for entry in os.listdir(self.icons_dir):
                    stem, ext = os.path.splitext(entry)
                    if stem.lower() == target_stem and ext.lower() in self.SUPPORTED_EXTS:
                        full_path = os.path.join(self.icons_dir, entry)
                        if os.path.isfile(full_path):
                            self._icon_path_cache[raw_name] = full_path
                            return full_path
            except OSError:
                pass

        self._icon_path_cache[raw_name] = None
        return None

    def resolve_portrait_path(self, unit_or_name: Union[Dict, str]) -> Optional[str]:
        """
        Mencari file portrait unit dengan urutan prioritas:
        1. Field `"Portrait"` (atau `Information.Portrait` / `"portrait"` / `"image_path"`) dari JSON unit.
        2. Struktur folder `src/collectiveconciousness/Assets/Portrait/<NamaUnit>/Portrait.jpg`.
        3. Fallback file datar `Assets/Portrait/<NamaUnit>.jpg`.
        """
        explicit_url = ""
        unit_name = ""

        if isinstance(unit_or_name, dict):
            info = unit_or_name.get("Information") if isinstance(unit_or_name.get("Information"), dict) else {}
            explicit_url = str(
                unit_or_name.get("Portrait")
                or info.get("Portrait")
                or unit_or_name.get("portrait")
                or unit_or_name.get("image_path")
                or ""
            ).strip()
            unit_name = str(
                unit_or_name.get("Name")
                or info.get("Name")
                or unit_or_name.get("key_name")
                or unit_or_name.get("name")
                or unit_or_name.get("raw_key")
                or ""
            ).strip()
        elif isinstance(unit_or_name, str):
            raw_str = unit_or_name.strip()
            if (
                "/" in raw_str
                or "\\" in raw_str
                or raw_str.startswith(("http://", "https://"))
                or os.path.splitext(raw_str)[1].lower() in self.SUPPORTED_EXTS
            ):
                explicit_url = raw_str
            else:
                unit_name = raw_str

        cache_lookup_key = f"{explicit_url}::{unit_name}"
        if cache_lookup_key in self._portrait_path_cache:
            cached_path = self._portrait_path_cache[cache_lookup_key]
            if cached_path and os.path.isfile(cached_path):
                return cached_path

        if explicit_url:
            resolved_explicit = self.resolve_path(explicit_url, subdir="Portrait")
            if resolved_explicit and os.path.isfile(resolved_explicit):
                self._portrait_path_cache[cache_lookup_key] = resolved_explicit
                return resolved_explicit

        if unit_name and os.path.isdir(self.portrait_dir):
            variants: List[str] = [
                unit_name,
                unit_name.replace(" ", ""),
                unit_name.replace(" ", "_"),
            ]
            lower_n = unit_name.lower()
            if "shocktropper" in lower_n:
                variants.extend(["Shocktrooper", "ShockTrooper"])
            elif "shocktrooper" in lower_n:
                variants.extend(["Shocktropper", "ShockTropper"])

            for folder_name in variants:
                unit_folder = os.path.join(self.portrait_dir, folder_name)
                found = self._find_portrait_in_folder(unit_folder)
                if found:
                    self._portrait_path_cache[cache_lookup_key] = found
                    return found

            norm_targets = {v.lower().replace(" ", "").replace("_", "") for v in variants}
            try:
                for sub in os.listdir(self.portrait_dir):
                    sub_path = os.path.join(self.portrait_dir, sub)
                    if os.path.isdir(sub_path):
                        norm_sub = sub.lower().replace(" ", "").replace("_", "")
                        if norm_sub in norm_targets:
                            found = self._find_portrait_in_folder(sub_path)
                            if found:
                                self._portrait_path_cache[cache_lookup_key] = found
                                return found
            except OSError:
                pass

            for base_name in variants:
                for ext in self.SUPPORTED_EXTS:
                    flat_file = os.path.join(self.portrait_dir, f"{base_name}{ext}")
                    if os.path.isfile(flat_file):
                        self._portrait_path_cache[cache_lookup_key] = flat_file
                        return flat_file

        self._portrait_path_cache[cache_lookup_key] = None
        return None

    def load_decal(
        self,
        filepath: str,
        key: Optional[str] = None,
        use_alpha: bool = True,
        subdir: Optional[str] = None
    ) -> Optional[pygame.Surface]:
        """Memuat file gambar dari disk dan menyimpannya ke cache RAM."""
        if not filepath:
            return None

        target_path = self.resolve_path(filepath, subdir=subdir)
        cache_key = key or f"{target_path}|alpha={use_alpha}"

        if cache_key in self.cache:
            return self.cache[cache_key]

        if not os.path.isfile(target_path):
            return None

        try:
            raw_surf = pygame.image.load(target_path)
            if pygame.display.get_surface() is not None:
                surface = raw_surf.convert_alpha() if use_alpha else raw_surf.convert()
            else:
                surface = raw_surf
            self.cache[cache_key] = surface
            return surface
        except Exception as e:
            print(f"[PortraitMapper] Warning: Gagal memuat aset '{target_path}': {e}")
            return None

    def get_decal(
        self,
        key_or_path: str,
        size: Optional[Tuple[int, int]] = None,
        use_alpha: bool = True,
        subdir: Optional[str] = None,
        smooth: bool = True
    ) -> Optional[pygame.Surface]:
        """Mengambil aset gambar (dengan auto-load & scaled caching)."""
        if not key_or_path:
            return None

        target_path = self.resolve_path(key_or_path, subdir=subdir)
        base_key = f"{target_path}|alpha={use_alpha}"
        surface = self.load_decal(target_path, key=base_key, use_alpha=use_alpha)

        if surface and size:
            target_size = (max(1, int(size[0])), max(1, int(size[1])))
            if surface.get_size() == target_size:
                return surface

            scaled_key = (base_key, target_size, smooth)
            if scaled_key in self._scaled_cache:
                return self._scaled_cache[scaled_key]

            try:
                scaled = (
                    pygame.transform.smoothscale(surface, target_size)
                    if smooth else pygame.transform.scale(surface, target_size)
                )
            except ValueError:
                scaled = pygame.transform.scale(surface, target_size)

            self._scaled_cache[scaled_key] = scaled
            return scaled

        return surface

    def get_background(
        self,
        filename: str,
        size: Optional[Tuple[int, int]] = None,
        smooth: bool = True
    ) -> Optional[pygame.Surface]:
        """Memuat gambar latar dari `src/collectiveconciousness/Assets/Background`."""
        return self.get_decal(filename, size=size, use_alpha=False, subdir="Background", smooth=smooth)

    def get_icon(
        self,
        icon_name: str,
        size: Optional[Tuple[int, int]] = None,
        smooth: bool = True
    ) -> Optional[pygame.Surface]:
        """Memuat ikon UI/currency dari `src/collectiveconciousness/Assets/Icons`."""
        resolved_path = self.resolve_icon_path(icon_name)
        if not resolved_path:
            return None
        return self.get_decal(resolved_path, size=size, use_alpha=True, subdir="Icons", smooth=smooth)

    def get_portrait(
        self,
        unit_or_name: Union[Dict, str],
        size: Optional[Tuple[int, int]] = None,
        smooth: bool = True
    ) -> Optional[pygame.Surface]:
        """Memuat portrait unit dari URL JSON atau `Assets/Portrait/<NamaUnit>/Portrait.jpg`."""
        resolved_path = self.resolve_portrait_path(unit_or_name)
        if not resolved_path:
            return None
        return self.get_decal(resolved_path, size=size, use_alpha=True, subdir="Portrait", smooth=smooth)

    def clear_cache(self):
        """Pembersihan total memori cache portrait/decal, hasil scaling, dan path."""
        self.cache.clear()
        self._scaled_cache.clear()
        self._portrait_path_cache.clear()
        self._icon_path_cache.clear()


# Alias backward compatibility untuk modul lama yang mengimpor DecalManager
DecalManager = PortraitMapper

_SHARED_PORTRAIT_MAPPER: Optional[PortraitMapper] = None


def get_portrait_mapper() -> PortraitMapper:
    """Mengembalikan instance global PortraitMapper agar cache gambar terbagi di semua UI Factory."""
    global _SHARED_PORTRAIT_MAPPER
    if _SHARED_PORTRAIT_MAPPER is None:
        _SHARED_PORTRAIT_MAPPER = PortraitMapper()
    return _SHARED_PORTRAIT_MAPPER


def get_decal_manager() -> PortraitMapper:
    """Alias backward compatibility untuk get_portrait_mapper()."""
    return get_portrait_mapper()