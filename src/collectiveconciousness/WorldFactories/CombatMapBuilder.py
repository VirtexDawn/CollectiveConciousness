from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence
from .Builders import (
    DEFAULT_ENEMY_SLOTS_6,
    DEFAULT_PLAYER_SLOTS_6,
    MAX_COMBAT_SLOTS,
    default_grand_arena_record,
    parse_stage_props,
    resolve_unit_from_db,
    spawn_actor_from_db,
)
from .Builders.PropSubdivider import PropSubdivider
from .MapThemes import EnvironmentTheme, get_theme
from .WorldConstruct import (
    FormationSlot,
    ParallaxLayer,
    PlatformSegment,
    StageActor,
    StageProp,
    StageZone,
    WindProfile,
    WorldConstruct,
)

try:
    from ..Database.Database import MapConstruct, init_map_database_seeder, get_active_save_slot
except ImportError:
    from ..Database.Database import get_active_save_slot
    from ..Database.MapSeeder import MapConstruct, init_map_database_seeder

STAGGERED_PLAYER_SLOTS_6: List[List[float]] = [
    [-2.15, 0.68],
    [-3.05, -0.68],
    [-4.10, 0.62],
    [-5.00, -0.62],
    [-6.05, 0.54],
    [-6.90, -0.54],
]
STAGGERED_ENEMY_SLOTS_6: List[List[float]] = [
    [2.15, 0.68],
    [3.05, -0.68],
    [4.10, 0.62],
    [5.00, -0.62],
    [6.05, 0.54],
    [6.90, -0.54],
]


