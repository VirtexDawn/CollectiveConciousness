import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "collectiveconciousness"


def load_json(path: Path):
    with path.open(encoding="utf-8") as file:
        return json.load(file)


class CampaignBossContentTests(unittest.TestCase):
    def test_each_campaign_finale_has_a_distinct_boss(self):
        finales = {
            "AshfallProtocol": ("FurnaceCore", 2008),
            "EmberfallFront": ("BlackglassBastion", 2009),
            "CitadelReclamation": ("CitadelKeep", 2010),
            "LastObservatory": ("EclipseThrone", 2011),
        }
        seen_boss_ids = set()

        for campaign, (schema_name, boss_id) in finales.items():
            with self.subTest(campaign=campaign):
                schema = load_json(
                    PACKAGE / "Campaign" / campaign / "Schema" / f"{schema_name}.json"
                )
                final_roster = next(iter(schema["CombatArena"].values()))
                self.assertIn(boss_id, final_roster)
                self.assertLessEqual(len(final_roster), 6)
                self.assertNotIn(boss_id, seen_boss_ids)
                seen_boss_ids.add(boss_id)

        self.assertEqual(len(seen_boss_ids), 4)

    def test_boss_loadouts_and_ai_rotations_resolve(self):
        mobs = load_json(PACKAGE / "Database" / "Seeder" / "Units" / "Mobs.json")
        weapons = {}
        for category in ("Melee", "Ranged", "Support"):
            weapon_data = load_json(
                PACKAGE / "Database" / "Seeder" / "Weapons" / f"{category}.json"
            )
            for entry in weapon_data.values():
                info = entry.get("Information", {})
                ability_id = info.get("AbilityID", entry.get("AbilityID"))
                if ability_id is not None:
                    weapons[ability_id] = entry

        profiles = load_json(
            PACKAGE / "GameFactories" / "GameMechanic" / "EnemyAIProfiles.json"
        )
        for key in ("FurnaceOverseer", "BlackglassReaver", "CitadelBastion", "EclipseOracle"):
            with self.subTest(boss=key):
                unit = mobs[key]
                abilities = unit["Stats"]["Default"]["Abilities"]
                profile_rotation = profiles[key]["rotation"]
                self.assertTrue(abilities)
                self.assertTrue(all(ability_id in weapons for ability_id in abilities))
                self.assertTrue(all(ability_id in abilities for ability_id in profile_rotation))
                self.assertIn("Boss", unit["Information"]["Class"])


if __name__ == "__main__":
    unittest.main()
