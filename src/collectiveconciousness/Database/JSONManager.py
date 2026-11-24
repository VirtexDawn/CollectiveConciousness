import os
import copy
import json
from typing import Optional, Dict, Any, Tuple
from .Config import (
    BASE_DIR,
    PACKAGE_DIR,
    PROJECT_ROOT,
    FACTORIES_DIR,
    ASSETS_DIR,
)


class JSONManager:
    """
    Manager I/O JSON berkecepatan tinggi dengan:
    - O(1) In-Memory Cache tervalidasi otomatis via `(st_mtime_ns, st_size)`.
    - Atomic Crash-Safe Write (`tmp` -> `fsync` -> `os.replace`) agar JSON tidak pernah corrupt.
    - Resolusi path otomatis terhadap `Factories/`, `Assets/`, package root, maupun path absolut/relatif.
    - Helper dot-notation (`get_value`, `set_value`, `update_config`).
    """

    def __init__(self, default_filepath: str = "Configs.json", verbose: bool = False):
        self.default_filepath = default_filepath
        self.verbose = verbose
        self._cache: Dict[str, Tuple[int, int, Any]] = {}
        self._resolved_paths: Dict[str, str] = {}

    def resolve_filepath(self, filepath: Optional[str] = None) -> str:
        """Menemukan lokasi file JSON tanpa bergantung pada working directory saat runtime."""
        raw = (filepath or self.default_filepath or "Configs.json").strip()
        if raw in self._resolved_paths:
            cached_target = self._resolved_paths[raw]
            if os.path.exists(cached_target):
                return cached_target

        norm = os.path.normpath(raw)
        if os.path.isabs(norm):
            self._resolved_paths[raw] = norm
            return norm

        candidates = [
            os.path.abspath(norm),
            os.path.join(FACTORIES_DIR, norm),
            os.path.join(PACKAGE_DIR, norm),
            os.path.join(ASSETS_DIR, norm),
            os.path.join(BASE_DIR, norm),
            os.path.join(PROJECT_ROOT, norm),
        ]

        for cand in candidates:
            if os.path.isfile(cand):
                abs_cand = os.path.abspath(cand)
                self._resolved_paths[raw] = abs_cand
                return abs_cand

        if os.path.basename(norm) == norm and norm.lower() == "configs.json":
            default_target = os.path.join(FACTORIES_DIR, norm)
        else:
            default_target = candidates[0]

        self._resolved_paths[raw] = default_target
        return default_target

    def load_config(
        self,
        filepath: Optional[str] = None,
        default: Optional[Any] = None,
        use_cache: bool = True,
        copy_data: bool = True,
    ) -> Any:
        """Membaca file JSON dengan RAM caching berbasis mtime dan mengembalikan data aman."""
        target_path = self.resolve_filepath(filepath)
        fallback = {} if default is None else default

        try:
            st = os.stat(target_path)
        except OSError:
            if self.verbose:
                print(f"[JSONManager] Warning: File '{target_path}' tidak ditemukan.")
            return copy.deepcopy(fallback) if copy_data else fallback

        sig = (st.st_mtime_ns, st.st_size)
        if use_cache and target_path in self._cache:
            cached_mtime, cached_size, cached_data = self._cache[target_path]
            if (cached_mtime, cached_size) == sig:
                return copy.deepcopy(cached_data) if copy_data else cached_data

        try:
            with open(target_path, "r", encoding="utf-8") as file:
                data = json.load(file)
            self._cache[target_path] = (sig[0], sig[1], data)
            if self.verbose:
                print(f"[JSONManager] Memuat JSON dari '{target_path}'")
            return copy.deepcopy(data) if copy_data else data
        except json.JSONDecodeError as e:
            print(f"[JSONManager] Error parsing JSON '{target_path}': {e}")
            return copy.deepcopy(fallback) if copy_data else fallback
        except Exception as e:
            print(f"[JSONManager] Error membaca file '{target_path}': {e}")
            return copy.deepcopy(fallback) if copy_data else fallback

    def save_config(
        self,
        data: Any,
        filepath: Optional[str] = None,
        indent: int = 4,
        skip_if_unchanged: bool = True,
    ) -> bool:
        """Menyimpan data ke file JSON secara atomic (anti-corrupt) & memperbarui cache RAM."""
        target_path = self.resolve_filepath(filepath)

        if skip_if_unchanged and target_path in self._cache:
            _, _, cached_data = self._cache[target_path]
            if cached_data == data and os.path.isfile(target_path):
                return True

        parent_dir = os.path.dirname(target_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        tmp_path = f"{target_path}.tmp.{os.getpid()}"
        try:
            serialized = json.dumps(data, indent=indent, ensure_ascii=False)
            with open(tmp_path, "w", encoding="utf-8") as file:
                file.write(serialized)
                file.flush()
                os.fsync(file.fileno())

            os.replace(tmp_path, target_path)

            st = os.stat(target_path)
            self._cache[target_path] = (st.st_mtime_ns, st.st_size, copy.deepcopy(data))
            if self.verbose:
                print(f"[JSONManager] Berhasil menyimpan JSON ke '{target_path}'")
            return True
        except Exception as e:
            print(f"[JSONManager] Gagal menyimpan file '{target_path}': {e}")
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            return False

    def get_value(self, key_path: str, default: Any = None, filepath: Optional[str] = None) -> Any:
        data = self.load_config(filepath=filepath, default={}, copy_data=False)
        if not isinstance(data, dict):
            return default

        curr: Any = data
        for part in key_path.split("."):
            if isinstance(curr, dict) and part in curr:
                curr = curr[part]
            else:
                return default
        return copy.deepcopy(curr)

    def set_value(
        self,
        key_path: str,
        value: Any,
        filepath: Optional[str] = None,
        auto_save: bool = True,
    ) -> bool:
        data = self.load_config(filepath=filepath, default={}, copy_data=True)
        if not isinstance(data, dict):
            data = {}

        parts = key_path.split(".")
        curr = data
        for part in parts[:-1]:
            if not isinstance(curr.get(part), dict):
                curr[part] = {}
            curr = curr[part]
        curr[parts[-1]] = value

        return self.save_config(data, filepath=filepath) if auto_save else True

    def update_config(self, updates: Dict[str, Any], filepath: Optional[str] = None) -> bool:
        data = self.load_config(filepath=filepath, default={}, copy_data=True)
        if not isinstance(data, dict):
            data = {}
        data.update(updates)
        return self.save_config(data, filepath=filepath)

    def invalidate(self, filepath: Optional[str] = None):
        if filepath is None:
            self._cache.clear()
            self._resolved_paths.clear()
        else:
            target = self.resolve_filepath(filepath)
            self._cache.pop(target, None)

    load_json = load_config
    save_json = save_config


_SHARED_JSON_MANAGER: Optional[JSONManager] = None


def get_json_manager(default_filepath: str = "Configs.json") -> JSONManager:
    global _SHARED_JSON_MANAGER
    if _SHARED_JSON_MANAGER is None:
        _SHARED_JSON_MANAGER = JSONManager(default_filepath=default_filepath)
    return _SHARED_JSON_MANAGER