class CombatMapBuilder:
    _parse_props = staticmethod(parse_stage_props)
    _spawn_actor_from_db = staticmethod(spawn_actor_from_db)

    @staticmethod
    def _sanitize_formation_slots(
        raw_slots: Optional[Sequence[Sequence[float]]],
        is_enemy: bool,
        half_w: float,
        half_d: float,
    ) -> List[List[float]]:
        fallback = STAGGERED_ENEMY_SLOTS_6 if is_enemy else STAGGERED_PLAYER_SLOTS_6
        if not raw_slots:
            return [list(pt) for pt in fallback[:MAX_COMBAT_SLOTS]]
        pts = [[float(p[0]), float(p[1])] for p in list(raw_slots)[:MAX_COMBAT_SLOTS]]
        if len(pts) >= 6 and abs(pts[5][0] - pts[4][0]) < 0.45:
            scale_x = min(1.16, max(0.92, (half_w - 1.25) / 6.90))
            scale_z = min(1.15, max(0.85, (half_d * 0.34) / 0.68))
            return [
                [round(fx * scale_x, 2), round(fz * scale_z, 2)]
                for fx, fz in fallback[:MAX_COMBAT_SLOTS]
            ]
        while len(pts) < MAX_COMBAT_SLOTS:
            idx = len(pts)
            pts.append(list(fallback[idx]))
        return pts

    @staticmethod
    def _build_wind_and_parallax(atmosphere: Dict[str, Any], theme: EnvironmentTheme) -> tuple[WindProfile, List[ParallaxLayer]]:
        raw_wind = atmosphere.get("Wind") if isinstance(atmosphere.get("Wind"), dict) else {}
        wind = WindProfile(
            strength=float(raw_wind.get("Strength", 1.25)),
            direction=float(raw_wind.get("Direction", 1.0)),
            gust_frequency=float(raw_wind.get("GustFrequency", 1.35)),
            wind_streaks=bool(raw_wind.get("WindStreaks", False)),
        )
        layers: List[ParallaxLayer] = [
            ParallaxLayer(
                layer_id="far_spires",
                kind=str(atmosphere.get("DistantVista", "cathedral_spires")),
                z_depth=-26.0,
                parallax_x=0.14,
                parallax_y=0.06,
                base_y=-1.2,
                height=8.4,
                color_primary=theme.fog_color,
                color_secondary=theme.sky_top_color,
                alpha=0.72,
            ),
        ]
        if atmosphere.get("CloudSea"):
            layers.append(
                ParallaxLayer(
                    layer_id="cloud_sea",
                    kind="cloud_sea",
                    z_depth=-18.5,
                    parallax_x=0.24,
                    parallax_y=0.10,
                    base_y=-2.6,
                    height=3.6,
                    color_primary=theme.sky_horizon_color,
                    color_secondary=theme.fog_color,
                    alpha=0.65,
                    scroll_speed=0.22 * wind.direction,
                )
            )
        return wind, layers

    @classmethod
    def from_db(cls, map_ref: int | str = 1000, wave_index: int = 0) -> WorldConstruct:
        record = MapConstruct(map_ref, category="Combat")
        if record is None:
            init_map_database_seeder()
            record = MapConstruct(map_ref, category="Combat")
        if record is None:
            return cls.from_campaign({"map_id": map_ref}, wave_index=wave_index)
        return cls.build_from_record(record, wave_index=wave_index)

    @classmethod
    def from_schema(
        cls,
        schema: Dict[str, Any],
        campaign_item: Optional[Dict[str, Any]] = None,
        arena_key: Optional[str] = None,
        wave_index: int = 0,
    ) -> WorldConstruct:
        item = campaign_item or {}
        arena_cfg = schema.get("CombatArena")
        arena_map_id: int | str = item.get("map_id") or item.get("MapID") or 1000
        selections: Dict[str, List[int | str]] = {}
        if isinstance(arena_cfg, dict):
            if "ArenaMapID" in arena_cfg:
                arena_map_id = arena_cfg["ArenaMapID"]
            for k, v in arena_cfg.items():
                if isinstance(v, list):
                    selections[str(k)] = v[:MAX_COMBAT_SLOTS]
        elif isinstance(arena_cfg, list):
            selections["Starter"] = arena_cfg[:MAX_COMBAT_SLOTS]
        if not selections:
            selections["Starter"] = [1000, 1000, 1000, 1000]
        selection_names = list(selections.keys())
        if arena_key and arena_key in selections:
            ordered_waves = [selections[arena_key]]
            active_sel_name = arena_key
            sel_idx = selection_names.index(arena_key)
        else:
            ordered_waves = [selections[k] for k in selection_names]
            safe_w = max(0, min(len(selection_names) - 1, wave_index))
            active_sel_name = selection_names[safe_w]
            sel_idx = safe_w
        combat_list = schema.get("Combat")
        if isinstance(combat_list, list) and combat_list:
            arena_map_id = combat_list[max(0, min(len(combat_list) - 1, sel_idx))]
        elif isinstance(combat_list, (int, str)) and str(combat_list).strip():
            arena_map_id = combat_list
        raw_record = MapConstruct(arena_map_id, category="Combat")
        if raw_record is None:
            init_map_database_seeder()
            raw_record = MapConstruct(arena_map_id, category="Combat")
        if raw_record is None:
            record = default_grand_arena_record(arena_map_id, item.get("title", "Celestial Sanctum"))
        else:
            record = dict(raw_record)
            record["Information"] = dict(raw_record.get("Information") or {})
            record["Encounters"] = dict(raw_record.get("Encounters") or {})
        title_base = str(item.get("title") or record.get("Information", {}).get("Name") or "TACTICAL ARENA").upper()
        record["Information"]["Name"] = f"{title_base} // {active_sel_name.upper()}"
        enc = record["Encounters"]
        enc["Waves"] = ordered_waves
        enc["Selections"] = selections
        enc["DefaultPlayerSquad"] = cls._resolve_active_player_squad(enc.get("DefaultPlayerSquad"))
        world = cls.build_from_record(record, wave_index=0 if arena_key else wave_index)
        world.metadata["campaign"] = dict(item)
        world.metadata["arena_selection"] = active_sel_name
        return world

    @staticmethod
    def _resolve_active_player_squad(fallback: Optional[List[Any]] = None) -> List[int | str]:
        try:
            slot = get_active_save_slot() or {}
            squad = slot.get("Squad") or slot.get("Loadout") or slot.get("ActiveSquad")
            if isinstance(squad, list) and squad:
                return squad[:MAX_COMBAT_SLOTS]
        except Exception:
            pass
        if isinstance(fallback, list) and fallback:
            return fallback[:MAX_COMBAT_SLOTS]
        return [1000, 1001, 1002, 1003]

    @classmethod
    def from_campaign(cls, campaign_item: Optional[Dict[str, Any]] = None, wave_index: int = 0) -> WorldConstruct:
        item = campaign_item or {}
        if isinstance(item.get("schema"), dict) and (item["schema"].get("CombatArena") or item["schema"].get("Combat")):
            return cls.from_schema(item["schema"], campaign_item=item, wave_index=wave_index)
        explicit_id = item.get("map_id") or item.get("MapID") or item.get("map_key") or 1000
        record = MapConstruct(explicit_id, category="Combat")
        if record is None:
            init_map_database_seeder()
            record = MapConstruct(explicit_id, category="Combat")
        if record is None:
            record = default_grand_arena_record(explicit_id, item.get("title", "Celestial Sanctum"))
            record["Encounters"] = {
                "DefaultPlayerSquad": [1000, 1001, 1002, 1003],
                "Waves": [item["enemies"][:MAX_COMBAT_SLOTS]] if item.get("enemies") else [[1000, 1000, 1000, 1000]],
            }
        return cls.build_from_record(record, wave_index=wave_index)

    @classmethod
    def build_from_record(cls, record: Dict[str, Any], wave_index: int = 0) -> WorldConstruct:
        info = record.get("Information") if isinstance(record.get("Information"), dict) else {}
        atmosphere = record.get("Atmosphere") if isinstance(record.get("Atmosphere"), dict) else {}
        stage = record.get("Stage") if isinstance(record.get("Stage"), dict) else {}
        arch = stage.get("Architecture") if isinstance(stage.get("Architecture"), dict) else {}
        forms = record.get("Formations") if isinstance(record.get("Formations"), dict) else {}
        encounters = record.get("Encounters") if isinstance(record.get("Encounters"), dict) else {}

        map_id = str(info.get("TargetKey") or info.get("MapID") or info.get("Name") or "Combat/CelestialSanctum")
        title = str(info.get("Name") or "TACTICAL ARENA").upper()
        theme = get_theme(str(info.get("Theme") or "celestial_ruins"))
        if isinstance(info.get("ThemeOverrides"), dict):
            theme = EnvironmentTheme.from_dict(info["ThemeOverrides"], base=theme)

        half_w = float(stage.get("HalfWidth", 8.2))
        half_d = float(stage.get("HalfDepth", 2.05))
        underbelly = float(stage.get("UnderbellyDepth", 1.85))
        has_carpet = bool(stage.get("HasCarpet", True))

        platforms: List[PlatformSegment] = []
        raw_platforms = stage.get("Platforms")
        if isinstance(raw_platforms, dict) and raw_platforms:
            for seg_id, p in raw_platforms.items():
                x_range = p.get("X", [-half_w, half_w])
                z_range = p.get("Z", [-half_d, half_d])
                platforms.append(
                    PlatformSegment(
                        segment_id=str(seg_id),
                        x_min=float(x_range[0]), x_max=float(x_range[1]),
                        y_top=float(p.get("Y", 0.0)),
                        z_min=float(z_range[0]), z_max=float(z_range[1]),
                        front_height=float(p.get("FrontHeight", 0.44)),
                        underbelly_depth=float(p.get("UnderbellyDepth", underbelly)),
                        has_carpet=bool(p.get("HasCarpet", has_carpet)),
                        walkable=bool(p.get("Walkable", True)),
                        top_color=theme.stone_top, front_color=theme.stone_front,
                        underbelly_color=theme.underbelly_color, carpet_color=theme.carpet_color,
                        trim_color=theme.trim_gold, style=str(p.get("Style", "marble")),
                    )
                )
        else:
            platforms.append(
                PlatformSegment(
                    segment_id="MainStage",
                    x_min=-half_w, x_max=half_w, y_top=0.0,
                    z_min=-half_d, z_max=half_d,
                    front_height=0.44, underbelly_depth=underbelly,
                    has_carpet=has_carpet, walkable=True,
                    top_color=theme.stone_top, front_color=theme.stone_front,
                    underbelly_color=theme.underbelly_color, carpet_color=theme.carpet_color,
                    trim_color=theme.trim_gold, style="marble",
                )
            )

        zones: List[StageZone] = []
        if arch.get("CenterDais", True):
            zones.append(
                StageZone(
                    zone_id="CenterSanctumDais",
                    zone_type="sanctum_aura",
                    label="SANCTUM CONDUIT // +ACC & COVER",
                    x=0.0, y=0.0, z=0.0,
                    radius_x=1.55, radius_z=1.35,
                    color=theme.trim_gold,
                    effect_value=10.0,
                )
            )

        props = parse_stage_props(stage.get("Props", []), theme, out_zones=zones)
        col_cfg = arch.get("Colonnade") if isinstance(arch.get("Colonnade"), dict) else {}
        if col_cfg.get("Enabled", True):
            c_count = max(2, int(col_cfg.get("Count", 6)))
            c_span = float(col_cfg.get("SpanX", half_w - 0.8))
            c_z = float(col_cfg.get("Z", -2.45))
            c_h = float(col_cfg.get("Height", 4.25))
            xs = [-c_span + (2.0 * c_span * i) / (c_count - 1) for i in range(c_count)]
            for px in xs:
                p_prop = StageProp("pillar", px, 0.0, c_z, 0.76, c_h, theme.pillar_primary, theme.pillar_secondary, style="fluted_gold")
                props.append(PropSubdivider.bake_prop(p_prop))
            if col_cfg.get("UpperBeam", True):
                props.append(StageProp("entablature", 0.0, c_h, c_z + 0.08, (c_span + 0.85) * 2.0, 0.48, theme.pillar_primary, theme.trim_gold, style="imperial_beam"))
            if col_cfg.get("Chandeliers", True) and len(xs) >= 2:
                for i in range(len(xs) - 1):
                    mid_x = (xs[i] + xs[i + 1]) * 0.5
                    ch_prop = StageProp("chandelier", mid_x, c_h - 1.15, c_z + 0.35, 0.62, 1.15, theme.trim_gold, (1.0, 0.78, 0.34), sway_amp=0.045, sway_phase=i * 1.3, glow_color=(1.0, 0.76, 0.30))
                    props.append(PropSubdivider.bake_prop(ch_prop))

        # Auto-subdivided rear balustrade along stage perimeter if not manually disabled
        if arch.get("RearBalustrade", True):
            seg_span = min(3.4, half_w * 0.42)
            for bx in (-half_w + seg_span * 0.5 + 0.3, half_w - seg_span * 0.5 - 0.3):
                bal = StageProp("balustrade", bx, 0.0, -half_d + 0.06, seg_span, 0.68, theme.stone_front, theme.trim_gold, style="Marble")
                props.append(PropSubdivider.bake_prop(bal))

        player_slot_coords = cls._sanitize_formation_slots(
            forms.get("Player") or DEFAULT_PLAYER_SLOTS_6,
            is_enemy=False,
            half_w=half_w,
            half_d=half_d,
        )
        enemy_slot_coords = cls._sanitize_formation_slots(
            forms.get("Enemy") or DEFAULT_ENEMY_SLOTS_6,
            is_enemy=True,
            half_w=half_w,
            half_d=half_d,
        )
        formations: List[FormationSlot] = []
        for idx, pt in enumerate(player_slot_coords):
            formations.append(FormationSlot(f"PlayerSlot_{idx}", "player", idx, float(pt[0]), 0.0, float(pt[1]), facing=1))
        for idx, pt in enumerate(enemy_slot_coords):
            formations.append(FormationSlot(f"EnemySlot_{idx}", "enemy", idx, float(pt[0]), 0.0, float(pt[1]), facing=-1))

        actors: List[StageActor] = []
        player_refs = (encounters.get("DefaultPlayerSquad") or [1000, 1001, 1002, 1003])[:MAX_COMBAT_SLOTS]
        waves = encounters.get("Waves") or [[1000, 1000, 1000, 1000]]
        safe_wave_idx = max(0, min(len(waves) - 1, wave_index))
        enemy_refs = (waves[safe_wave_idx] if waves else [])[:MAX_COMBAT_SLOTS]

        p_slots = [f for f in formations if f.faction == "player"]
        for idx, uref in enumerate(player_refs):
            slot = p_slots[idx] if idx < len(p_slots) else FormationSlot(f"P_{idx}", "player", idx, -2.15 - idx * 0.95, 0.0, 0.0, 1)
            actors.append(spawn_actor_from_db(f"player_{idx+1}", uref, "player", slot.x, slot.y, slot.z, facing=1, slot_order=idx))
        e_slots = [f for f in formations if f.faction == "enemy"]
        for idx, uref in enumerate(enemy_refs):
            slot = e_slots[idx] if idx < len(e_slots) else FormationSlot(f"E_{idx}", "enemy", idx, 2.15 + idx * 0.95, 0.0, 0.0, -1)
            actors.append(spawn_actor_from_db(f"enemy_{idx+1}", uref, "enemy", slot.x, slot.y, slot.z, facing=-1, slot_order=idx))

        merged_atmo = {
            "Starfield": True,
            "DistantVista": "cathedral_spires",
            "AstrolabeBackdrop": {"Enabled": True, "Rings": 3, "Sunbeams": True},
            "Particles": {"Type": "Embers", "Count": 48, "Color": [1.0, 0.78, 0.34]},
            "Architecture": {
                "SteppedPlinth": arch.get("SteppedPlinth", True),
                "CenterDais": arch.get("CenterDais", True),
                "TacticalRunes": arch.get("TacticalRunes", {"Enabled": True, "CenterAstrolabe": True, "SlotCircles": True}),
            },
        }
        merged_atmo.update(atmosphere)
        wind_profile, parallax_layers = cls._build_wind_and_parallax(merged_atmo, theme)

        cam_limit = max(3.5, half_w - 2.2)
        return WorldConstruct(
            map_id=map_id, sector_title=title, mode="combat", theme=theme,
            platforms=platforms, props=props, formations=formations, triggers=[],
            zones=zones, parallax_layers=parallax_layers, wind_profile=wind_profile,
            actors=actors,
            camera_bounds_x=(-cam_limit, cam_limit),
            default_camera_pos=(0.0, 3.65, 16.8),
            atmosphere=merged_atmo,
            metadata={"Information": info, "Rewards": encounters.get("Rewards", {}), "Waves": waves, "WaveIndex": safe_wave_idx, "MaxSlots": MAX_COMBAT_SLOTS},
            selected_actor_id=actors[0].actor_id if actors else None,
        )