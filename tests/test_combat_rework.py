import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

import pygame

from collectiveconciousness.GameFactories.ActionPuzzle import ActionPuzzleController
from collectiveconciousness.GameFactories.GameMechanic import (
    ActionExecutionStep,
    ActionTimeline,
    CombatResolver,
    CombatState,
    ConfirmedAction,
    DodgePromptController,
    EnemyCombatAI,
    LoadoutCardData,
    LoadoutService,
    TargetSelector,
    TurnEconomy,
)
from collectiveconciousness.GameFactories.IngameRenderer import IngameRenderer
from collectiveconciousness.WorldFactories.WorldConstruct import StageActor, WorldConstruct
from collectiveconciousness.WorldFactories.WorldRenderer import WorldRenderer


class _EmptyLoadoutService(LoadoutService):
    def __init__(self, cards=None):
        self.cards = cards or []

    def compute_squad_energy_generation(self, _world: WorldConstruct) -> int:
        return 0

    def get_unit_energy_generation(self, _actor: StageActor | None) -> int:
        return 0

    def get_character_loadout(self, _actor: StageActor | None) -> list[LoadoutCardData]:
        return self.cards


def _actor(actor_id, faction, x, hp=100, armor=0, traits=None, attack=10):
    return StageActor(
        actor_id=actor_id,
        unit_key=actor_id,
        name=actor_id.upper(),
        faction=faction,
        x=x,
        y=0,
        z=0,
        hp=hp,
        max_hp=100,
        armor=armor,
        traits=traits or [],
        attack=attack,
    )


def _card(category, targets, damage=10, traits=None, effect_type="damage"):
    return LoadoutCardData(
        ability_id=1,
        name="Test Ability",
        category=category,
        cost=0,
        damage=damage,
        penetration=0,
        iteration=1,
        stat_line="TEST",
        description="",
        target_label=" / ".join(targets),
        raw_targets=targets,
        traits=traits or [],
        effect_type=effect_type,
    )


