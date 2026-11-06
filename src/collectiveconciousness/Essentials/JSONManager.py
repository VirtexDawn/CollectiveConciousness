import json
import os
from typing import Dict, Any

class JSONManager:
    """Manager khusus untuk menangani I/O operasi file JSON secara aman."""

    def __init__(self, default_filepath: str = "Configs.json"):
        self.default_filepath = default_filepath

    def load_config(self, filepath: str = None) -> Dict[str, Any]:
        """Membaca file JSON dan mengembalikan data dictionary."""
        target_path = filepath or self.default_filepath

        if not os.path.exists(target_path):
            print(f"[JSONManager] Error: File '{target_path}' tidak ditemukan!")
            return {}

        try:
            with open(target_path, "r", encoding="utf-8") as file:
                data = json.load(file)
                print(f"[JSONManager] Berhasil memuat konfigurasi dari '{target_path}'")
                return data
        except json.JSONDecodeError as e:
            print(f"[JSONManager] Error parsing JSON '{target_path}': {e}")
            return {}
        except Exception as e:
            print(f"[JSONManager] Error membaca file '{target_path}': {e}")
            return {}

    def save_config(self, data: Dict[str, Any], filepath: str = None) -> bool:
        """Menyimpan data dictionary ke file JSON."""
        target_path = filepath or self.default_filepath

        try:
            with open(target_path, "w", encoding="utf-8") as file:
                json.dump(data, file, indent=4)
                print(f"[JSONManager] Berhasil menyimpan konfigurasi ke '{target_path}'")
                return True
        except Exception as e:
            print(f"[JSONManager] Gagal menyimpan file '{target_path}': {e}")
            return False