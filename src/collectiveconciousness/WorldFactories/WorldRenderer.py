from __future__ import annotations

import math
import random
import pygame
from typing import Any, Callable, Dict, List, Optional, Tuple
from ..Database.Config import (
    DEFAULT_GRAPHICS_QUALITY,
    GRAPHICS_PRESETS,
    normalize_graphics_quality,
    resolve_graphics_quality,
)
from ..Factories.PageManager import AppContext, BaseRendererGroup
from ..Factories.UIFactory import get_gl_renderer
from ..Campaign.Reader import get_subcampaign_by_id
from ..MathUtils import SafeDelta
from .Camera25D import Camera25D
from .CombatMapBuilder import CombatMapBuilder
from .ExplorationMapBuilder import ExplorationMapBuilder
from .Renderer import GLDioramaPipeline, draw_software_fallback
from .WorldConstruct import InteractableTrigger, WorldConstruct

try:
    from ..Database.Database import (
        get_active_save_slot,
        read_db,
        reseed_maps,
        subscribe_data_change,
        write_db,
    )
except ImportError:
    from ..Database.MapSeeder import reseed_maps
    from ..Database.Database import get_active_save_slot, write_db
    read_db = None  # type: ignore[assignment]
    subscribe_data_change = None  # type: ignore[assignment]


