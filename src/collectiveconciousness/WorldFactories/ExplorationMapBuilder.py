from __future__ import annotations

from typing import Any, Dict, List, Optional, Set
from .Builders import (
    TRIGGER_COLORS,
    default_exploration_record,
    parse_stage_props,
    spawn_actor_from_db,
)
from .Builders.PropSubdivider import PropSubdivider
from .MapThemes import EnvironmentTheme, get_theme
from .WorldConstruct import (
    InteractableTrigger,
    ParallaxLayer,
    PlatformSegment,
    StageActor,
    StageProp,
    StageZone,
    WindProfile,
    WorldConstruct,
)

try:
    from ..Database.Database import MapConstruct, init_map_database_seeder, get_active_party
except ImportError:
    from ..Database.Database import get_active_party
    from ..Database.MapSeeder import MapConstruct, init_map_database_seeder


class ExplorationMapBuilder:
    @classmethod
    def from_db(
        cls,
        map_ref: int | str = 3000,
        *,
        seq_index: int = 0,
        map_sequence: Optional[List[int | str]] = None,
        spawn_side: str = "west",
        campaign_context: Optional[Dict[str, Any]] = None,
        schema: Optional[Dict[str, Any]] = None,
        cleared_triggers: Optional[Set[str]] = None,
    ) -> WorldConstruct:
        record = MapConstruct(map_ref, category="Exploration")
        if record is None:
            init_map_database_seeder()
            record = MapConstruct(map_ref, category="Exploration")
        if record is None:
            record = default_exploration_record(map_ref)
        world = cls.build_from_record(
            record,
            seq_index=seq_index,
            map_sequence=map_sequence or [map_ref],
            spawn_side=spawn_side,
            schema=schema,
            cleared_triggers=cleared_triggers,
        )
        if campaign_context:
            world.metadata["campaign"] = dict(campaign_context)
            if campaign_context.get("title"):
                world.sector_title = f"{str(campaign_context['title']).upper()} // {world.sector_title}"
        return world

    @staticmethod
    def _extract_arena_selections(schema: Optional[Dict[str, Any]]) -> Dict[str, List[int | str]]:
        out: Dict[str, List[int | str]] = {}
        if not isinstance(schema, dict):
            return out
        arena = schema.get("CombatArena")
        if isinstance(arena, dict):
            for k, v in arena.items():
                if isinstance(v, list) and v:
                    out[str(k)] = list(v)
        elif isinstance(arena, list) and arena:
            out["Starter"] = list(arena)
        return out

    @classmethod
    def build_from_record(
        cls,
        record: Dict[str, Any],
        *,
        seq_index: int = 0,
        map_sequence: Optional[List[int | str]] = None,
        spawn_side: str = "west",
        schema: Optional[Dict[str, Any]] = None,
        cleared_triggers: Optional[Set[str]] = None,
    ) -> WorldConstruct:
        info = record.get("Information") if isinstance(record.get("Information"), dict) else {}
        spawn = record.get("Spawn") if isinstance(record.get("Spawn"), dict) else {}
        doors = record.get("Doors") if isinstance(record.get("Doors"), dict) else {}
        stage = record.get("Stage") if isinstance(record.get("Stage"), dict) else {}
        npcs = record.get("NPCs") if isinstance(record.get("NPCs"), dict) else {}
        triggers_doc = dict(record.get("Triggers")) if isinstance(record.get("Triggers"), dict) else {}

        cleared = cleared_triggers or set()
        seq = list(map_sequence) if map_sequence else [info.get("MapID", 3000)]
        total_maps = max(1, len(seq))
        safe_idx = max(0, min(total_maps - 1, seq_index))

        map_id = str(info.get("MapID") if "MapID" in info else (info.get("TargetKey") or "3000"))
        title = f"{str(info.get('Name') or 'SECTOR').upper()} [{safe_idx + 1}/{total_maps}]"
        theme = get_theme(str(info.get("Theme") or "verdant_outpost"))
        if isinstance(info.get("ThemeOverrides"), dict):
            theme = EnvironmentTheme.from_dict(info["ThemeOverrides"], base=theme)

        platforms: List[PlatformSegment] = []
        zones: List[StageZone] = []
        props: List[StageProp] = []

        raw_platforms = stage.get("Platforms") if isinstance(stage.get("Platforms"), dict) else {}
        for seg_id, p in raw_platforms.items():
            x_range = p.get("X", [-16.0, 16.0])
            x0, x1 = float(x_range[0]), float(x_range[1])
            half_d = float(p.get("HalfDepth", 1.80))
            is_bridge = str(p.get("Kind", "")).lower() == "bridge"
            platforms.append(
                PlatformSegment(
                    segment_id=str(seg_id),
                    x_min=x0, x_max=x1,
                    y_top=float(p.get("Y", 0.0)),
                    z_min=-abs(half_d), z_max=abs(half_d),
                    front_height=0.26 if is_bridge else float(p.get("FrontHeight", 0.45)),
                    underbelly_depth=0.0 if is_bridge else float(p.get("UnderbellyDepth", 1.8)),
                    has_carpet=bool(p.get("HasCarpet", is_bridge)),
                    walkable=bool(p.get("Walkable", True)),
                    top_color=(0.42, 0.31, 0.22) if is_bridge else theme.stone_top,
                    front_color=(0.30, 0.22, 0.16) if is_bridge else theme.stone_front,
                    underbelly_color=theme.underbelly_color,
                    carpet_color=theme.carpet_color,
                    trim_color=theme.trim_gold,
                )
            )
            # Bridges get subdivided stone balustrades + wind slipstream zones automatically
            if is_bridge:
                span = max(1.2, x1 - x0)
                mid_x = (x0 + x1) * 0.5
                bal = StageProp("balustrade", mid_x, float(p.get("Y", 0.0)), -abs(half_d) + 0.08, span, 0.68, (0.42, 0.31, 0.22), theme.trim_gold, style="Bridge")
                props.append(PropSubdivider.bake_prop(bal))
                zones.append(
                    StageZone(
                        zone_id=f"BridgeWind_{seg_id}",
                        zone_type="wind_current",
                        label="Gale Bridge • +Move Speed",
                        x=mid_x, y=float(p.get("Y", 0.0)), z=0.0,
                        radius_x=span * 0.5, radius_z=abs(half_d),
                        color=(0.42, 0.84, 0.96),
                        effect_value=1.25,
                    )
                )

        if not platforms:
            platforms.append(
                PlatformSegment(
                    segment_id="DefaultWalkway", x_min=-16.0, x_max=16.0, y_top=0.0,
                    z_min=-1.85, z_max=1.85, top_color=theme.stone_top, front_color=theme.stone_front,
                    underbelly_color=theme.underbelly_color, trim_color=theme.trim_gold,
                )
            )

        min_x = min(seg.x_min for seg in platforms)
        max_x = max(seg.x_max for seg in platforms)

        remaining_props: List[Dict[str, Any]] = []
        for pr in stage.get("Props", []):
            if str(pr.get("Type")) == "PillarRow":
                cur_x = float(pr.get("StartX", min_x + 1.5))
                end_x = float(pr.get("EndX", max_x - 1.5))
                step = max(1.2, float(pr.get("Spacing", 3.8)))
                pz = float(pr.get("Z", -2.35))
                while cur_x <= end_x:
                    p_prop = StageProp("pillar", cur_x, 0.0, pz, 0.70, 3.6, theme.pillar_primary, theme.pillar_secondary, style="fluted_gold")
                    props.append(PropSubdivider.bake_prop(p_prop))
                    cur_x += step
            else:
                remaining_props.append(pr)
        props.extend(parse_stage_props(remaining_props, theme, out_zones=zones))

        west_door_cfg = doors.get("WestDoor") if isinstance(doors.get("WestDoor"), dict) else {}
        east_door_cfg = doors.get("EastDoor") if isinstance(doors.get("EastDoor"), dict) else {}
        w_pos = west_door_cfg.get("Position") or [min_x + 0.9, 0.0, 0.0]
        e_pos = east_door_cfg.get("Position") or [max_x - 0.9, 0.0, 0.0]

        # Subdivided Archways framing East & West doors
        for d_pos in (w_pos, e_pos):
            arch = StageProp("archway", float(d_pos[0]), float(d_pos[1]), float(d_pos[2]) - 1.35, 2.15, 3.45, theme.pillar_primary, theme.trim_gold, glow_color=theme.trim_gold)
            props.append(PropSubdivider.bake_prop(arch))

        party = get_active_party()
        lead_ref = party[0] if party else (
            spawn.get("UnitID") if "UnitID" in spawn else (spawn.get("Unit") or 1000)
        )
        if spawn_side == "east":
            spos = spawn.get("EastEntry") or [float(e_pos[0]) - 2.3, 0.0, 0.0]
            initial_facing = -1
        else:
            spos = spawn.get("WestEntry") or spawn.get("Position") or [float(w_pos[0]) + 2.3, 0.0, 0.0]
            initial_facing = 1

        lead_actor = spawn_actor_from_db("explorer_lead", lead_ref, "player", float(spos[0]), float(spos[1]), float(spos[2]), facing=initial_facing)
        lead_actor.is_player_controlled = True
        actors: List[StageActor] = [lead_actor]
        triggers: List[InteractableTrigger] = []

        if safe_idx > 0:
            prev_map_id = seq[safe_idx - 1]
            w_rad = west_door_cfg.get("Radius") or [1.0, 1.3]
            triggers.append(
                InteractableTrigger(
                    trigger_id="DoorPrev", trigger_type="ZoneTransition",
                    label=f"Previous Area • {prev_map_id}",
                    x=float(w_pos[0]), y=float(w_pos[1]), z=float(w_pos[2]),
                    radius_x=float(w_rad[0]), radius_z=float(w_rad[1]),
                    auto_trigger=True, repeatable=True,
                    color=TRIGGER_COLORS["ZoneTransition"],
                    payload={"Direction": "prev", "TargetIndex": safe_idx - 1, "TargetMapID": prev_map_id},
                )
            )
        e_rad = east_door_cfg.get("Radius") or [1.1, 1.4]
        if safe_idx < total_maps - 1:
            next_map_id = seq[safe_idx + 1]
            triggers.append(
                InteractableTrigger(
                    trigger_id="DoorNext", trigger_type="ZoneTransition",
                    label=f"Next Area • {next_map_id}",
                    x=float(e_pos[0]), y=float(e_pos[1]), z=float(e_pos[2]),
                    radius_x=float(e_rad[0]), radius_z=float(e_rad[1]),
                    auto_trigger=True, repeatable=True,
                    color=TRIGGER_COLORS["ZoneTransition"],
                    payload={"Direction": "next", "TargetIndex": safe_idx + 1, "TargetMapID": next_map_id},
                )
            )
        else:
            triggers.append(
                InteractableTrigger(
                    trigger_id="DoorFinish", trigger_type="StageFinish",
                    label="Exit Area",
                    x=float(e_pos[0]), y=float(e_pos[1]), z=float(e_pos[2]),
                    radius_x=float(e_rad[0]), radius_z=float(e_rad[1]),
                    auto_trigger=True, repeatable=False,
                    color=TRIGGER_COLORS["StageFinish"],
                    payload={"Direction": "finish"},
                )
            )

        for npc_id, npc in npcs.items():
            npos = npc.get("Position") or [0.0, 0.0, -0.4]
            npc_name = str(npc.get("Name") or npc_id).upper()
            npc_ref = npc.get("UnitID") if "UnitID" in npc else (npc.get("Unit") or 1001)
            npc_actor = spawn_actor_from_db(str(npc_id), npc_ref, "npc", float(npos[0]), float(npos[1]), float(npos[2]), facing=int(npc.get("Facing", -1)))
            npc_actor.name = npc_name
            npc_actor.accent_color = (0.35, 0.78, 0.68)
            actors.append(npc_actor)
            triggers.append(
                InteractableTrigger(
                    trigger_id=f"Talk_{npc_id}", trigger_type="NPC",
                    label=f"Talk to {npc_name}",
                    x=float(npos[0]), y=float(npos[1]), z=float(npos[2]),
                    radius_x=1.25, radius_z=1.0, auto_trigger=False, repeatable=True,
                    color=TRIGGER_COLORS["NPC"],
                    payload={"NPC": npc_id, "DialogueID": npc.get("DialogueID", "Default")},
                )
            )

        arena_selections = cls._extract_arena_selections(schema)
        bound_arena_keys = {
            str((tr.get("Payload") or {}).get("ArenaKey"))
            for tr in triggers_doc.values()
            if isinstance(tr, dict) and str(tr.get("Type")) == "CombatEncounter"
        }
        if arena_selections and safe_idx == total_maps - 1:
            unassigned = [k for k in arena_selections.keys() if k not in bound_arena_keys]
            if unassigned:
                span_start = max(min_x + 6.0, -2.0)
                span_end = min(max_x - 3.5, float(e_pos[0]) - 3.2)
                for idx_u, sel_key in enumerate(unassigned):
                    ratio = (idx_u + 1) / (len(unassigned) + 1)
                    tx = span_start + (span_end - span_start) * ratio
                    triggers_doc[f"AutoCombat_{sel_key}"] = {
                        "Type": "CombatEncounter",
                        "Label": f"Encounter • {sel_key}",
                        "Position": [round(tx, 2), 0.0, 0.0],
                        "Radius": [1.35, 1.45],
                        "AutoTrigger": True,
                        "Repeatable": False,
                        "Payload": {"ArenaKey": sel_key},
                    }

        for trig_id, tr in triggers_doc.items():
            ttype = str(tr.get("Type") or "CombatEncounter")
            tpos = tr.get("Position") or [0.0, 0.0, 0.0]
            trad = tr.get("Radius") or [1.25, 1.35]
            payload = dict(tr.get("Payload") or {})
            is_cleared = str(trig_id) in cleared
            trig_obj = InteractableTrigger(
                trigger_id=str(trig_id), trigger_type=ttype,
                label=str(tr.get("Label") or trig_id).upper(),
                x=float(tpos[0]), y=float(tpos[1]), z=float(tpos[2]),
                radius_x=float(trad[0]), radius_z=float(trad[1]),
                auto_trigger=bool(tr.get("AutoTrigger", ttype == "CombatEncounter")),
                repeatable=bool(tr.get("Repeatable", ttype != "Chest")),
                triggered=is_cleared,
                color=TRIGGER_COLORS.get(ttype, (0.92, 0.74, 0.24)),
                payload=payload,
            )
            triggers.append(trig_obj)
            if ttype == "CombatEncounter" and not is_cleared:
                arena_key = str(payload.get("ArenaKey") or next(iter(arena_selections.keys()), "Starter"))
                unit_list = arena_selections.get(arena_key) or [1000]
                gy_guard = next((seg.y_top for seg in platforms if seg.contains_xz(trig_obj.x, trig_obj.z)), trig_obj.y)
                guard_actor = spawn_actor_from_db(f"guard_{trig_id}", unit_list[0], "enemy", trig_obj.x, gy_guard, trig_obj.z, facing=-1)
                guard_actor.name = f"{arena_key.upper()} GUARD"
                actors.append(guard_actor)

        gy = next((seg.y_top for seg in platforms if seg.contains_xz(lead_actor.x, lead_actor.z)), 0.0)
        lead_actor.y = gy

        wind_profile = WindProfile(strength=1.55, direction=1.0, gust_frequency=1.4, wind_streaks=True)
        parallax_layers = [
            ParallaxLayer(
                layer_id="outpost_horizon",
                kind="mountain_spires",
                z_depth=-24.0,
                parallax_x=0.18,
                parallax_y=0.06,
                base_y=-1.0,
                height=7.5,
                color_primary=theme.fog_color,
                color_secondary=theme.sky_top_color,
                alpha=0.75,
            )
        ]

        return WorldConstruct(
            map_id=map_id, sector_title=title, mode="exploration", theme=theme,
            platforms=platforms, props=props, formations=[], triggers=triggers,
            zones=zones, parallax_layers=parallax_layers, wind_profile=wind_profile,
            actors=actors,
            camera_bounds_x=(min_x + 4.5, max(min_x + 4.5, max_x - 4.5)),
            default_camera_pos=(lead_actor.x, lead_actor.y + 3.25, 9.8),
            metadata={"Information": info, "SequenceIndex": safe_idx, "SequenceTotal": total_maps, "MapSequence": seq},
            selected_actor_id=lead_actor.actor_id,
        )