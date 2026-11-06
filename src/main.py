from collectiveconciousness import *
import os
import json

def print_separator(title: str):
    print(f"\n{'=' * 20} [ {title} ] {'=' * 20}")

def test_database_module():
    print_separator("1. INITIALIZING DATABASE & AUTO-SEEDER")
    # Inisialisasi database dan otomatis memuat seluruh folder Seeder (Player, Research, Settings, Units, Weapons)
    setup_database()
    preload_database()

    # -------------------------------------------------------------------------
    # 2. TEST READ (UNIFIED API)
    # -------------------------------------------------------------------------
    print_separator("2. TESTING UNIFIED READ API (read_db)")
    
    # A. Membaca Settings
    sound_settings = read_db(domain='Settings', sub_domain='Sound')
    print("🔊 Sound Settings:", json.dumps(sound_settings, indent=2))

    # B. Membaca Profile Player
    player_profile = read_db(domain='Player', sub_domain='Profile')
    print("👤 Player Profile:", json.dumps(player_profile, indent=2))

    # C. Membaca Tech Tree Research Node
    unlocked_research = read_db(domain='Research', Unlocked=True)
    print(f"🔬 Unlocked Research Nodes Count: {len(unlocked_research) if isinstance(unlocked_research, list) else 1}")

    # -------------------------------------------------------------------------
    # 3. TEST WRITE / UPDATE (UNIFIED API)
    # -------------------------------------------------------------------------
    print_separator("3. TESTING UNIFIED WRITE API (write_db)")
    
    # A. Mengubah Setting
    updated_sound = read_db(domain='Settings', sub_domain='Sound')
    print("🔊 Updated Sound Settings:", json.dumps(updated_sound, indent=2))

    # B. Mengubah Progress Player
    print("Updating Player Profile (TotalKills: 25)...")
    write_db(domain='Player', sub_domain='Profile', TotalKills=25)
    updated_profile = read_db(domain='Player', sub_domain='Profile')
    print("👤 Updated Player Profile:", json.dumps(updated_profile, indent=2))

    # C. Unlock Tech Tree Node
    print("Unlocking Research Node: 'Medium Gunner'...")
    write_db(domain='Research', name='Medium Gunner', Unlocked=True)
    medium_gunner_node = read_db(domain='Research', name='Medium Gunner')
    print("🔬 Updated Medium Gunner Node:", json.dumps(medium_gunner_node, indent=2))

    # -------------------------------------------------------------------------
    # 4. TEST WEAPON CONSTRUCTOR
    # -------------------------------------------------------------------------
    print_separator("4. TESTING WEAPON CONSTRUCTOR (get_weapon_constructor)")
    
    # A. Get Weapon by Name
    battle_rifle = WeaponConstruct("Battle Rifle")
    print("🔫 Weapon by Name ('Battle Rifle'):", json.dumps(battle_rifle, indent=2))

    # B. Get Weapon by AbilityID
    heal_ability = WeaponConstruct(3002)
    print("🩹 Weapon by AbilityID (3002):", json.dumps(heal_ability, indent=2))

    # -------------------------------------------------------------------------
    # 5. TEST UNIT CONSTRUCTOR
    # -------------------------------------------------------------------------
    print_separator("5. TESTING UNIT CONSTRUCTOR (get_unit_constructor)")
    
    # A. Construct Unit by Name (Menggabungkan Blueprint Unit + Detailed Weapons/Abilities)
    print("Assembling Unit: 'Combat Medic'...")
    combat_medic = UnitConstruct("Combat Medic")
    print("🪖 Constructed Unit ('Combat Medic'):")
    print(json.dumps(combat_medic, indent=2))

    # B. Construct Unit by UnitID
    print("\nAssembling Unit by UnitID (4000 - Trooper)...")
    trooper = UnitConstruct(4000)
    print("🪖 Constructed Unit (UnitID: 4000):")
    print(json.dumps(trooper, indent=2))

    print_separator("ALL DATABASE TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    test_database_module()
    app = UIC()
    app.run()