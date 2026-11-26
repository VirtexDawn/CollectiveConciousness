from __future__ import annotations

import argparse
import os
import sys

# Sembunyikan banner bawaan Pygame agar output terminal tetap bersih
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="collectiveconsciousness",
        description="Collective Consciousness — 2.5D Tactical Card RPG Client",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=None,
        help="Target FPS maksimal (0 = tanpa batas, mis. 144 / 240).",
    )
    parser.add_argument(
        "--vsync",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Aktifkan (--vsync) atau matikan (--no-vsync) sinkronisasi vertikal.",
    )
    parser.add_argument(
        "--test-db",
        action="store_true",
        help="Jalankan verifikasi integritas database lalu keluar.",
    )
    return parser.parse_args()


def run_database_diagnostics() -> None:
    from collectiveconciousness import (
        TraitConstruct,
        UnitConstruct,
        WeaponConstruct,
        read_db,
        setup_database,
    )

    setup_database()
    traits = read_db(domain="Traits")
    trait_count = len(traits) if isinstance(traits, list) else (1 if traits else 0)

    assert TraitConstruct([1000, 10]) is not None, "TraitConstruct gagal memuat trait 1000"
    assert WeaponConstruct(1000) is not None, "WeaponConstruct gagal memuat weapon 1000"
    assert UnitConstruct("Warlord") is not None, "UnitConstruct gagal memuat Warlord"
    assert UnitConstruct(0) is None, "UnitID 0 seharusnya mengembalikan None"

    print(f"[OK] Database verified ({trait_count} traits loaded).")


def main() -> int:
    args = _parse_args()

    if args.test_db:
        run_database_diagnostics()
        return 0

    from collectiveconciousness.UICore import UICore

    app = UICore(max_fps=args.fps, vsync=args.vsync)
    app.run()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        sys.exit(0)