class CombatReworkTests(unittest.TestCase):
    def setUp(self):
        self.player = _actor("player", "player", -2)
        self.ally = _actor("ally", "player", -1, hp=50)
        self.front_enemy = _actor("enemy-front", "enemy", 1)
        self.back_enemy = _actor("enemy-back", "enemy", 3)
        self.world = WorldConstruct(
            actors=[self.player, self.ally, self.front_enemy, self.back_enemy],
            selected_actor_id=self.player.actor_id,
        )

    def test_ally_and_self_targets_include_other_allies(self):
        card = _card("Support", ["Ally", "Self"], effect_type="heal")

        self.assertEqual(TargetSelector.resolve_scope(card), "ALLY")
        self.assertEqual(
            {actor.actor_id for actor in TargetSelector.get_valid_targets(self.world, self.player, card)},
            {"player", "ally"},
        )

    def test_frontline_trait_and_target_any_control_melee_targeting(self):
        frontline_card = _card("Ranged", ["Enemy"], traits=[(3000, 1)])
        any_target_card = _card("Melee", ["Enemy"], traits=["Target-Any"])

        frontline_ids = {
            actor.actor_id
            for actor in TargetSelector.get_valid_targets(self.world, self.player, frontline_card)
        }
        all_ids = {
            actor.actor_id
            for actor in TargetSelector.get_valid_targets(self.world, self.player, any_target_card)
        }
        self.assertEqual(frontline_ids, {"enemy-front"})
        self.assertEqual(all_ids, {"enemy-front", "enemy-back"})

    def test_character_frontline_trait_restricts_hostile_targets(self):
        self.player.traits = [(3000, 1)]
        card = _card("Ranged", ["Enemy"])

        targets = TargetSelector.get_valid_targets(self.world, self.player, card)

        self.assertEqual([actor.actor_id for actor in targets], ["enemy-front"])

    def test_healing_restores_hp_without_granting_guard(self):
        self.ally.guard = 7
        card = _card("Support", ["Ally", "Self"], damage=25, effect_type="heal")
        step = ActionExecutionStep("player", 0, card, ["ally"], total_iterations=1)

        events = CombatResolver.resolve_iteration(self.world, step, 1)

        self.assertEqual(self.ally.hp, 75)
        self.assertEqual(self.ally.guard, 7)
        self.assertEqual(events[0].event_type, "heal")

    def test_self_only_card_cannot_resolve_to_another_ally(self):
        card = _card("Support", ["Self"], damage=30, effect_type="guard")
        step = ActionExecutionStep("player", 0, card, ["ally"], total_iterations=1)

        targets = CombatResolver.resolve_step_targets(self.world, step)

        self.assertEqual([actor.actor_id for actor in targets], ["player"])

    def test_guard_effect_is_separate_from_healing(self):
        card = _card("Support", ["Self"], damage=30, effect_type="guard")
        step = ActionExecutionStep("player", 0, card, ["player"], total_iterations=1)

        events = CombatResolver.resolve_iteration(self.world, step, 1)

        self.assertEqual(self.player.hp, 100)
        self.assertEqual(self.player.guard, 30)
        self.assertEqual(events[0].event_type, "guard")

    def test_suppression_trait_applies_one_turn_stun(self):
        card = _card("Ranged", ["Enemy"], traits=[(2000, 100)])
        step = ActionExecutionStep("player", 0, card, ["enemy-front"], total_iterations=1)
        state = CombatState()

        with patch("collectiveconciousness.GameFactories.GameMechanic.CombatResolver.random.random", return_value=0):
            events = CombatResolver.resolve_iteration(self.world, step, 1, state=state)

        self.assertEqual(state.status_effects["enemy-front"][0].effect_type, "stun")
        self.assertTrue(any(event.event_type == "status" for event in events))

    def test_character_suppression_trait_applies_stun(self):
        self.player.traits = [(2000, 100)]
        card = _card("Ranged", ["Enemy"])
        step = ActionExecutionStep("player", 0, card, ["enemy-front"], total_iterations=1)
        state = CombatState()

        with patch("collectiveconciousness.GameFactories.GameMechanic.CombatResolver.random.random", return_value=0):
            CombatResolver.resolve_iteration(self.world, step, 1, state=state)

        self.assertEqual(state.status_effects["enemy-front"][0].effect_type, "stun")

    def test_weapon_dot_applies_once_and_ticks_at_the_target_faction_turn(self):
        card = _card("Ranged", ["Enemy"], damage=5)
        card.status_effect_type = "dot"
        card.status_effect_damage = 4
        card.status_effect_duration = 2
        card.iteration = 3
        step = ActionExecutionStep(
            "enemy-front", 0, card, ["player"], total_iterations=3
        )
        state = CombatState()

        CombatResolver.resolve_iteration(self.world, step, 1, state=state)
        CombatResolver.resolve_iteration(self.world, step, 2, state=state)

        effects = state.status_effects["player"]
        self.assertEqual(len(effects), 1)
        self.assertEqual(effects[0].effect_type, "dot")
        self.assertEqual(effects[0].amount, 4)
        self.assertEqual(effects[0].remaining_turns, 2)

        mechanic = TurnEconomy(state=state, loadout_service=_EmptyLoadoutService())
        mechanic.start_player_turn(self.world)

        self.assertEqual(self.player.hp, 86)
        self.assertEqual(effects[0].remaining_turns, 1)
        self.assertTrue(any("DOT -4" in message for message in state.combat_log))

    def test_reapplying_dot_from_same_source_refreshes_instead_of_stacking(self):
        state = CombatState()
        state.apply_status_effect("player", "dot", 4, 2, "enemy-front")
        state.apply_status_effect("player", "dot", 3, 3, "enemy-front")

        effects = state.status_effects["player"]
        self.assertEqual(len(effects), 1)
        self.assertEqual(effects[0].amount, 4)
        self.assertEqual(effects[0].remaining_turns, 3)

    def test_dot_hot_and_character_regen_tick_at_faction_turn_start(self):
        self.player.hp = 50
        self.player.traits = [(1000, 20)]
        state = CombatState()
        mechanic = TurnEconomy(state=state, loadout_service=_EmptyLoadoutService())
        mechanic.apply_status_effect("player", "dot", 5, 2)
        mechanic.apply_status_effect("player", "hot", 10, 2)

        mechanic.start_player_turn(self.world)

        self.assertEqual(self.player.hp, 75)
        self.assertEqual(state.status_effects["player"][0].remaining_turns, 1)
        self.assertEqual(state.status_effects["player"][1].remaining_turns, 1)
        self.assertTrue(any("DOT" in message for message in state.combat_log))
        self.assertTrue(any("HOT" in message for message in state.combat_log))
        self.assertTrue(any("REGEN" in message for message in state.combat_log))

    def test_weapon_regen_trait_stacks_with_character_regen(self):
        self.player.hp = 50
        self.player.traits = [(1000, 20)]
        weapon = _card("Melee", ["Enemy"], traits=[(1000, 10)])
        mechanic = TurnEconomy(
            state=CombatState(),
            loadout_service=_EmptyLoadoutService([weapon]),
        )

        mechanic.start_player_turn(self.world)

        self.assertEqual(self.player.hp, 80)

    def test_damage_over_time_does_not_allow_a_later_hot_to_revive(self):
        self.player.hp = 5
        state = CombatState()
        mechanic = TurnEconomy(state=state, loadout_service=_EmptyLoadoutService())
        mechanic.apply_status_effect("player", "dot", 5, 1)
        mechanic.apply_status_effect("player", "hot", 20, 1)

        mechanic.start_player_turn(self.world)

        self.assertEqual(self.player.hp, 0)
        self.assertNotIn("player", state.status_effects)

    def test_enemy_phase_executes_basic_attacks_and_advances_turn(self):
        self.world.actors = [self.player, self.front_enemy]
        self.front_enemy.x = 2
        state = CombatState()
        mechanic = TurnEconomy(state=state, loadout_service=_EmptyLoadoutService())

        mechanic.advance_phase(self.world)
        self.assertEqual(state.phase_label, "ENEMY PHASE")
        self.assertIsNotNone(state.active_step)
        self.assertEqual(state.active_step.actor_id, "enemy-front")

        for _ in range(20):
            mechanic.update(0.5, self.world)

        self.assertLess(self.player.hp, 100)
        self.assertEqual(state.phase_label, "PLAYER PHASE")
        self.assertEqual(state.turn_number, 2)

    def test_enemy_ai_uses_hp_rule_then_rotates_armaments(self):
        medkit = _card("Support", ["Ally", "Self"], damage=30, effect_type="heal")
        medkit.ability_id = 3000
        machete = _card("Melee", ["Enemy"])
        machete.ability_id = 1000
        smg = _card("Ranged", ["Enemy"])
        smg.ability_id = 2000
        enemy = _actor("rogue", "enemy", 2, hp=40)
        enemy.unit_key = "Rogue"
        ally = _actor("wounded", "enemy", 3, hp=25)
        world = WorldConstruct(actors=[self.player, enemy, ally])
        ai = EnemyCombatAI()

        chosen, target = ai.choose_action(enemy, world, [medkit, machete, smg])
        self.assertEqual(chosen.ability_id, 3000)
        self.assertEqual(target.actor_id, "wounded")

        enemy.hp = 80
        first, _ = ai.choose_action(enemy, world, [medkit, machete, smg])
        second, _ = ai.choose_action(enemy, world, [medkit, machete, smg])
        self.assertEqual([first.ability_id, second.ability_id], [2000, 1000])

    def test_enemy_ai_rotation_includes_new_loadout_abilities(self):
        enemy = _actor("rookie", "enemy", 2)
        enemy.unit_key = "Rookie"
        world = WorldConstruct(actors=[self.player, enemy])
        weapons = [_card("Ranged", ["Enemy"]) for _ in range(3)]
        for weapon, ability_id in zip(weapons, (1000, 2000, 3000)):
            weapon.ability_id = ability_id
        ai = EnemyCombatAI(profiles={"Rookie": {"rotation": [1000]}})

        choices = [
            ai.choose_action(enemy, world, weapons)[0].ability_id
            for _ in range(4)
        ]

        self.assertEqual(choices, [1000, 2000, 3000, 1000])

    def test_skipping_player_phase_retracts_tarot_card_row(self):
        renderer = IngameRenderer.__new__(IngameRenderer)
        renderer.hud = Mock()
        renderer._trigger_phase_announcement = Mock()
        mechanic = TurnEconomy(loadout_service=_EmptyLoadoutService())
        mechanic.on_phase_changed = renderer._on_phase_changed

        mechanic.advance_phase(self.world)

        self.assertEqual(mechanic.state.phase_label, "ENEMY PHASE")
        renderer.hud.set_tarot_cards_retracted.assert_called_once_with(True)

    def test_dodge_windows_scale_damage_and_expire_as_a_miss(self):
        prompt = DodgePromptController()
        prompt.start(self.front_enemy, self.player)
        prompt.update(DodgePromptController.DURATION * 0.75)
        self.assertEqual(prompt.submit(), "PERFECT")
        self.assertEqual(DodgePromptController.damage_multiplier("PERFECT"), 0.25)
        self.assertEqual(DodgePromptController.damage_multiplier("MISS"), 1.0)

        prompt.finish()
        prompt.start(self.front_enemy, self.player)
        self.assertEqual(prompt.update(DodgePromptController.DURATION), "MISS")

    def test_direct_dodge_waits_for_each_ring_before_starting_the_next(self):
        prompt = DodgePromptController()
        prompt.start(
            self.front_enemy,
            self.player,
            total_hits=4,
            ability_name="SMG Burst",
            puzzle_type="DirectPrecision",
        )

        self.assertLess(prompt.active_duration, prompt.DURATION)
        prompt.update(prompt.active_duration * 0.75)
        self.assertEqual(prompt.submit(), "PERFECT")
        self.assertFalse(prompt.active)

        prompt.update(ActionTimeline.HIT_INTERVAL)
        self.assertTrue(prompt.start_hit(2))
        self.assertEqual(prompt.elapsed, 0.0)

    def test_direct_puzzle_engine_starts_each_ring_after_previous_resolves(self):
        puzzle = ActionPuzzleController()
        session = puzzle.start_session(
            "DirectPrecision",
            "Burst",
            "enemy",
            ["player"],
            iterations=3,
        )
        self.assertIsNotNone(session)

        for _ in range(10):
            puzzle.update(0.05)

        self.assertAlmostEqual(session.ring_cycle_duration, 1.0)
        self.assertAlmostEqual(session.ring_progress, 0.50)
        session.ring_progress = (puzzle.RING_START_SCALE - puzzle.RING_TARGET_SCALE) / (
            puzzle.RING_START_SCALE - puzzle.RING_END_SCALE
        )
        puzzle.submit_input()
        puzzle.update(0.0)
        self.assertEqual(session.active_node_idx, 1)
        self.assertAlmostEqual(session.ring_progress, 0.0)

    def test_stabilize_catch_flashes_are_shorter_in_both_engines(self):
        puzzle = ActionPuzzleController()
        session = puzzle.start_session(
            "StabilizePrecision",
            "Stabilize",
            "enemy",
            ["player"],
            iterations=1,
        )
        self.assertIsNotNone(session)
        puzzle.set_pointer_pos(session.nodes[0].nx, session.nodes[0].ny)
        puzzle.update(0.01)
        self.assertAlmostEqual(session.stabilize_catch_flash, 0.12)

        dodge = DodgePromptController()
        dodge.start(
            self.front_enemy,
            self.player,
            ability_name="AK47",
            puzzle_type="StabilizePrecision",
        )
        dodge.set_pointer_pos(dodge.stabilize_node_nx, dodge.stabilize_node_ny)
        dodge.update(0.01)
        self.assertAlmostEqual(dodge.stabilize_catch_flash, 0.11)

    def test_enemy_attack_dodge_mitigates_every_hit_in_the_combo(self):
        card = _card("Ranged", ["Enemy"], damage=20)
        card.iteration = 2
        state = CombatState()
        state.confirmed_actions["enemy-front"] = ConfirmedAction(
            actor_id="enemy-front",
            ability_idx=0,
            card=card,
            target_ids=["player"],
            order_index=1,
        )
        prompt = DodgePromptController()
        timeline = ActionTimeline(dodge_prompt=prompt)
        timeline.start(state, self.world)
        timeline.update(ActionTimeline.WINDUP_DURATION, state, self.world)

        self.assertTrue(prompt.active)
        prompt.update(prompt.active_duration * 0.75)
        self.assertEqual(prompt.submit(), "PERFECT")
        timeline.update(0.0, state, self.world)
        timeline.update(ActionTimeline.HIT_INTERVAL, state, self.world)
        self.assertTrue(prompt.active)
        self.assertEqual(prompt.current_hit, 2)
        prompt.update(prompt.active_duration * 0.75)
        self.assertEqual(prompt.submit(), "PERFECT")
        timeline.update(0.0, state, self.world)

        self.assertEqual(self.player.hp, 90)

    def test_three_hit_enemy_combo_resolves_each_dodge_grade_independently(self):
        card = _card("Ranged", ["Enemy"], damage=20)
        card.iteration = 3
        state = CombatState()
        state.confirmed_actions["enemy-front"] = ConfirmedAction(
            actor_id="enemy-front",
            ability_idx=0,
            card=card,
            target_ids=["player"],
            order_index=1,
        )
        prompt = DodgePromptController()
        timeline = ActionTimeline(dodge_prompt=prompt)
        timeline.start(state, self.world)
        timeline.update(ActionTimeline.WINDUP_DURATION, state, self.world)

        for hit_number in range(1, 4):
            self.assertTrue(prompt.active)
            self.assertEqual(prompt.current_hit, hit_number)
            hit_progress = (0.75, 0.65, 0.0)[hit_number - 1]
            if hit_progress:
                prompt.update(prompt.active_duration * hit_progress)
            expected_grade = ("PERFECT", "GOOD", "MISS")[hit_number - 1]
            self.assertEqual(prompt.submit(), expected_grade)
            timeline.update(0.0, state, self.world)
            if hit_number < 3:
                timeline.update(ActionTimeline.HIT_INTERVAL, state, self.world)

        self.assertEqual(len(prompt.grades), 3)
        self.assertEqual(prompt.grades, ["PERFECT", "GOOD", "MISS"])
        self.assertEqual(self.player.hp, 64)
        self.assertEqual(prompt.puzzle_type, "DirectPrecision")

    def test_dodge_prompt_routes_each_weapon_to_distinct_puzzle_type(self):
        prompt = DodgePromptController()
        prompt.start(self.front_enemy, self.player, ability_name="Machete Slash", category="Melee")
        self.assertEqual(prompt.puzzle_type, "LinePrecision")
        prompt.finish()

        prompt.start(self.front_enemy, self.player, ability_name="SMG Burst", category="Ranged")
        self.assertEqual(prompt.puzzle_type, "DirectPrecision")
        prompt.finish()

        prompt.start(self.front_enemy, self.player, ability_name="Katana", puzzle_type="CutPrecision")
        self.assertEqual(prompt.puzzle_type, "CutPrecision")
        prompt.finish()

        prompt.start(self.front_enemy, self.player, ability_name="Psychic Pulse", puzzle_type="StabilizePrecision")
        self.assertEqual(prompt.puzzle_type, "StabilizePrecision")
        prompt.finish()

    def test_cut_and_stabilize_dodge_use_unique_mechanics(self):
        # CutPrecision: Catmull-Rom spline + head approach + pointer follow
        cut_prompt = DodgePromptController()
        cut_prompt.start(self.front_enemy, self.player, total_hits=3, ability_name="Katana", puzzle_type="CutPrecision")
        self.assertGreater(len(cut_prompt.slider_points), 10)
        head_pt = cut_prompt.slider_points[0]
        cut_prompt.set_pointer_pos(head_pt[0], head_pt[1])
        cut_prompt.update(cut_prompt.slider_head_duration)
        self.assertEqual(cut_prompt.submit(), "PERFECT")

        cut_prompt.update(0.0)
        cut_prompt.start_hit(2)
        cut_prompt.set_hold_input(True)
        node2_pt = cut_prompt.sample_slider_point(cut_prompt.slider_node_t[1])
        cut_prompt.set_pointer_pos(node2_pt[0], node2_pt[1])
        g2 = None
        for _ in range(30):
            g2 = cut_prompt.update(0.05)
            if g2 is not None:
                break
        self.assertEqual(g2, "PERFECT")
        cut_prompt.finish()

        # StabilizePrecision: 2D mouse catcher arena intercept
        stab_prompt = DodgePromptController()
        stab_prompt.start(self.front_enemy, self.player, total_hits=2, ability_name="AK47", puzzle_type="StabilizePrecision")
        self.assertIsNone(stab_prompt.submit())  # Mouse-driven, SPACE does not resolve
        stab_prompt.set_pointer_pos(stab_prompt.stabilize_node_nx, stab_prompt.stabilize_node_ny)
        self.assertEqual(stab_prompt.update(0.02), "PERFECT")
        stab_prompt.finish()

    def test_player_attack_does_not_open_an_incoming_dodge_prompt(self):
        card = _card("Ranged", ["Enemy"], damage=20)
        state = CombatState()
        state.confirmed_actions["player"] = ConfirmedAction(
            actor_id="player",
            ability_idx=0,
            card=card,
            target_ids=["enemy-front"],
            order_index=1,
        )
        prompt = DodgePromptController()
        timeline = ActionTimeline(dodge_prompt=prompt)
        timeline.start(state, self.world)

        timeline.update(ActionTimeline.WINDUP_DURATION, state, self.world)

        self.assertFalse(prompt.active)

    def test_space_confirms_player_action_when_no_prompt_is_active(self):
        renderer = IngameRenderer.__new__(IngameRenderer)
        renderer.world_renderer = SimpleNamespace(world=SimpleNamespace(mode="combat"))
        renderer.mechanic = Mock()
        renderer.mechanic.state = SimpleNamespace(
            target_selection=SimpleNamespace(),
            phase_label="PLAYER PHASE",
        )
        renderer.mechanic.is_puzzle_active.return_value = False
        renderer.mechanic.is_dodge_prompt_active.return_value = False
        renderer.hud = Mock()
        renderer.is_paused = False
        renderer._hud_dirty = False
        renderer._play_action_sfx = Mock()
        renderer._handle_main_tarot_click = Mock()

        handled = renderer._handle_keydown(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE)
        )

        self.assertTrue(handled)
        renderer._handle_main_tarot_click.assert_called_once_with()
        renderer.mechanic.submit_puzzle_input.assert_not_called()

    def test_space_submits_attack_puzzle_without_confirming_another_action(self):
        renderer = IngameRenderer.__new__(IngameRenderer)
        renderer.world_renderer = SimpleNamespace(world=SimpleNamespace(mode="combat"))
        renderer.mechanic = Mock()
        renderer.mechanic.state = SimpleNamespace(
            target_selection=SimpleNamespace(),
            active_step=None,
            phase_label="PLAYER PHASE",
        )
        renderer.mechanic.is_dodge_prompt_active.return_value = False
        renderer.mechanic.is_puzzle_active.return_value = True
        renderer.mechanic.puzzle_controller.active_session = None
        renderer.mechanic.submit_puzzle_input.return_value = "GOOD"
        renderer.hud = Mock()
        renderer.is_paused = False
        renderer._hud_dirty = False
        renderer._play_action_sfx = Mock()
        renderer._handle_main_tarot_click = Mock()

        handled = renderer._handle_keydown(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE)
        )

        self.assertTrue(handled)
        renderer._handle_main_tarot_click.assert_not_called()
        renderer.mechanic.submit_puzzle_input.assert_called_once_with()