class WorldRenderer(BaseRendererGroup):
    group_id = "world"
    CUTIN_DURATION: float = 3.15
    ENTRANCE_FIRST_DELAY: float = 2.50
    ENTRANCE_STAGGER_DELAY: float = 0.40
    ENTRANCE_JUMP_DURATION: float = 0.46
    STOMP_RECOIL_DURATION: float = 0.20
    MAX_STOMP_PARTICLES: int = 64

    def __init__(
        self,
        ctx: AppContext,
        on_trigger_activated: Optional[Callable[[InteractableTrigger, WorldConstruct], None]] = None,
        on_stage_completed: Optional[Callable[[Dict[str, Any]], None]] = None,
    ):
        super().__init__(ctx)
        self.on_trigger_activated = on_trigger_activated
        self.on_stage_completed = on_stage_completed
        self.camera = Camera25D()
        self.world: WorldConstruct = WorldConstruct()
        self._active_campaign: Dict[str, Any] = {}
        self._active_schema: Dict[str, Any] = {}
        self._map_sequence: List[int | str] = []
        self._map_seq_index: int = 0
        self._door_cooldown: float = 0.0
        self._cleared_triggers: set[str] = set()
        self._saved_exploration_state: Optional[Dict[str, Any]] = None
        self._current_map_ref: Optional[int | str] = None
        self._current_wave_index: int = 0
        self._time: float = 0.0
        self._dragging: bool = False
        self._last_mouse: Tuple[int, int] = (0, 0)
        self._actor_screen_rects: List[Tuple[str, pygame.Rect]] = []
        self._hitbox_cache_key: Optional[Tuple[Any, ...]] = None
        self._pipeline = GLDioramaPipeline()
        self._requested_quality: str = self._load_requested_quality()
        self._effective_quality: str = "High"
        self._apply_quality_to_pipeline(initial=True)
        if callable(subscribe_data_change):
            try:
                subscribe_data_change(self._on_settings_changed, observer_id="world_renderer_quality")
            except Exception:
                pass
        self._stomp_ring_surf: Optional[pygame.Surface] = None
        self._stomp_particle_surf: Optional[pygame.Surface] = None
        self.is_combat_entering: bool = False
        self.combat_enter_elapsed: float = 0.0
        self._combat_enter_total: float = 0.0
        self._entrance_plans: List[Dict[str, Any]] = []
        self._stomp_waves: List[Dict[str, Any]] = []
        self._stomp_particles: List[Dict[str, float]] = []
        self._fx_rng = random.Random(2026)

    @property
    def is_moderngl_active(self) -> bool:
        return self._pipeline.is_active

    @property
    def is_using_dgpu(self) -> bool:
        return self._pipeline.is_using_dgpu

    @property
    def active_gpu_name(self) -> str:
        return self._pipeline.gpu_renderer

    @property
    def graphics_quality(self) -> str:
        return self._requested_quality

    @property
    def effective_graphics_quality(self) -> str:
        return self._effective_quality

    def _load_requested_quality(self) -> str:
        if callable(read_db):
            try:
                val = read_db("settings", sub_domain="Game", key="GraphicsQuality")
                if val is not None:
                    return normalize_graphics_quality(val)
            except Exception:
                pass
        return DEFAULT_GRAPHICS_QUALITY

    def _apply_quality_to_pipeline(self, initial: bool = False):
        gpu_info = getattr(self._pipeline, "gpu_info", None)
        is_igpu = bool(gpu_info is not None and getattr(gpu_info, "is_igpu", False))
        is_sw = bool(gpu_info is None or getattr(gpu_info, "is_software", False))
        resolved = resolve_graphics_quality(self._requested_quality, is_igpu=is_igpu, is_software=is_sw)
        if not initial and resolved == self._effective_quality:
            return
        self._effective_quality = resolved
        preset = dict(GRAPHICS_PRESETS.get(resolved, GRAPHICS_PRESETS["High"]))
        setter = getattr(self._pipeline, "set_quality_preset", None)
        if callable(setter):
            setter(resolved, preset)
        else:
            setattr(self._pipeline, "_quality_name", resolved)
            setattr(self._pipeline, "_quality_preset", preset)
        print(f"[WorldRenderer] GraphicsQuality={self._requested_quality} -> active={resolved}")

    def set_graphics_quality(self, quality: str, persist: bool = True):
        self._requested_quality = normalize_graphics_quality(quality)
        if persist:
            try:
                write_db("settings", sub_domain="Game", key="GraphicsQuality", value=self._requested_quality)
            except Exception:
                pass
        self._apply_quality_to_pipeline(initial=False)

    def _on_settings_changed(self, payload: Dict[str, Any]):
        if not isinstance(payload, dict):
            return
        if payload.get("sub_domain") == "Game" and payload.get("key") == "GraphicsQuality":
            self._requested_quality = normalize_graphics_quality(payload.get("value"))
            self._apply_quality_to_pipeline(initial=False)

    def _get_stomp_ring_surface(self) -> pygame.Surface:
        if self._stomp_ring_surf is None:
            sz = 256
            c = sz // 2
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 255, 255, 70), (c, c), 120, width=16)
            pygame.draw.circle(s, (255, 255, 255, 255), (c, c), 116, width=8)
            self._stomp_ring_surf = s
        return self._stomp_ring_surf

    def _get_stomp_particle_surface(self) -> pygame.Surface:
        if self._stomp_particle_surf is None:
            sz = 64
            c = sz // 2
            s = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 255, 255, 85), (c, c), 28)
            pygame.draw.circle(s, (255, 255, 255, 255), (c, c), 20)
            self._stomp_particle_surf = s
        return self._stomp_particle_surf

    def set_world(self, world: WorldConstruct):
        self.world = world
        self._current_map_ref = world.map_id
        self._hitbox_cache_key = None
        cx, cy, cz = world.default_camera_pos
        self.camera = Camera25D(x=cx, y=cy, z=cz, bounds_x=world.camera_bounds_x)
        if world.mode == "combat" and world.actors:
            self.start_combat_enter()
        else:
            self.is_combat_entering = False
            self._entrance_plans.clear()
            self._stomp_waves.clear()
            self._stomp_particles.clear()

    def start_combat_enter(self):
        self.is_combat_entering = True
        self.combat_enter_elapsed = 0.0
        self._entrance_plans.clear()
        self._stomp_waves.clear()
        self._stomp_particles.clear()
        if self.ctx.sfx_mgr:
            self.ctx.sfx_mgr.play("Shatter")
        self.camera.x = 0.0
        self.camera.y = 3.45
        self.camera.z = 10.6
        self.camera.focus_on(0.0, 3.30, 10.2)
        allies = [a for a in self.world.actors if a.faction != "enemy"]
        enemies = [a for a in self.world.actors if a.faction == "enemy"]
        max_end_time = self.CUTIN_DURATION
        for side_group, dir_sign in ((allies, -1.0), (enemies, 1.0)):
            for idx, actor in enumerate(side_group):
                actor.home_x = float(actor.x)
                actor.home_y = float(actor.y)
                actor.home_z = float(actor.z)
                actor.base_height = float(actor.height)
                actor.is_entering = True
                start_x = actor.home_x + dir_sign * 21.0
                start_y = actor.home_y + 14.5
                start_z = actor.home_z
                actor.x = start_x
                actor.y = start_y
                actor.z = start_z
                delay = self.ENTRANCE_FIRST_DELAY + idx * self.ENTRANCE_STAGGER_DELAY
                land_time = delay + self.ENTRANCE_JUMP_DURATION
                max_end_time = max(max_end_time, land_time + self.STOMP_RECOIL_DURATION + 0.15)
                self._entrance_plans.append(
                    {
                        "actor": actor,
                        "dir_sign": dir_sign,
                        "start_x": start_x,
                        "start_y": start_y,
                        "start_z": start_z,
                        "target_x": actor.home_x,
                        "target_y": actor.home_y,
                        "target_z": actor.home_z,
                        "delay": delay,
                        "land_time": land_time,
                        "landed": False,
                    }
                )
        self._combat_enter_total = max_end_time

    def _spawn_stomp_impact(self, wx: float, wy: float, wz: float, is_enemy: bool):
        self.camera.add_shake(0.42)
        color = (242, 86, 86) if is_enemy else (255, 214, 112)
        inner_col = (255, 190, 170) if is_enemy else (175, 238, 255)
        self._stomp_waves.append(
            {
                "x": wx,
                "y": wy + 0.02,
                "z": wz,
                "life": 1.0,
                "color": color,
                "inner_color": inner_col,
            }
        )
        available = max(0, self.MAX_STOMP_PARTICLES - len(self._stomp_particles))
        spawn_count = min(14, available)
        for _ in range(spawn_count):
            ang = self._fx_rng.uniform(0.0, math.tau)
            spd = self._fx_rng.uniform(1.8, 5.2)
            self._stomp_particles.append(
                {
                    "x": wx,
                    "y": wy + 0.08,
                    "z": wz,
                    "vx": math.cos(ang) * spd,
                    "vy": self._fx_rng.uniform(2.2, 5.6),
                    "vz": math.sin(ang) * spd * 0.45,
                    "life": 1.0,
                    "decay": self._fx_rng.uniform(1.8, 2.8),
                    "is_enemy": 1.0 if is_enemy else 0.0,
                }
            )
        if self.ctx.sfx_mgr:
            for sfx_name in ("HeavyImpact", "Stomp", "Hit", "UIClick"):
                try:
                    self.ctx.sfx_mgr.play(sfx_name)
                    break
                except Exception:
                    continue

    def _update_combat_enter(self, dt: float):
        if not self.is_combat_entering:
            return
        self.combat_enter_elapsed += dt
        t = self.combat_enter_elapsed
        for plan in self._entrance_plans:
            actor = plan["actor"]
            delay = plan["delay"]
            land_time = plan["land_time"]
            if t < delay:
                actor.x = plan["start_x"]
                actor.y = plan["start_y"]
                actor.z = plan["start_z"]
                actor.height = actor.base_height
                continue
            if t < land_time:
                u = (t - delay) / self.ENTRANCE_JUMP_DURATION
                ease_x = 1.0 - ((1.0 - u) ** 2.2)
                actor.x = plan["start_x"] + (plan["target_x"] - plan["start_x"]) * ease_x
                if u < 0.35:
                    sub = u / 0.35
                    arc_lift = math.sin(sub * math.pi * 0.5) * 1.4
                    actor.y = plan["start_y"] + arc_lift
                else:
                    sub = (u - 0.35) / 0.65
                    slam_curve = sub ** 2.35
                    peak_y = plan["start_y"] + 1.4
                    actor.y = peak_y + (plan["target_y"] - peak_y) * slam_curve
                actor.z = plan["target_z"]
                actor.height = actor.base_height * (1.0 + 0.14 * math.sin(u * math.pi))
                continue
            if not plan["landed"]:
                plan["landed"] = True
                actor.x = plan["target_x"]
                actor.y = plan["target_y"]
                actor.z = plan["target_z"]
                actor.is_entering = False
                self._spawn_stomp_impact(
                    actor.x,
                    actor.y,
                    actor.z,
                    is_enemy=(actor.faction == "enemy"),
                )
            post_t = t - land_time
            if post_t < self.STOMP_RECOIL_DURATION:
                ru = post_t / self.STOMP_RECOIL_DURATION
                squash = math.sin(ru * math.pi) * 0.24
                actor.height = actor.base_height * (1.0 - squash)
            else:
                actor.height = actor.base_height
        if t >= self._combat_enter_total:
            self.is_combat_entering = False
            for plan in self._entrance_plans:
                actor = plan["actor"]
                actor.x = plan["target_x"]
                actor.y = plan["target_y"]
                actor.z = plan["target_z"]
                actor.height = actor.base_height
                actor.is_entering = False
            self.camera.reset_view()

    def _update_stomp_fx(self, dt: float):
        if self._stomp_waves:
            self._stomp_waves = [w for w in self._stomp_waves if (w.__setitem__("life", w["life"] - dt * 2.2) or w["life"] > 0.0)]
        if self._stomp_particles:
            alive_p = []
            for p in self._stomp_particles:
                p["life"] -= p["decay"] * dt
                if p["life"] > 0.0:
                    p["x"] += p["vx"] * dt
                    p["y"] += p["vy"] * dt
                    p["z"] += p["vz"] * dt
                    p["vy"] -= 12.5 * dt
                    alive_p.append(p)
            self._stomp_particles = alive_p

    def _draw_stomp_fx(self, surf: pygame.Surface, bounds: Tuple[int, int]):
        gl = get_gl_renderer()
        if gl is not None:
            if self._stomp_waves:
                ring_tex = gl.surface_to_texture(
                    self._get_stomp_ring_surface(),
                    cache_key=("world_stomp_ring",),
                )
                for w in self._stomp_waves:
                    sx, sy, scale = self.camera.project_to_screen(w["x"], w["y"], w["z"], bounds)
                    if scale <= 0.1:
                        continue
                    life = w["life"]
                    prog = 1.0 - life
                    alpha = max(0, min(230, int(life * 230)))
                    if alpha <= 2:
                        continue
                    rx = max(12.0, (28.0 + prog * 135.0) * scale)
                    ry = max(5.0, (9.0 + prog * 40.0) * scale)
                    col = w["color"]
                    gl.draw_texture(
                        ring_tex,
                        float(sx - rx),
                        float(sy - ry),
                        float(rx * 2.0),
                        float(ry * 2.0),
                        tint=(col[0], col[1], col[2], alpha),
                    )
                    inner_rx = max(6.0, rx * 0.68)
                    inner_ry = max(3.0, ry * 0.68)
                    in_col = w["inner_color"]
                    gl.draw_texture(
                        ring_tex,
                        float(sx - inner_rx),
                        float(sy - inner_ry),
                        float(inner_rx * 2.0),
                        float(inner_ry * 2.0),
                        tint=(in_col[0], in_col[1], in_col[2], int(alpha * 0.75)),
                    )
            if self._stomp_particles:
                part_tex = gl.surface_to_texture(
                    self._get_stomp_particle_surface(),
                    cache_key=("world_stomp_particle",),
                )
                for p in self._stomp_particles:
                    sx, sy, scale = self.camera.project_to_screen(p["x"], p["y"], p["z"], bounds)
                    if scale <= 0.1:
                        continue
                    life = p["life"]
                    rad = max(2.0, 6.5 * life * scale)
                    alpha = max(0, min(255, int(min(1.0, life * 1.45) * 255)))
                    if alpha <= 4:
                        continue
                    col = (255, 130, 110) if p["is_enemy"] > 0.5 else (255, 224, 132)
                    gl.draw_texture(
                        part_tex,
                        float(sx - rad),
                        float(sy - rad),
                        float(rad * 2.0),
                        float(rad * 2.0),
                        tint=(col[0], col[1], col[2], alpha),
                    )
            return

        for w in self._stomp_waves:
            sx, sy, scale = self.camera.project_to_screen(w["x"], w["y"], w["z"], bounds)
            if scale <= 0.1:
                continue
            prog = 1.0 - w["life"]
            alpha = max(0, min(230, int(w["life"] * 230)))
            rx = max(12, int((28 + prog * 135) * scale))
            ry = max(5, int((9 + prog * 40) * scale))
            ring_surf = pygame.Surface((rx * 2 + 12, ry * 2 + 12), pygame.SRCALPHA)
            pygame.draw.ellipse(
                ring_surf,
                (*w["color"], alpha),
                (6, 6, rx * 2, ry * 2),
                width=max(2, int(4 * w["life"])),
            )
            inner_rx = max(6, int(rx * 0.68))
            inner_ry = max(3, int(ry * 0.68))
            pygame.draw.ellipse(
                ring_surf,
                (*w["inner_color"], int(alpha * 0.75)),
                (6 + rx - inner_rx, 6 + ry - inner_ry, inner_rx * 2, inner_ry * 2),
                width=2,
            )
            surf.blit(ring_surf, (int(sx - rx - 6), int(sy - ry - 6)))
        for p in self._stomp_particles:
            sx, sy, scale = self.camera.project_to_screen(p["x"], p["y"], p["z"], bounds)
            if scale <= 0.1:
                continue
            rad = max(2, int(5.5 * p["life"] * scale))
            col = (255, 130, 110) if p["is_enemy"] > 0.5 else (255, 224, 132)
            pygame.draw.circle(surf, col, (int(sx), int(sy)), rad)

    def _load_exploration_sequence_step(
        self,
        seq_idx: int,
        spawn_side: str = "west",
        restore_pos: Optional[Tuple[float, float, float]] = None,
    ):
        if not self._map_sequence:
            return
        self._map_seq_index = max(0, min(len(self._map_sequence) - 1, seq_idx))
        target_map_id = self._map_sequence[self._map_seq_index]
        self._door_cooldown = 0.65
        world = ExplorationMapBuilder.from_db(
            target_map_id,
            seq_index=self._map_seq_index,
            map_sequence=self._map_sequence,
            spawn_side=spawn_side,
            campaign_context=self._active_campaign,
            schema=self._active_schema,
            cleared_triggers=self._cleared_triggers,
        )
        if restore_pos is not None:
            lead = world.get_player_leader()
            if lead is not None:
                lead.x, lead.y, lead.z = restore_pos
                world.default_camera_pos = (lead.x, lead.y + 3.25, 9.8)
        self.set_world(world)

    def complete_active_combat(self, victory: bool = True) -> bool:
        if victory and self.world.mode == "combat":
            waves = self.world.metadata.get("Waves")
            wave_index = int(self.world.metadata.get("WaveIndex", self._current_wave_index))
            if isinstance(waves, list) and wave_index + 1 < len(waves):
                map_ref = self._current_map_ref or self.world.map_id
                self.load_map(map_ref, wave_index=wave_index + 1)
                return True

        if self._saved_exploration_state is not None:
            saved = self._saved_exploration_state
            self._saved_exploration_state = None
            if victory and saved.get("trigger_id"):
                self._cleared_triggers.add(str(saved["trigger_id"]))
            self._load_exploration_sequence_step(
                int(saved.get("seq_index", self._map_seq_index)),
                spawn_side="west",
                restore_pos=saved.get("player_pos"),
            )
            return True
        if victory:
            self._mark_subcampaign_completed()
            if self.on_stage_completed:
                self.on_stage_completed(self._active_campaign)
        return False

    def load_map(self, map_ref: int | str, wave_index: int = 0):
        self._current_map_ref = map_ref
        self._current_wave_index = wave_index
        clean = str(map_ref).strip().replace("\\", "/")
        if clean.startswith("Exploration/"):
            world = ExplorationMapBuilder.from_db(
                clean,
                campaign_context=self._active_campaign,
                schema=self._active_schema,
                cleared_triggers=self._cleared_triggers,
            )
        elif self._active_schema.get("CombatArena"):
            world = CombatMapBuilder.from_schema(self._active_schema, campaign_item=self._active_campaign, wave_index=wave_index)
        else:
            world = CombatMapBuilder.from_db(map_ref, wave_index=wave_index)
        self.set_world(world)

    def hot_reload_maps(self):
        reseed_maps()
        if self.world.mode == "exploration" and self._map_sequence:
            self._load_exploration_sequence_step(self._map_seq_index, spawn_side="west")
        elif self._current_map_ref is not None:
            self.load_map(self._current_map_ref, wave_index=self._current_wave_index)

    def on_enter(self, payload: Optional[Dict[str, Any]] = None):
        super().on_enter(payload)
        data = payload or {}
        self._cleared_triggers.clear()
        self._saved_exploration_state = None
        self._hitbox_cache_key = None
        if isinstance(data.get("world"), WorldConstruct):
            self.set_world(data["world"])
            return
        campaign_item = data.get("campaign") if isinstance(data.get("campaign"), dict) else data
        self._active_campaign = dict(campaign_item)
        schema = campaign_item.get("schema") if isinstance(campaign_item.get("schema"), dict) else None
        if schema is None and "CampaignID" in campaign_item and "ID" in campaign_item:
            sub_rec = get_subcampaign_by_id(int(campaign_item["CampaignID"]), int(campaign_item["ID"]))
            if sub_rec and isinstance(sub_rec.get("schema"), dict):
                schema = sub_rec["schema"]
                self._active_campaign.update(sub_rec)
        self._active_schema = dict(schema) if isinstance(schema, dict) else {}
        raw_maps = self._active_schema.get("Maps")
        self._map_sequence = list(raw_maps) if isinstance(raw_maps, list) else []
        self._map_seq_index = 0
        if not self._map_sequence:
            if self._active_schema.get("CombatArena"):
                self.set_world(CombatMapBuilder.from_schema(self._active_schema, campaign_item=self._active_campaign))
            else:
                self.set_world(CombatMapBuilder.from_campaign(self._active_campaign))
            return
        self._load_exploration_sequence_step(0, spawn_side="west")

    def on_resize(self, bounds: Tuple[int, int]):
        self._hitbox_cache_key = None
        self._pipeline.ensure_fbos(bounds)

    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        if self.is_combat_entering:
            return True
        if event.type == pygame.MOUSEWHEEL:
            self.camera.adjust_zoom(event.y * 0.65)
            return True
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_F5:
                self.hot_reload_maps()
                if self.ctx.sfx_mgr:
                    self.ctx.sfx_mgr.play("UIClick")
                return True
            if event.key == pygame.K_r:
                self.camera.reset_view()
                return True
            if self.world.mode == "exploration" and event.key in (pygame.K_f, pygame.K_RETURN):
                trig = self.world.get_active_trigger()
                if trig is not None:
                    self._fire_trigger(trig)
                    return True
        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button in (2, 3):
                self._dragging = True
                self._last_mouse = event.pos
                return True
            if event.button == 1:
                for actor_id, rect in reversed(self._actor_screen_rects):
                    if rect.collidepoint(event.pos):
                        self.world.selected_actor_id = actor_id
                        act = self.world.get_actor(actor_id)
                        if act is not None:
                            self.camera.focus_on(act.x * 0.55, act.y + 3.15, 9.2)
                        if self.ctx.sfx_mgr:
                            self.ctx.sfx_mgr.play("UIClick")
                        return True
        if event.type == pygame.MOUSEBUTTONUP and event.button in (2, 3):
            self._dragging = False
            return True
        if event.type == pygame.MOUSEMOTION:
            if self._dragging:
                dx = event.pos[0] - self._last_mouse[0]
                self._last_mouse = event.pos
                self.camera.pan_horizontal(dx, bounds[0])
                return True
            self.world.hovered_actor_id = next(
                (aid for aid, rect in reversed(self._actor_screen_rects) if rect.collidepoint(event.pos)),
                None,
            )
        return False

    def _mark_subcampaign_completed(self):
        cid = self._active_campaign.get("CampaignID")
        sid = self._active_campaign.get("ID")
        if cid is None or sid is None:
            return
        try:
            slot = get_active_save_slot()
            if isinstance(slot, dict):
                prog = slot.setdefault("Progression", {})
                done = prog.setdefault("Campaign", [])
                token = f"{cid}:{sid}"
                if token not in done:
                    done.append(token)
                write_db("saves", key=str(slot.get("slot_index", 1)), value=slot)
        except Exception:
            pass

    def _fire_trigger(self, trig: InteractableTrigger):
        if self._door_cooldown > 0.0 and trig.trigger_type in ("ZoneTransition", "StageFinish", "CombatEncounter"):
            return
        trig.triggered = True
        if self.ctx.sfx_mgr and trig.trigger_type != "CombatEncounter":
            self.ctx.sfx_mgr.play("UIClick")
        if self.on_trigger_activated:
            self.on_trigger_activated(trig, self.world)
            return
        if trig.trigger_type == "ZoneTransition":
            direction = str(trig.payload.get("Direction", "next"))
            target_idx = int(trig.payload.get("TargetIndex", self._map_seq_index))
            self._load_exploration_sequence_step(target_idx, spawn_side="east" if direction == "prev" else "west")
            return
        if trig.trigger_type == "StageFinish":
            self._mark_subcampaign_completed()
            if self.on_stage_completed:
                self.on_stage_completed(self._active_campaign)
            return
        if trig.trigger_type == "CombatEncounter":
            lead = self.world.get_player_leader()
            self._saved_exploration_state = {
                "seq_index": self._map_seq_index,
                "player_pos": (lead.x, lead.y, lead.z) if lead else None,
                "trigger_id": trig.trigger_id,
            }
            arena_key = trig.payload.get("ArenaKey")
            if self._active_schema.get("CombatArena"):
                self.set_world(
                    CombatMapBuilder.from_schema(
                        self._active_schema,
                        campaign_item=self._active_campaign,
                        arena_key=str(arena_key) if arena_key else None,
                    )
                )
            else:
                self.load_map(trig.payload.get("CombatTarget") or 1000)

    def _update_exploration_movement(self, dt: float):
        if self._door_cooldown > 0.0:
            self._door_cooldown = max(0.0, self._door_cooldown - dt)
        lead = self.world.get_player_leader()
        if lead is None:
            return

        # Apply wind-current speed bonus if standing inside a wind slipstream zone
        mods = self.world.get_tactical_modifiers_at(lead.x, lead.z)
        eff_speed = lead.move_speed + mods["speed"]

        keys = pygame.key.get_pressed()
        vx = (1.0 if (keys[pygame.K_d] or keys[pygame.K_RIGHT]) else 0.0) - (1.0 if (keys[pygame.K_a] or keys[pygame.K_LEFT]) else 0.0)
        vz = (1.0 if (keys[pygame.K_s] or keys[pygame.K_DOWN]) else 0.0) - (1.0 if (keys[pygame.K_w] or keys[pygame.K_UP]) else 0.0)
        if vx != 0.0 or vz != 0.0:
            norm = math.hypot(vx, vz)
            vx /= norm
            vz /= norm
            if vx > 0.05:
                lead.facing = 1
            elif vx < -0.05:
                lead.facing = -1
            nx = lead.x + vx * eff_speed * dt
            nz = lead.z + vz * (eff_speed * 0.72) * dt
            gy_both = self.world.get_ground_height(nx, nz)
            if gy_both is not None and abs(gy_both - lead.y) <= 0.65:
                lead.x, lead.z, lead.y = nx, nz, gy_both
            else:
                gy_x = self.world.get_ground_height(nx, lead.z)
                if gy_x is not None and abs(gy_x - lead.y) <= 0.65:
                    lead.x, lead.y = nx, gy_x
                gy_z = self.world.get_ground_height(lead.x, nz)
                if gy_z is not None and abs(gy_z - lead.y) <= 0.65:
                    lead.z, lead.y = nz, gy_z

        self.camera.focus_on(lead.x, lead.y + 3.25)
        trig = self.world.find_overlapping_trigger(lead.x, lead.z)
        self.world.active_trigger_id = trig.trigger_id if trig else None
        if trig is not None and trig.auto_trigger and not trig.triggered and self._door_cooldown <= 0.0:
            self._fire_trigger(trig)

    def _sync_active_zones(self):
        focus_actor = self.world.get_actor(self.world.selected_actor_id) or self.world.get_player_leader()
        if focus_actor is None:
            self.world.active_zone_ids.clear()
            return
        self.world.active_zone_ids = [
            zn.zone_id for zn in self.world.zones if zn.contains_xz(focus_actor.x, focus_actor.z)
        ]

    def update(self, dt: float, bounds: Tuple[int, int]):
        safe_dt = SafeDelta(dt)
        self._time += safe_dt
        self.world.wind_profile.update(self._time)
        if self.is_combat_entering:
            self._update_combat_enter(safe_dt)
        elif self.world.mode == "exploration":
            self._update_exploration_movement(safe_dt)
        self._sync_active_zones()
        self._update_stomp_fx(safe_dt)
        self.camera.update(safe_dt)

    def _update_actor_screen_hitboxes(self, bounds: Tuple[int, int]):
        actor_sig = tuple(
            (a.actor_id, round(a.x, 3), round(a.y, 3), round(a.z, 3), round(a.height, 3))
            for a in self.world.actors
        )
        cache_key = (
            bounds,
            round(self.camera.x, 3),
            round(self.camera.y, 3),
            round(self.camera.z, 3),
            actor_sig,
        )
        if cache_key == self._hitbox_cache_key:
            return
        self._hitbox_cache_key = cache_key
        self._actor_screen_rects.clear()
        for actor in sorted(self.world.actors, key=lambda a: a.z):
            sx, sy_bot, _ = self.camera.project_to_screen(actor.x, actor.y, actor.z, bounds)
            _, sy_top, _ = self.camera.project_to_screen(actor.x, actor.y + actor.height, actor.z, bounds)
            sx_l, _, _ = self.camera.project_to_screen(actor.x - actor.width * 0.45, actor.y, actor.z, bounds)
            sx_r, _, _ = self.camera.project_to_screen(actor.x + actor.width * 0.45, actor.y, actor.z, bounds)
            w = max(28, int(abs(sx_r - sx_l)))
            h = max(44, int(abs(sy_bot - sy_top)))
            self._actor_screen_rects.append((actor.actor_id, pygame.Rect(int(sx - w * 0.5), int(sy_top), w, h)))

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], fps: int = 60):
        self._update_actor_screen_hitboxes(bounds)
        if self._pipeline.is_active:
            self._pipeline.render_frame(surf, bounds, self.world, self.camera, self._time)
        else:
            draw_software_fallback(surf, bounds, self.world, self.camera, self._actor_screen_rects)
        if self._stomp_waves or self._stomp_particles:
            self._draw_stomp_fx(surf, bounds)