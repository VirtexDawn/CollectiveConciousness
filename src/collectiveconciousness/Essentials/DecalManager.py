import os
import pygame
from typing import Optional, Tuple, Dict


class DecalManager:
    """Mengelola pemuatan, pemrosesan, caching, dan penskalaan decal/gambar background & UI."""

    def __init__(self, default_dir: str = "src/collectiveconciousness/Assets/Decals"):
        self.default_dir = default_dir
        self.cache: Dict[str, pygame.Surface] = {}

    def load_decal(self, filepath: str, key: Optional[str] = None, use_alpha: bool = True) -> Optional[pygame.Surface]:
        """
        Memuat file gambar dari jalur file.
        Jika key tidak dispesifikasikan, filepath akan digunakan sebagai key cache.
        """
        cache_key = key or filepath

        # Ambil dari cache jika sudah pernah dimuat
        if cache_key in self.cache:
            return self.cache[cache_key]

        # Tentukan lokasi relatif atau absolut
        target_path = filepath if os.path.isabs(filepath) else os.path.join(self.default_dir, filepath)
        
        # Coba lokasi langsung jika join default_dir tidak ketemu
        if not os.path.exists(target_path) and os.path.exists(filepath):
            target_path = filepath

        try:
            raw_surf = pygame.image.load(target_path)
            # Konversi format piksel agar rendering cepat di Pygame-CE
            surface = raw_surf.convert_alpha() if use_alpha else raw_surf.convert()
            self.cache[cache_key] = surface
            return surface
        except Exception as e:
            print(f"[DecalManager] Warning: Gagal memuat file decal '{target_path}': {e}")
            return None

    def get_decal(
        self,
        key_or_path: str,
        size: Optional[Tuple[int, int]] = None,
        use_alpha: bool = True
    ) -> Optional[pygame.Surface]:
        """
        Mengambil decal yang tersimpan. Jika belum ada di cache, akan dimuat otomatis.
        Dapat opsional di-scale ke ukuran `(width, height)`.
        """
        surface = self.load_decal(key_or_path, key=key_or_path, use_alpha=use_alpha)

        if surface and size:
            return pygame.transform.scale(surface, size)

        return surface

    def clear_cache(self):
        """Pembersihan total memori cache decal."""
        self.cache.clear()