class VictoryFlowTests(unittest.TestCase):
    def test_defeated_enemies_advance_to_the_next_combat_wave(self):
        renderer = object.__new__(WorldRenderer)
        renderer.world = SimpleNamespace(
            mode="combat",
            map_id=42,
            metadata={"Waves": [[2000], [2001]], "WaveIndex": 0},
        )
        renderer._current_map_ref = None
        renderer._current_wave_index = 0
        renderer._saved_exploration_state = None
        renderer.load_map = Mock()

        continued = WorldRenderer.complete_active_combat(renderer)

        self.assertTrue(continued)
        renderer.load_map.assert_called_once_with(42, wave_index=1)

    def test_final_combat_completion_returns_false_for_victory_screen(self):
        renderer = object.__new__(WorldRenderer)
        renderer.world = SimpleNamespace(mode="combat", metadata={"Waves": [[2000]], "WaveIndex": 0})
        renderer._saved_exploration_state = None
        renderer._current_wave_index = 0
        renderer._mark_subcampaign_completed = Mock()
        renderer.on_stage_completed = Mock()
        renderer._active_campaign = {"title": "Test"}

        continued = WorldRenderer.complete_active_combat(renderer)

        self.assertFalse(continued)
        renderer._mark_subcampaign_completed.assert_called_once_with()
        renderer.on_stage_completed.assert_called_once_with({"title": "Test"})

    def test_combat_encounter_returns_to_exploration_instead_of_finishing_campaign(self):
        renderer = object.__new__(WorldRenderer)
        renderer.world = SimpleNamespace(mode="combat", metadata={"Waves": [[2000]], "WaveIndex": 0})
        renderer._current_wave_index = 0
        renderer._current_map_ref = None
        renderer._map_seq_index = 0
        renderer._saved_exploration_state = {
            "seq_index": 1,
            "player_pos": (2.0, 0.0, 3.0),
            "trigger_id": "encounter",
        }
        renderer._cleared_triggers = set()
        renderer._load_exploration_sequence_step = Mock()
        renderer._mark_subcampaign_completed = Mock()
        renderer.on_stage_completed = Mock()

        continued = WorldRenderer.complete_active_combat(renderer)

        self.assertTrue(continued)
        self.assertEqual(renderer._cleared_triggers, {"encounter"})
        renderer._load_exploration_sequence_step.assert_called_once_with(
            1,
            spawn_side="west",
            restore_pos=(2.0, 0.0, 3.0),
        )
        renderer._mark_subcampaign_completed.assert_not_called()
        renderer.on_stage_completed.assert_not_called()

    def test_combat_victory_requires_at_least_one_enemy_and_all_must_be_defeated(self):
        renderer = IngameRenderer.__new__(IngameRenderer)
        renderer.world_renderer = SimpleNamespace(
            is_combat_entering=False,
            complete_active_combat=Mock(return_value=False),
        )
        renderer.show_victory_screen = Mock()

        no_enemies = WorldConstruct(mode="combat", actors=[_actor("player", "player", -1)])
        renderer._check_combat_victory(no_enemies)
        renderer.world_renderer.complete_active_combat.assert_not_called()

        active_enemy = _actor("enemy", "enemy", 1, hp=1)
        renderer._check_combat_victory(
            WorldConstruct(mode="combat", actors=[_actor("player", "player", -1), active_enemy])
        )
        renderer.world_renderer.complete_active_combat.assert_not_called()

        active_enemy.hp = 0
        renderer._check_combat_victory(
            WorldConstruct(mode="combat", actors=[_actor("player", "player", -1), active_enemy])
        )
        renderer.world_renderer.complete_active_combat.assert_called_once_with(victory=True)
        renderer.show_victory_screen.assert_called_once_with()

    def test_combat_defeat_requires_a_player_squad_and_all_players_ko(self):
        renderer = IngameRenderer.__new__(IngameRenderer)
        renderer.world_renderer = SimpleNamespace(is_combat_entering=False)
        renderer.show_defeat_screen = Mock()

        no_players = WorldConstruct(mode="combat", actors=[_actor("enemy", "enemy", 1)])
        self.assertFalse(renderer._check_combat_defeat(no_players))
        renderer.show_defeat_screen.assert_not_called()

        one_alive = WorldConstruct(
            mode="combat",
            actors=[
                _actor("player-1", "player", -1, hp=0),
                _actor("player-2", "player", -2, hp=1),
            ],
        )
        self.assertFalse(renderer._check_combat_defeat(one_alive))
        renderer.show_defeat_screen.assert_not_called()

        all_ko = WorldConstruct(
            mode="combat",
            actors=[
                _actor("player-1", "player", -1, hp=0),
                _actor("player-2", "player", -2, hp=0),
                _actor("enemy", "enemy", 1, hp=100),
            ],
        )
        self.assertTrue(renderer._check_combat_defeat(all_ko))
        renderer.show_defeat_screen.assert_called_once_with()

    def test_exploration_and_combat_entry_do_not_trigger_defeat(self):
        renderer = IngameRenderer.__new__(IngameRenderer)
        renderer.world_renderer = SimpleNamespace(is_combat_entering=True)
        renderer.show_defeat_screen = Mock()
        all_ko = WorldConstruct(
            mode="exploration",
            actors=[_actor("player", "player", -1, hp=0)],
        )

        self.assertFalse(renderer._check_combat_defeat(all_ko))
        renderer.show_defeat_screen.assert_not_called()

    def test_result_screen_returns_to_menu_after_six_seconds(self):
        renderer = IngameRenderer.__new__(IngameRenderer)
        renderer._result_screen_active = True
        renderer._result_screen_elapsed = 5.92
        renderer._return_to_menu = Mock()

        renderer.update(0.09, (1280, 720))
        renderer._return_to_menu.assert_called_once_with()
        self.assertFalse(renderer._result_screen_active)


if __name__ == "__main__":
    unittest.main()
