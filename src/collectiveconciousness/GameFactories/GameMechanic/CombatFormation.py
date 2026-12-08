from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple

from ...WorldFactories.WorldConstruct import StageActor, WorldConstruct
from ...MathUtils import SafeDelta


@dataclass
class _AdvanceMotion:
    start_x: float
    start_z: float
    target_x: float
    target_z: float
    base_y: float
    elapsed: float = 0.0
    duration: float = 0.42


class CombatFormationManager:
    """Mengatur gugurnya musuh, status KO 0 HP tim, dan pergeseran maju 1 langkah ke slot depan."""

    def __init__(self, enemy_despawn_delay: float = 0.35, step_duration: float = 0.42):
        self.enemy_despawn_delay = enemy_despawn_delay
        self.step_duration = step_duration

        # Slot koordinat terurut dari barisan PALING DEPAN [0] ke PALING BELAKANG [n]
        self._slots: Dict[str, List[Tuple[float, float]]] = {
            "player": [],
            "enemy": [],
        }
        # Timer gugur khusus musuh sebelum dihapus dari world.actors
        self._enemy_dying_timers: Dict[str, float] = {}
        # Animasi jalan maju menuju slot baru
        self._motions: Dict[str, _AdvanceMotion] = {}

    @staticmethod
    def _rest_xz(actor: StageActor) -> Tuple[float, float]:
        """Mengambil koordinat asli slot di panggung (mengabaikan offset animasi lompat masuk)."""
        hx = getattr(actor, "home_x", None)
        hz = getattr(actor, "home_z", None)
        if hx is not None and hz is not None:
            return (float(hx), float(hz))
        return (float(actor.x), float(actor.z))

    def capture_formation(self, world: WorldConstruct):
        """Merekam posisi slot asli barisan dari world.formations (paling depan ke paling belakang)."""
        self._enemy_dying_timers.clear()
        self._motions.clear()
        self._slots["player"].clear()
        self._slots["enemy"].clear()

        players = [a for a in world.actors if a.faction == "player"]
        enemies = [a for a in world.actors if a.faction == "enemy"]

        if not players and not enemies:
            return

        # 1. Prioritaskan koordinat resmi dari world.formations agar tidak terpengaruh posisi animasi entrance
        p_form = [f for f in getattr(world, "formations", []) if f.faction == "player"]
        e_form = [f for f in getattr(world, "formations", []) if f.faction == "enemy"]

        if p_form:
            self._slots["player"] = [(float(f.x), float(f.z)) for f in p_form]
        if e_form:
            self._slots["enemy"] = [(float(f.x), float(f.z)) for f in e_form]

        # 2. Fallback ke home_x / home_z aktor jika world.formations kosong
        p_coords = [self._rest_xz(a) for a in players]
        e_coords = [self._rest_xz(a) for a in enemies]
        avg_px = sum(pt[0] for pt in p_coords) / max(1, len(p_coords)) if p_coords else -2.5
        avg_ex = sum(pt[0] for pt in e_coords) / max(1, len(e_coords)) if e_coords else 2.5
        player_faces_right = avg_px <= avg_ex

        players_sorted = sorted(
            players,
            key=lambda a: (
                getattr(a, "slot_order", 999),
                -self._rest_xz(a)[0] if player_faces_right else self._rest_xz(a)[0],
            ),
        )
        enemies_sorted = sorted(
            enemies,
            key=lambda a: (
                getattr(a, "slot_order", 999),
                self._rest_xz(a)[0] if player_faces_right else -self._rest_xz(a)[0],
            ),
        )

        if not self._slots["player"]:
            self._slots["player"] = [self._rest_xz(a) for a in players_sorted]
        if not self._slots["enemy"]:
            self._slots["enemy"] = [self._rest_xz(a) for a in enemies_sorted]

        for idx, actor in enumerate(players_sorted):
            setattr(actor, "formation_index", idx)
            setattr(actor, "is_ko", int(getattr(actor, "hp", 0)) <= 0)
        for idx, actor in enumerate(enemies_sorted):
            setattr(actor, "formation_index", idx)
            setattr(actor, "is_ko", False)

    def _enqueue_step_to_slot(self, actor: StageActor, target_x: float, target_z: float):
        """Memulai animasi berjalan mulus jika posisi target berbeda dari posisi saat ini."""
        # Selalu perbarui home_x/home_z agar tetap sinkron dengan slot barunya
        setattr(actor, "home_x", target_x)
        setattr(actor, "home_z", target_z)

        # Jika karakter masih dalam animasi lompat masuk arena, cukup update target mendaratnya
        if getattr(actor, "is_entering", False):
            return

        dist = math.hypot(target_x - float(actor.x), target_z - float(actor.z))
        if dist < 0.03:
            actor.x = target_x
            actor.z = target_z
            setattr(actor, "is_advancing", False)
            return

        existing = self._motions.get(actor.actor_id)
        base_y = existing.base_y if existing is not None else float(getattr(actor, "home_y", actor.y))
        self._motions[actor.actor_id] = _AdvanceMotion(
            start_x=float(actor.x),
            start_z=float(actor.z),
            target_x=target_x,
            target_z=target_z,
            base_y=base_y,
            elapsed=0.0,
            duration=max(0.24, min(0.65, dist * 0.24)),
        )
        setattr(actor, "is_advancing", True)

    def _repack_faction(self, world: WorldConstruct, faction: str, mechanic=None):
        """Menggeser karakter yang masih hidup maju 1 langkah menggantikan posisi depan yang kosong."""
        slots = self._slots.get(faction, [])
        if not slots:
            return

        members = [a for a in world.actors if a.faction == faction]
        if not members:
            return

        members.sort(key=lambda a: getattr(a, "formation_index", 0))
        active_step = getattr(getattr(mechanic, "state", None), "active_step", None)

        if faction == "enemy":
            alive_enemies = [
                a for a in members
                if int(getattr(a, "hp", 0)) > 0 and a.actor_id not in self._enemy_dying_timers
            ]
            for new_idx, actor in enumerate(alive_enemies):
                setattr(actor, "formation_index", new_idx)
                tx, tz = slots[min(new_idx, len(slots) - 1)]
                if (
                    active_step is not None
                    and active_step.actor_id == actor.actor_id
                    and active_step.is_melee_approach
                    and active_step.origin_pos is not None
                ):
                    setattr(actor, "home_x", tx)
                    setattr(actor, "home_z", tz)
                    active_step.origin_pos = (tx, active_step.origin_pos[1], tz)
                else:
                    self._enqueue_step_to_slot(actor, tx, tz)
        else:
            # Untuk team: yang masih hidup maju ke slot depan, yang 0 HP tetap di arena di slot belakang
            alive_allies = [a for a in members if int(getattr(a, "hp", 0)) > 0]
            ko_allies = [a for a in members if int(getattr(a, "hp", 0)) <= 0]
            ordered = alive_allies + ko_allies

            for new_idx, actor in enumerate(ordered):
                setattr(actor, "formation_index", new_idx)
                tx, tz = slots[min(new_idx, len(slots) - 1)]
                if (
                    active_step is not None
                    and active_step.actor_id == actor.actor_id
                    and active_step.is_melee_approach
                    and active_step.origin_pos is not None
                ):
                    setattr(actor, "home_x", tx)
                    setattr(actor, "home_z", tz)
                    active_step.origin_pos = (tx, active_step.origin_pos[1], tz)
                else:
                    self._enqueue_step_to_slot(actor, tx, tz)

    def sync_casualties(self, world: WorldConstruct, mechanic=None) -> List[str]:
        """
        Mengecek karakter yang HP-nya mencapai 0:
        - Musuh: dijadwalkan gugur & dihapus dari arena, musuh di belakang maju 1 langkah.
        - Team: dikunci di 0 HP (tetap di arena), rekan yang masih hidup maju 1 langkah.
        """
        newly_downed: List[str] = []
        need_repack_player = False
        need_repack_enemy = False

        for actor in list(world.actors):
            cur_hp = int(getattr(actor, "hp", 0))
            if cur_hp > 0:
                if getattr(actor, "is_ko", False):
                    setattr(actor, "is_ko", False)
                    if actor.faction == "player":
                        need_repack_player = True
                continue

            # Kunci HP tepat di 0
            actor.hp = 0

            if actor.faction == "enemy":
                if actor.actor_id not in self._enemy_dying_timers:
                    self._enemy_dying_timers[actor.actor_id] = self.enemy_despawn_delay
                    setattr(actor, "is_ko", True)
                    newly_downed.append(actor.actor_id)
                    need_repack_enemy = True
                    self._cleanup_actor_from_combat_state(actor.actor_id, mechanic)

            elif actor.faction == "player":
                if not getattr(actor, "is_ko", False):
                    setattr(actor, "is_ko", True)
                    newly_downed.append(actor.actor_id)
                    need_repack_player = True
                    self._cleanup_actor_from_combat_state(actor.actor_id, mechanic)

        if need_repack_enemy:
            self._repack_faction(world, "enemy", mechanic=mechanic)
        if need_repack_player:
            self._repack_faction(world, "player", mechanic=mechanic)
            self._ensure_valid_selected_actor(world)

        return newly_downed

    @staticmethod
    def _cleanup_actor_from_combat_state(actor_id: str, mechanic=None):
        """Membersihkan antrean kartu & target selection karakter yang gugur/KO."""
        if mechanic is None:
            return
        state = getattr(mechanic, "state", None)
        if state is None:
            return
        if hasattr(state, "confirmed_actions"):
            state.confirmed_actions.pop(actor_id, None)
        ts = getattr(state, "target_selection", None)
        if ts is not None and ts.is_selecting:
            if ts.source_actor_id == actor_id:
                ts.reset()
            elif actor_id in ts.valid_target_ids:
                ts.valid_target_ids = [tid for tid in ts.valid_target_ids if tid != actor_id]
                ts.selected_target_ids = [tid for tid in ts.selected_target_ids if tid != actor_id]

    @staticmethod
    def _ensure_valid_selected_actor(world: WorldConstruct):
        """Jika unit yang dipilih tumbang (0 HP) atau musuhnya sudah terhapus, pindah ke unit tim yang masih hidup."""
        cur = world.get_actor(world.selected_actor_id)
        if cur is None or (cur.faction == "player" and int(getattr(cur, "hp", 0)) <= 0):
            alive_players = [
                a for a in world.actors
                if a.faction == "player" and int(getattr(a, "hp", 0)) > 0
            ]
            if alive_players:
                alive_players.sort(key=lambda a: getattr(a, "formation_index", 0))
                world.selected_actor_id = alive_players[0].actor_id

    def update(self, dt: float, world: WorldConstruct, mechanic=None):
        """Memperbarui timer penghapusan musuh yang gugur serta animasi jalan maju 1 langkah."""
        if world.mode != "combat":
            self._slots["player"].clear()
            self._slots["enemy"].clear()
            self._enemy_dying_timers.clear()
            self._motions.clear()
            return

        if not self._slots["player"] and not self._slots["enemy"]:
            self.capture_formation(world)

        safe_dt = SafeDelta(dt)
        self.sync_casualties(world, mechanic=mechanic)

        # 1. Proses musuh yang gugur -> hapus permanen dari arena setelah timer selesai
        if self._enemy_dying_timers:
            removed_any = False
            for aid in list(self._enemy_dying_timers.keys()):
                self._enemy_dying_timers[aid] -= safe_dt
                if self._enemy_dying_timers[aid] <= 0.0:
                    del self._enemy_dying_timers[aid]
                    self._motions.pop(aid, None)
                    world.actors = [a for a in world.actors if a.actor_id != aid]
                    removed_any = True
            if removed_any:
                self._repack_faction(world, "enemy", mechanic=mechanic)
                self._ensure_valid_selected_actor(world)

        # 2. Interpolasi jalan maju karakter yang menggantikan posisi di depannya
        active_step = getattr(getattr(mechanic, "state", None), "active_step", None)
        for aid in list(self._motions.keys()):
            actor = world.get_actor(aid)
            if actor is None:
                del self._motions[aid]
                continue

            m = self._motions[aid]

            # Jika unit ini langsung memulai serangan melee saat masih berjalan maju, selesaikan posisinya seketika
            if (
                active_step is not None
                and active_step.actor_id == aid
                and active_step.is_melee_approach
            ):
                actor.x = m.target_x
                actor.z = m.target_z
                actor.y = m.base_y
                active_step.origin_pos = (m.target_x, m.base_y, m.target_z)
                setattr(actor, "is_advancing", False)
                del self._motions[aid]
                continue

            m.elapsed += safe_dt
            u = min(1.0, m.elapsed / max(0.01, m.duration))
            ease = u * u * (3.0 - 2.0 * u)

            actor.x = m.start_x + (m.target_x - m.start_x) * ease
            actor.z = m.start_z + (m.target_z - m.start_z) * ease
            actor.y = m.base_y + abs(math.sin(u * math.pi * 2.0)) * 0.06

            if u >= 1.0:
                actor.x = m.target_x
                actor.z = m.target_z
                actor.y = m.base_y
                setattr(actor, "is_advancing", False)
                del self._motions[aid]

    def is_animating(self) -> bool:
        """True jika masih ada musuh yang sedang gugur atau karakter yang berjalan maju."""
        return bool(self._enemy_dying_timers or self._motions)