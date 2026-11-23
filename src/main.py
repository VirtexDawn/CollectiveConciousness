from collectiveconciousness import *
import json


def print_separator(title: str):
    print(f"\n{'=' * 20} [ {title} ] {'=' * 20}")


def test_database_module():
    print_separator("1. INITIALIZING DATABASE & AUTO-SEEDER")
    # setup_database() sudah otomatis menjalankan init_db(), auto-seeder, dan preload_database()
    setup_database()

    # -------------------------------------------------------------------------
    # 2. TEST READ (UNIFIED API)
    # -------------------------------------------------------------------------
    print_separator("2. TESTING UNIFIED READ API (read_db)")

    # A. Membaca Settings
    sound_settings = read_db(domain='Settings', sub_domain='Sound')
    print("🔊 Sound Settings:", json.dumps(sound_settings, indent=2))

    # B. Membaca Profile & Loadout Player
    player_profile = read_db(domain='Player', sub_domain='Profile')
    print("👤 Player Profile:", json.dumps(player_profile, indent=2))

    player_loadout = read_db(domain='Player', sub_domain='Loadout')
    print("🎒 Player Loadout Slots:", json.dumps(player_loadout, indent=2))

    # C. Membaca Daftar Traits
    all_traits = read_db(domain='Traits')
    print(f"✨ Loaded Traits Count: {len(all_traits) if isinstance(all_traits, list) else 1}")

    # -------------------------------------------------------------------------
    # 3. TEST WRITE / UPDATE (UNIFIED API - NON-DESTRUCTIVE TEST)
    # -------------------------------------------------------------------------
    print_separator("3. TESTING UNIFIED WRITE API (write_db)")

    # A. Mengubah Setting (lalu mengembalikan nilai aslinya)
    orig_music = sound_settings.get("Music", 40) if isinstance(sound_settings, dict) else 40
    write_db(domain='Settings', sub_domain='Sound', key='Music', value=75)
    updated_sound = read_db(domain='Settings', sub_domain='Sound')
    print("🔊 Updated Sound Settings:", json.dumps(updated_sound, indent=2))
    write_db(domain='Settings', sub_domain='Sound', key='Music', value=orig_music)

    # B. Mengubah Progress Player (wajib menyertakan name='Profile')
    orig_kills = player_profile[0].get("TotalKills", 0) if isinstance(player_profile, list) and player_profile else 0
    print("Updating Player Profile (TotalKills: 25)...")
    write_db(domain='Player', name='Profile', TotalKills=25)
    updated_profile = read_db(domain='Player', sub_domain='Profile')
    print("👤 Updated Player Profile:", json.dumps(updated_profile, indent=2))
    write_db(domain='Player', name='Profile', TotalKills=orig_kills)

    # -------------------------------------------------------------------------
    # 4. TEST TRAIT LOADER & PLACEHOLDER REPLACER ([Value])
    # -------------------------------------------------------------------------
    print_separator("4. TESTING TRAIT PARSER (TraitConstruct)")

    regen_10 = TraitConstruct([1000, 10])
    print("🧬 Trait [1000, 10]:", json.dumps(regen_10, indent=2))

    # -------------------------------------------------------------------------
    # 5. TEST WEAPON CONSTRUCTOR
    # -------------------------------------------------------------------------
    print_separator("5. TESTING WEAPON CONSTRUCTOR (WeaponConstruct)")

    # A. Get Weapon by Name / Key
    machete_by_name = WeaponConstruct("Machete Combo")
    print("🗡️ Weapon by Name ('Machete Combo'):", json.dumps(machete_by_name, indent=2))

    # B. Get Weapon by AbilityID
    machete_by_id = WeaponConstruct(1000)
    print("🗡️ Weapon by AbilityID (1000):", json.dumps(machete_by_id, indent=2))

    # -------------------------------------------------------------------------
    # 6. TEST UNIT CONSTRUCTOR
    # -------------------------------------------------------------------------
    print_separator("6. TESTING UNIT CONSTRUCTOR (UnitConstruct)")

    # A. Construct Unit by Key / Name (menggabungkan Stats + Abilities + PassivesDetails)
    print("Assembling Unit: 'Warlord' (Regulus Smith)...")
    warlord = UnitConstruct("Warlord")
    print("🪖 Constructed Unit ('Warlord'):")
    print(json.dumps(warlord, indent=2))

    # B. Construct Unit by UnitID
    print("\nAssembling Unit by UnitID (1001 - Alessia Aletheia)...")
    chargeback = UnitConstruct(1001)
    print("🪖 Constructed Unit (UnitID: 1001):")
    print(json.dumps(chargeback, indent=2))

    # C. Failsafe Slot Kosong (UnitID 0 -> None)
    empty_slot = UnitConstruct(0)
    assert empty_slot is None, "UnitID 0 seharusnya mengembalikan None!"

    print_separator("ALL DATABASE TESTS PASSED SUCCESSFULLY!")


if __name__ == "__main__":
    test_database_module()
    app = UIC()
    app.run()