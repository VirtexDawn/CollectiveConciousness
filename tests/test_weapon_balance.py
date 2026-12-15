import json
import unittest
from pathlib import Path

from collectiveconciousness.GameFactories.ActionPuzzle import PuzzleHitGrade
from collectiveconciousness.GameFactories.GameMechanic import (
    ActionExecutionStep,
    CombatResolver,
    LoadoutCardData,
)
from collectiveconciousness.WorldFactories.WorldConstruct import StageActor, WorldConstruct


WEAPONS_ROOT = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "collectiveconciousness"
    / "Database"
    / "Seeder"
    / "Weapons"
)


class WeaponBalanceTests(unittest.TestCase):
    @staticmethod
    def _perfect_damage(weapon, armor):
        source = StageActor(
            actor_id="player",
            unit_key="player",
            name="Player",
            faction="player",
            x=-1,
            y=0,
            z=0,
            hp=100,
            max_hp=100,
        )
        target = StageActor(
            actor_id="enemy",
            unit_key="enemy",
            name="Enemy",
            faction="enemy",
            x=1,
            y=0,
            z=0,
            hp=1000,
            max_hp=1000,
            armor=armor,
        )
        world = WorldConstruct(actors=[source, target])
        card = LoadoutCardData(
            ability_id=weapon["Information"]["AbilityID"],
            name=weapon["Information"]["Name"],
            category="Ranged",
            cost=weapon["Stats"]["Cost"],
            damage=weapon["Stats"]["Damage"],
            penetration=weapon["Stats"]["Penetration"],
            iteration=weapon["Stats"]["Iteration"],
            stat_line="",
            description="",
            target_label="ENEMY",
            raw_targets=["Enemy"],
        )
        step = ActionExecutionStep(
            source.actor_id,
            0,
            card,
            [target.actor_id],
            total_iterations=card.iteration,
        )
        for iteration in range(1, card.iteration + 1):
            CombatResolver.resolve_iteration(
                world,
                step,
                iteration,
                hit_grade=PuzzleHitGrade.PERFECT,
            )
        return 1000 - target.hp

    def test_multi_iteration_weapons_have_higher_raw_ceiling_than_marksman_rifle(self):
        ranged = json.loads((WEAPONS_ROOT / "Ranged.json").read_text(encoding="utf-8"))
        melee = json.loads((WEAPONS_ROOT / "Melee.json").read_text(encoding="utf-8"))
        marksman = ranged["MarksmanRifle"]["Stats"]
        marksman_ceiling = marksman["Damage"] * marksman["Iteration"]

        damage_weapons = {
            **melee,
            **{
                key: value
                for key, value in ranged.items()
                if key != "IncendiaryGrenade"
            },
        }
        for name, weapon in damage_weapons.items():
            stats = weapon["Stats"]
            if stats["Iteration"] > 1:
                with self.subTest(weapon=name):
                    self.assertGreater(
                        stats["Damage"] * stats["Iteration"],
                        marksman_ceiling,
                    )

        self.assertEqual(marksman["Iteration"], 1)
        self.assertEqual(ranged["AK47"]["Stats"]["Damage"] * ranged["AK47"]["Stats"]["Iteration"], 48)
        self.assertEqual(ranged["LMG"]["Stats"]["Damage"] * ranged["LMG"]["Stats"]["Iteration"], 30)

    def test_burst_weapons_outdamage_marksman_ceiling_across_enemy_armor(self):
        ranged = json.loads((WEAPONS_ROOT / "Ranged.json").read_text(encoding="utf-8"))
        for armor in (0, 2, 4, 6):
            marksman_damage = self._perfect_damage(ranged["MarksmanRifle"], armor)
            for name in ("AK47", "LMG"):
                with self.subTest(armor=armor, weapon=name):
                    self.assertGreater(
                        self._perfect_damage(ranged[name], armor),
                        marksman_damage,
                    )


if __name__ == "__main__":
    unittest.main()
