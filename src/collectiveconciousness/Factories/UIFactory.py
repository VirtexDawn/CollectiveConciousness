import os
import json
import pygame
import pytweening
from typing import Callable, Optional, Tuple, List, Dict, Iterable, Any
from ..Database.PortraitMapper import get_portrait_mapper
from ..Database import Database as db_module

try:
    from pytmx.util_pygame import load_pygame as load_tmx_pygame
except Exception:
    load_tmx_pygame = None

# ==============================================================================
# OBSIDIAN & ANTIQUE GOLD TACTICAL PALETTE
# ==============================================================================
PALETTE: Dict[str, Tuple[int, ...]] = {
    "bg_deep": (10, 14, 18),
    "glass_dark": (11, 15, 20, 232),
    "glass_panel": (15, 20, 26, 235),
    "glass_header": (20, 26, 34, 244),
    "glass_tray": (12, 16, 22, 220),
    "card_bg": (20, 26, 34, 236),
    "card_hover": (30, 38, 48, 245),
    "card_active": (36, 34, 26, 248),
    "card_equipped": (24, 38, 32, 244),

    "border_subtle": (64, 62, 56, 215),
    "border_bright": (148, 134, 102, 240),
    "border_cyan": (212, 175, 55, 255),
    "border_gold": (235, 196, 78, 255),
    "border_green": (58, 186, 118, 255),
    "border_red": (214, 68, 68, 255),

    "accent_blue": (176, 138, 52),
    "accent_blue_hover": (208, 166, 68),
    "accent_cyan": (212, 175, 55),
    "accent_gold": (238, 200, 88),
    "accent_green": (46, 168, 104),
    "accent_green_hover": (62, 192, 122),
    "accent_red": (196, 56, 56),
    "accent_red_hover": (222, 72, 72),

    "text_primary": (244, 240, 232),
    "text_secondary": (196, 190, 178),
    "text_muted": (136, 132, 124),
    "ink_black": (8, 10, 14),
}


# ==============================================================================
# O(1) CACHED SURFACE & TEXT RENDERER
# ==============================================================================
class RenderCache:
    _box_cache: Dict[Tuple, pygame.Surface] = {}
    _vignette_cache: Dict[Tuple[int, int, int], pygame.Surface] = {}
    _text_cache: Dict[Tuple, pygame.Surface] = {}
    _wrap_cache: Dict[Tuple, List[str]] = {}
    _fonts: Dict[Tuple[str, int, bool], pygame.font.Font] = {}

    @classmethod
    def font(cls, size: int, bold: bool = True, family: str = "Segoe UI") -> pygame.font.Font:
        key = (family, int(size), bool(bold))
        f = cls._fonts.get(key)
        if f is None:
            f = pygame.font.SysFont(family, int(size), bold=bold)
            cls._fonts[key] = f
        return f

    @classmethod
    def box(
        cls,
        w: int,
        h: int,
        fill: Tuple[int, ...],
        border: Optional[Tuple[int, ...]] = None,
        border_w: int = 1,
        radius: int = 3,
        top_highlight: bool = False,
    ) -> pygame.Surface:
        w, h = max(1, int(w)), max(1, int(h))
        key = (w, h, fill, border, border_w, radius, top_highlight)
        surf = cls._box_cache.get(key)
        if surf is not None:
            return surf

        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        rect = pygame.Rect(0, 0, w, h)
        r = min(radius, w // 2, h // 2)
        pygame.draw.rect(surf, fill, rect, border_radius=r)

        if top_highlight and h > 6:
            hl = pygame.Surface((max(1, w - 4), 1), pygame.SRCALPHA)
            hl.fill((238, 200, 88, 52))
            surf.blit(hl, (2, 1))

        if border is not None and border_w > 0:
            pygame.draw.rect(surf, border, rect, width=border_w, border_radius=r)

        cls._box_cache[key] = surf
        return surf

    @classmethod
    def vignette(cls, w: int, h: int, darkness: int = 195) -> pygame.Surface:
        w, h = max(1, int(w)), max(1, int(h))
        key = (w, h, int(darkness))
        cached = cls._vignette_cache.get(key)
        if cached is not None:
            return cached

        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        surf.fill((8, 12, 16, darkness))
        cx, cy = w // 2, int(h * 0.48)
        max_r = max(w, h) // 2
        steps = 18
        for i in range(steps, 0, -1):
            t = i / float(steps)
            rad_x = int(max_r * 0.85 * t)
            rad_y = int(max_r * 0.95 * t)
            alpha = int(darkness * (t ** 1.6))
            pygame.draw.ellipse(
                surf,
                (14, 20, 26, alpha),
                pygame.Rect(cx - rad_x, cy - rad_y, rad_x * 2, rad_y * 2),
            )
        cls._vignette_cache[key] = surf
        return surf

    @classmethod
    def text(
        cls,
        content: str,
        size: int = 14,
        color: Tuple[int, int, int] = (244, 240, 232),
        bold: bool = True,
        max_width: Optional[int] = None,
        family: str = "Segoe UI",
    ) -> pygame.Surface:
        txt = str(content)
        mw = int(max_width) if max_width is not None else 0
        key = (family, size, bold, color, txt, mw)
        surf = cls._text_cache.get(key)
        if surf is not None:
            return surf

        fnt = cls.font(size, bold=bold, family=family)
        if mw > 12 and fnt.size(txt)[0] > mw:
            trimmed = txt
            while len(trimmed) > 1 and fnt.size(trimmed + "...")[0] > mw:
                trimmed = trimmed[:-1]
            txt = trimmed + "..."

        surf = fnt.render(txt, True, color)
        cls._text_cache[key] = surf
        return surf

    @classmethod
    def wrap_lines(cls, content: str, size: int, max_width: int, bold: bool = False, family: str = "Segoe UI") -> List[str]:
        mw = max(40, int(max_width))
        key = (family, size, bold, mw, str(content))
        cached = cls._wrap_cache.get(key)
        if cached is not None:
            return cached

        fnt = cls.font(size, bold=bold, family=family)
        lines: List[str] = []
        for raw_para in str(content).splitlines() or [""]:
            words = raw_para.split(" ")
            cur = ""
            for w in words:
                cand = f"{cur} {w}".strip() if cur else w
                if fnt.size(cand)[0] <= mw:
                    cur = cand
                else:
                    if cur:
                        lines.append(cur)
                    cur = w
            if cur:
                lines.append(cur)
        cls._wrap_cache[key] = lines
        return lines

    @classmethod
    def trim_if_needed(cls):
        if len(cls._box_cache) > 600:
            cls._box_cache.clear()
        if len(cls._text_cache) > 1500:
            cls._text_cache.clear()


# ==============================================================================
# PYTWEENING KINETIC ANIMATION ENGINE
# ==============================================================================
class _TweenTask:
    __slots__ = ("key", "duration", "delay", "elapsed", "ease_fn", "on_step", "on_complete")

    def __init__(self, key: Any, duration: float, delay: float, ease_fn: Callable[[float], float], on_step: Callable[[float], None], on_complete: Optional[Callable[[], None]]):
        self.key = key
        self.duration = max(0.001, float(duration))
        self.delay = max(0.0, float(delay))
        self.elapsed = 0.0
        self.ease_fn = ease_fn
        self.on_step = on_step
        self.on_complete = on_complete


class TweenEngine:
    def __init__(self):
        self._tasks: Dict[Any, _TweenTask] = {}

    @staticmethod
    def resolve_ease(name: str) -> Callable[[float], float]:
        return getattr(pytweening, name, pytweening.easeOutCubic)

    def tween_value(
        self,
        key: Any,
        start_val: float,
        end_val: float,
        setter: Callable[[float], None],
        duration: float = 0.22,
        ease: str = "easeOutCubic",
        delay: float = 0.0,
        on_complete: Optional[Callable[[], None]] = None,
    ):
        def _step(t: float):
            setter(start_val + (end_val - start_val) * t)

        self._tasks[key] = _TweenTask(key, duration, delay, self.resolve_ease(ease), _step, on_complete)

    def clear(self):
        self._tasks.clear()

    def update(self, dt: float):
        if not self._tasks:
            return
        done: List[Any] = []
        for key, task in list(self._tasks.items()):
            if task.delay > 0.0:
                task.delay -= dt
                continue
            task.elapsed += dt
            raw = min(1.0, task.elapsed / task.duration)
            task.on_step(task.ease_fn(raw))
            if raw >= 1.0:
                done.append(key)
                if task.on_complete:
                    task.on_complete()
        for k in done:
            self._tasks.pop(k, None)


# ==============================================================================
# PYTMX TACTICAL MAP BACKDROP & THUMBNAIL RENDERER (ASPECT FILL)
# ==============================================================================
class TMXTacticalBackdrop:
    _surface_cache: Dict[Tuple[str, int, int], pygame.Surface] = {}

    @classmethod
    def render_tmx_surface(cls, tmx_path: Optional[str], width: int, height: int) -> Optional[pygame.Surface]:
        if not tmx_path or not load_tmx_pygame or not os.path.isfile(tmx_path):
            return None
        tw, th = max(1, int(width)), max(1, int(height))
        key = (os.path.abspath(tmx_path), tw, th)
        if key in cls._surface_cache:
            return cls._surface_cache[key]

        try:
            tmx_data = load_tmx_pygame(tmx_path)
            map_w = max(1, tmx_data.width * tmx_data.tilewidth)
            map_h = max(1, tmx_data.height * tmx_data.tileheight)
            raw_surf = pygame.Surface((map_w, map_h), pygame.SRCALPHA)

            for layer in tmx_data.visible_layers:
                if hasattr(layer, "tiles"):
                    for x, y, tile_img in layer.tiles():
                        if tile_img:
                            raw_surf.blit(tile_img, (x * tmx_data.tilewidth, y * tmx_data.tileheight))
                elif hasattr(layer, "image") and layer.image:
                    raw_surf.blit(layer.image, (getattr(layer, "offsetx", 0), getattr(layer, "offsety", 0)))

            for obj_group in getattr(tmx_data, "objectgroups", []):
                for obj in obj_group:
                    ox, oy = int(getattr(obj, "x", 0)), int(getattr(obj, "y", 0))
                    pygame.draw.circle(raw_surf, PALETTE["accent_gold"], (ox, oy), 6)
                    pygame.draw.circle(raw_surf, PALETTE["ink_black"], (ox, oy), 6, 2)

            # Aspect Fill (tanpa stretch maupun fit letterbox)
            scale = max(tw / map_w, th / map_h)
            nw, nh = max(tw, int(round(map_w * scale))), max(th, int(round(map_h * scale)))
            scaled = pygame.transform.smoothscale(raw_surf, (nw, nh))
            out = pygame.Surface((tw, th), pygame.SRCALPHA)
            out.blit(scaled, (0, 0), area=pygame.Rect((nw - tw) // 2, (nh - th) // 2, tw, th))

            cls._surface_cache[key] = out
            return out
        except Exception:
            return None


# ==============================================================================
# CENTRALIZED IMAGE & ICON ASSET CACHE (100% ASPECT FILL)
# ==============================================================================
class AssetCache:
    _raw_images: Dict[str, pygame.Surface] = {}
    _filled_images: Dict[Tuple[str, int, int, int, float], pygame.Surface] = {}
    _icons: Dict[Tuple[str, int, int], pygame.Surface] = {}

    @classmethod
    def _load_raw(cls, img_path: str) -> Optional[pygame.Surface]:
        if not img_path:
            return None
        norm = str(img_path)
        if norm in cls._raw_images:
            return cls._raw_images[norm]
        surf: Optional[pygame.Surface] = None
        if os.path.isfile(norm):
            try:
                loaded = pygame.image.load(norm)
                surf = loaded.convert_alpha() if pygame.display.get_surface() else loaded
            except Exception:
                surf = None
        if surf is None:
            try:
                surf = get_portrait_mapper().get_decal(norm, size=None, use_alpha=True, smooth=True)
            except Exception:
                surf = None
        if surf is not None:
            cls._raw_images[norm] = surf
        return surf

    @classmethod
    def get_icon(cls, icon_name: str, size: int = 18) -> Optional[pygame.Surface]:
        if not icon_name:
            return None
        s = max(1, int(size))
        key = (str(icon_name).strip(), s, s)
        if key not in cls._icons:
            surf = get_portrait_mapper().get_icon(icon_name, size=(s, s), smooth=True)
            if surf is not None:
                cls._icons[key] = surf
        return cls._icons.get(key)

    @classmethod
    def get_aspect_fill(
        cls,
        img_path: Optional[str],
        width: int,
        height: int,
        border_radius: int = 3,
        anchor_y: float = 0.5,
    ) -> Optional[pygame.Surface]:
        if not img_path:
            return None
        tw, th = max(1, int(width)), max(1, int(height))
        ay = max(0.0, min(1.0, float(anchor_y)))
        key = (str(img_path), tw, th, int(border_radius), round(ay, 3))
        if key in cls._filled_images:
            return cls._filled_images[key]
        raw = cls._load_raw(img_path)
        if raw is None:
            return None
        sw, sh = raw.get_size()
        if sw <= 0 or sh <= 0:
            return None
        scale = max(tw / sw, th / sh)
        nw, nh = max(tw, int(round(sw * scale))), max(th, int(round(sh * scale)))
        scaled = pygame.transform.smoothscale(raw, (nw, nh))
        out = pygame.Surface((tw, th), pygame.SRCALPHA)
        crop_x = max(0, (nw - tw) // 2)
        crop_y = max(0, min(nh - th, int(round((nh - th) * ay))))
        out.blit(scaled, (0, 0), area=pygame.Rect(crop_x, crop_y, tw, th))
        if border_radius > 0:
            mask = pygame.Surface((tw, th), pygame.SRCALPHA)
            pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, tw, th), border_radius=border_radius)
            out.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        cls._filled_images[key] = out
        return out

    @classmethod
    def get_fitted(cls, img_path: Optional[str], width: int, height: int) -> Optional[pygame.Surface]:
        """Alias kompatibilitas yang memaksa seluruh pemanggilan lama memakai Aspect Fill."""
        return cls.get_aspect_fill(img_path, width, height, border_radius=0, anchor_y=0.25)

    @classmethod
    def warmup(cls, portrait_paths: Iterable[str] = (), thumbnail_paths: Iterable[str] = (), tmx_paths: Iterable[str] = ()):
        for icon_name in ("Blueprint", "Diamond", "Cash"):
            for sz in (15, 16, 18, 20):
                cls.get_icon(icon_name, sz)
        for p in set(filter(None, portrait_paths)):
            cls.get_aspect_fill(p, 74, 74, border_radius=2, anchor_y=0.22)
            cls.get_aspect_fill(p, 240, 320, border_radius=4, anchor_y=0.22)
            cls.get_aspect_fill(p, 150, 200, border_radius=3, anchor_y=0.22)
        for t in set(filter(None, thumbnail_paths)):
            cls.get_aspect_fill(t, 236, 108, border_radius=3, anchor_y=0.5)
        for m in set(filter(None, tmx_paths)):
            TMXTacticalBackdrop.render_tmx_surface(m, 236, 108)


def resolve_portrait_path(unit_data: Dict) -> Optional[str]:
    if not isinstance(unit_data, dict):
        return None
    cached = unit_data.get("image_path")
    if cached and os.path.isfile(str(cached)):
        return str(cached)
    return get_portrait_mapper().resolve_portrait_path(unit_data)


# ==============================================================================
# COMPLETE UNIT TELEMETRY EXTRACTORS (ALL STATS, DATABASE TRAITS & DESCRIPTION)
# ==============================================================================
_STAT_PRIORITY: List[str] = [
    "Health", "HP", "MaxHealth", "MaxHP",
    "Armor", "Armour", "Shield", "Barrier",
    "Point", "AP", "ActionPoints", "MaxPoint",
    "Damage", "Attack", "Power", "Firepower",
    "Speed", "Movement", "Move", "Agility",
    "Range", "AttackRange", "Sight", "Vision",
    "Accuracy", "HitRate", "Evasion", "Dodge",
    "CritRate", "Critical", "CritChance", "CritDamage", "CritMult",
    "Penetration", "ArmorPen", "Resistance", "MagicResist",
    "Regen", "HealthRegen", "Morale", "Energy",
]

_STAT_LABEL_MAP: Dict[str, str] = {
    "Health": "HEALTH",
    "HP": "HEALTH",
    "MaxHealth": "MAX HP",
    "MaxHP": "MAX HP",
    "Armor": "ARMOR",
    "Armour": "ARMOR",
    "Shield": "SHIELD",
    "Point": "AP POOL",
    "AP": "AP POOL",
    "ActionPoints": "AP POOL",
    "MaxPoint": "MAX AP",
    "Speed": "SPEED",
    "Movement": "MOVE",
    "Range": "RANGE",
    "Sight": "SIGHT",
    "Vision": "VISION",
    "Accuracy": "ACCURACY",
    "Evasion": "EVASION",
    "Dodge": "DODGE",
    "CritRate": "CRIT RATE",
    "Critical": "CRITICAL",
    "CritChance": "CRIT %",
    "CritDamage": "CRIT DMG",
    "Penetration": "ARMOR PEN",
    "Resistance": "RESIST",
    "Regen": "REGEN",
    "Morale": "MORALE",
}

_NON_STAT_KEYS = {
    "id", "UnitID", "AbilityID", "WeaponID", "TraitID",
    "Name", "name", "Nickname", "Class", "Gender", "Portrait", "PortraitAssets",
    "sub_domain", "Description", "description", "Lore", "lore", "Summary", "summary",
    "Abilities", "AbilityIDs", "Weapons", "EquippedWeapons", "EquippedWeaponIDs",
    "SaveSlotIndex", "PassivesDetails", "Traits", "traits",
    "Passive", "passive", "Passives", "passives", "Perks", "perks",
    "Unlocked", "unlocked", "raw_key", "key_name", "Key", "image_path",
}


def _humanize_stat_key(raw_key: str) -> str:
    if raw_key in _STAT_LABEL_MAP:
        return _STAT_LABEL_MAP[raw_key]
    out = []
    for i, ch in enumerate(str(raw_key)):
        if ch == "_":
            out.append(" ")
        elif i > 0 and ch.isupper() and str(raw_key)[i - 1].islower():
            out.append(" " + ch)
        else:
            out.append(ch)
    return "".join(out).strip().upper()


def _format_num(val: Any) -> str:
    if isinstance(val, float):
        return f"{int(val)}" if val.is_integer() else f"{val:.1f}"
    return str(val)


def extract_unit_description(unit_data: Dict[str, Any]) -> str:
    """Mengambil kolom Description unit secara independen untuk bilah Description tersendiri."""
    if not isinstance(unit_data, dict):
        return "No unit description registered in database."
    info = unit_data.get("Information") if isinstance(unit_data.get("Information"), dict) else {}
    for src in (unit_data, info):
        for key in ("Description", "description", "Lore", "lore", "Bio", "bio", "Summary", "summary"):
            val = src.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return "No unit description registered in database."


def extract_all_unit_stats(unit_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Mengekstrak SELURUH statistik numerik unit dari Stats['Default'] & Stats['Total'],
    dan mengecualikan field array/struktur seperti Passive / Passives / Traits.
    """
    if not isinstance(unit_data, dict):
        return []

    raw_stats = unit_data.get("Stats")
    default_map: Dict[str, Any] = {}
    total_map: Dict[str, Any] = {}
    bonus_map: Dict[str, Any] = {}

    if isinstance(raw_stats, dict):
        has_nested = any(isinstance(v, dict) for v in raw_stats.values())
        if has_nested:
            if isinstance(raw_stats.get("Default"), dict):
                default_map = dict(raw_stats["Default"])
            if isinstance(raw_stats.get("Total"), dict):
                total_map = dict(raw_stats["Total"])
            for b_key in ("Bonus", "Modifier", "Modifiers", "Equipment", "Buffs", "Assigned"):
                if isinstance(raw_stats.get(b_key), dict):
                    for bk, bv in raw_stats[b_key].items():
                        if isinstance(bv, (int, float)) and not isinstance(bv, bool):
                            bonus_map[bk] = bv
            for k, v in raw_stats.items():
                if k not in ("Default", "Total", "Bonus", "Modifier", "Modifiers", "Equipment", "Buffs", "Assigned"):
                    if isinstance(v, dict):
                        for sk, sv in v.items():
                            total_map.setdefault(sk, sv)
                    else:
                        total_map.setdefault(k, v)
            if not default_map:
                default_map = dict(total_map)
            if not total_map:
                total_map = dict(default_map)
        else:
            default_map = dict(raw_stats)
            total_map = dict(raw_stats)
    else:
        for k, v in unit_data.items():
            if k not in _NON_STAT_KEYS and isinstance(v, (int, float)) and not isinstance(v, bool):
                default_map[k] = v
                total_map[k] = v

    all_keys: List[str] = []
    seen = set()
    for p_key in _STAT_PRIORITY:
        for src in (total_map, default_map, bonus_map):
            if p_key in src and p_key not in seen and p_key not in _NON_STAT_KEYS:
                seen.add(p_key)
                all_keys.append(p_key)
    for src in (total_map, default_map, bonus_map):
        for k in src.keys():
            if k not in seen and k not in _NON_STAT_KEYS:
                seen.add(k)
                all_keys.append(k)

    result: List[Dict[str, Any]] = []
    for k in all_keys:
        base_v = default_map.get(k, total_map.get(k, 0))
        tot_v = total_map.get(k, base_v)
        if isinstance(base_v, (dict, list, tuple, set)) or isinstance(tot_v, (dict, list, tuple, set)):
            continue
        if isinstance(base_v, str) and base_v.strip().startswith(("[", "{")):
            continue

        delta_num: float = 0.0
        if isinstance(base_v, (int, float)) and isinstance(tot_v, (int, float)) and not isinstance(base_v, bool):
            delta_num = float(tot_v) - float(base_v)
        elif isinstance(bonus_map.get(k), (int, float)):
            delta_num = float(bonus_map[k])

        delta_str = ""
        if abs(delta_num) > 1e-6:
            sign = "+" if delta_num > 0 else ""
            delta_str = f"{sign}{_format_num(delta_num)}"

        result.append({
            "key": k,
            "label": _humanize_stat_key(k),
            "base": base_v,
            "total": tot_v,
            "base_str": _format_num(base_v),
            "total_str": _format_num(tot_v),
            "delta": delta_num,
            "delta_str": delta_str,
        })
    return result


def extract_unit_traits(unit_data: Dict[str, Any]) -> List[Dict[str, str]]:
    """
    Membaca hasil konstruksi Trait SQLite ([ID, Value, ...]) dari Database.py
    (PassivesDetails / Traits / parse_traits) untuk ditampilkan di Almanac & Loadout.
    """
    if not isinstance(unit_data, dict):
        return []

    constructed_traits: List[Dict[str, Any]] = []
    if isinstance(unit_data.get("PassivesDetails"), list) and unit_data["PassivesDetails"]:
        constructed_traits = unit_data["PassivesDetails"]
    elif (
        isinstance(unit_data.get("Traits"), list)
        and unit_data["Traits"]
        and isinstance(unit_data["Traits"][0], dict)
    ):
        constructed_traits = unit_data["Traits"]
    else:
        raw_entries: List[Any] = []
        stats = unit_data.get("Stats") if isinstance(unit_data.get("Stats"), dict) else {}
        for branch in (unit_data, stats, stats.get("Default"), stats.get("Assigned"), stats.get("Total")):
            if isinstance(branch, dict):
                for key in ("Passive", "Passives", "Traits"):
                    val = branch.get(key)
                    if isinstance(val, str) and val.strip().startswith("["):
                        try:
                            val = json.loads(val)
                        except Exception:
                            val = None
                    if isinstance(val, list):
                        if val and not isinstance(val[0], (list, tuple, dict)):
                            raw_entries.append(val)
                        else:
                            raw_entries.extend(val)
        if raw_entries:
            constructed_traits = db_module.parse_traits(raw_entries, use_cache=True)

    formatted_list: List[Dict[str, str]] = []
    seen = set()
    for tr in constructed_traits:
        if not isinstance(tr, dict):
            continue
        tid = tr.get("trait_id") if tr.get("trait_id") is not None else tr.get("TraitID")
        disp_name = str(tr.get("display_name") or tr.get("name") or tr.get("Name") or "TRAIT").strip()
        base_name = str(tr.get("name") or tr.get("Name") or disp_name).strip()
        params = tr.get("params") if isinstance(tr.get("params"), list) else []
        desc = str(tr.get("description") or tr.get("Description") or "").strip()

        dedup_key = f"id_{tid}_{tuple(params)}" if tid is not None else disp_name.lower()
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        badge = ""
        if params and disp_name.lower() == base_name.lower():
            badge = " / ".join(_format_num(p) for p in params)

        formatted_list.append({
            "name": disp_name.upper(),
            "badge": badge,
            "desc": desc if desc else f"Trait {disp_name} active during combat.",
        })

    return formatted_list


def extract_unit_arsenal(unit_data: Dict[str, Any], equipped_ids: Optional[List[int]] = None) -> List[Dict[str, Any]]:
    """Mengekstrak seluruh Weapons dan Abilities unit secara terpisah dari Description."""
    if not isinstance(unit_data, dict):
        return []

    eq_set = {int(x) for x in (equipped_ids or []) if x is not None}
    items: List[Dict[str, Any]] = []
    seen = set()

    def _add_entry(entry: Any, source_tag: str):
        if isinstance(entry, (int, str)):
            try:
                constructed = db_module.WeaponConstruct(entry)
                if isinstance(constructed, dict):
                    entry = constructed
                else:
                    return
            except Exception:
                return
        if not isinstance(entry, dict):
            return

        ab_id = entry.get("AbilityID") if entry.get("AbilityID") is not None else entry.get("WeaponID")
        name = str(entry.get("Name") or entry.get("name") or "Unknown Armament").strip()
        dedup_key = f"id_{ab_id}" if ab_id is not None else name.lower()
        if dedup_key in seen:
            return
        seen.add(dedup_key)

        is_eq = (ab_id is not None and int(ab_id) in eq_set) or source_tag == "EQUIPPED"
        sub_dom = str(entry.get("sub_domain") or entry.get("Type") or source_tag).upper()
        items.append({
            "id": ab_id,
            "name": name.upper(),
            "category": sub_dom,
            "is_equipped": is_eq,
            "damage": entry.get("Damage", 0),
            "iteration": max(1, int(entry.get("Iteration", 1) or 1)),
            "penetration": entry.get("Penetration", 0),
            "range": entry.get("Range", entry.get("MaxRange", "—")),
            "cost": entry.get("Cost", entry.get("AP", 1)),
            "cooldown": entry.get("Cooldown", 0),
            "desc": str(entry.get("Description") or entry.get("description") or entry.get("Effect") or "Standard tactical armament module.").strip(),
        })

    for w_key in ("EquippedWeapons", "Weapons", "weapons"):
        raw_w = unit_data.get(w_key)
        if isinstance(raw_w, list):
            for w in raw_w:
                _add_entry(w, "WEAPON")
        elif isinstance(raw_w, dict):
            for w in raw_w.values():
                _add_entry(w, "WEAPON")

    raw_ab = unit_data.get("Abilities")
    if isinstance(raw_ab, list):
        for ab in raw_ab:
            _add_entry(ab, "ABILITY")

    return items


# ==============================================================================
# SIGNATURE ODYSSEY-STYLE PRIMITIVES (DIAMONDS, BRACKETS, STAT PILLARS)
# ==============================================================================
def draw_diamond_pip(
    surf: pygame.Surface,
    cx: int,
    cy: int,
    radius: int = 7,
    fill: Tuple[int, ...] = (24, 30, 38, 245),
    border: Tuple[int, ...] = (212, 175, 55, 255),
    active: bool = False,
):
    pts = [(cx, cy - radius), (cx + radius, cy), (cx, cy + radius), (cx - radius, cy)]
    pygame.draw.polygon(surf, fill, pts)
    pygame.draw.polygon(surf, border, pts, width=1)
    if active and radius >= 5:
        ir = max(2, radius - 4)
        inner_pts = [(cx, cy - ir), (cx + ir, cy), (cx, cy + ir), (cx - ir, cy)]
        pygame.draw.polygon(surf, border, inner_pts)


def draw_corner_brackets(
    surf: pygame.Surface,
    rect: pygame.Rect,
    color: Tuple[int, ...] = (212, 175, 55, 255),
    length: int = 9,
    thickness: int = 2,
):
    x1, y1, x2, y2 = rect.left, rect.top, rect.right - 1, rect.bottom - 1
    pygame.draw.line(surf, color, (x1, y1), (x1 + length, y1), thickness)
    pygame.draw.line(surf, color, (x1, y1), (x1, y1 + length), thickness)
    pygame.draw.line(surf, color, (x2, y1), (x2 - length, y1), thickness)
    pygame.draw.line(surf, color, (x2, y1), (x2, y1 + length), thickness)
    pygame.draw.line(surf, color, (x1, y2), (x1 + length, y2), thickness)
    pygame.draw.line(surf, color, (x1, y2), (x1, y2 - length), thickness)
    pygame.draw.line(surf, color, (x2, y2), (x2 - length, y2), thickness)
    pygame.draw.line(surf, color, (x2, y2), (x2, y2 - length), thickness)


def draw_keycap(surf: pygame.Surface, x: int, y: int, key_label: str, desc_label: str = "") -> int:
    k_surf = RenderCache.text(key_label, size=10, color=PALETTE["ink_black"], bold=True)
    kw = max(22, k_surf.get_width() + 12)
    kh = 20
    surf.blit(RenderCache.box(kw, kh, PALETTE["text_primary"], border=PALETTE["border_gold"], border_w=1, radius=4), (x, y))
    surf.blit(k_surf, (x + (kw - k_surf.get_width()) // 2, y + (kh - k_surf.get_height()) // 2))
    total_w = kw
    if desc_label:
        d_surf = RenderCache.text(desc_label, size=11, color=PALETTE["text_secondary"], bold=True)
        surf.blit(d_surf, (x + kw + 8, y + (kh - d_surf.get_height()) // 2))
        total_w += 8 + d_surf.get_width()
    return total_w


def draw_stat_pillar(
    surf: pygame.Surface,
    rect: pygame.Rect,
    title: str,
    value_str: str,
    secondary_str: str = "",
    accent: Tuple[int, int, int] = (212, 175, 55),
):
    cx = rect.centerx
    draw_diamond_pip(surf, cx, rect.y + 9, radius=5, fill=PALETTE["glass_header"], border=accent, active=True)

    t_surf = RenderCache.text(title.upper(), size=10, color=PALETTE["text_secondary"], bold=True, max_width=rect.width - 28)
    tx = cx - t_surf.get_width() // 2
    ty = rect.y + 20
    surf.blit(t_surf, (tx, ty))

    line_y = ty + t_surf.get_height() // 2
    line_w = min(22, max(8, (rect.width - t_surf.get_width() - 20) // 2))
    if line_w > 5:
        pygame.draw.line(surf, PALETTE["border_subtle"], (tx - 5 - line_w, line_y), (tx - 5, line_y), 1)
        pygame.draw.line(surf, PALETTE["border_subtle"], (tx + t_surf.get_width() + 5, line_y), (tx + t_surf.get_width() + 5 + line_w, line_y), 1)

    v_surf = RenderCache.text(value_str, size=20, color=PALETTE["text_primary"], bold=True, max_width=rect.width - 10)
    vy = rect.y + 37
    if secondary_str:
        s_surf = RenderCache.text(secondary_str, size=20, color=accent, bold=True, max_width=rect.width // 2)
        total_vw = v_surf.get_width() + 18 + s_surf.get_width()
        vx = cx - total_vw // 2
        surf.blit(v_surf, (vx, vy))
        draw_diamond_pip(surf, vx + v_surf.get_width() + 9, vy + v_surf.get_height() // 2, radius=4, fill=accent, border=accent)
        surf.blit(s_surf, (vx + v_surf.get_width() + 18, vy))
    else:
        surf.blit(v_surf, (cx - v_surf.get_width() // 2, vy))


# ==============================================================================
# LIGHTWEIGHT REUSABLE UI CONTROLS
# ==============================================================================
class SmoothScrollView:
    def __init__(self):
        self.scroll_y: float = 0.0
        self.content_height: int = 0
        self.viewport: pygame.Rect = pygame.Rect(0, 0, 10, 10)

    def set_metrics(self, viewport: pygame.Rect, content_height: int):
        self.viewport = viewport
        self.content_height = max(viewport.height, int(content_height))
        max_scroll = max(0.0, float(self.content_height - self.viewport.height))
        if self.scroll_y > max_scroll:
            self.scroll_y = max_scroll
        elif self.scroll_y < 0.0:
            self.scroll_y = 0.0

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.MOUSEWHEEL:
            if self.viewport.collidepoint(pygame.mouse.get_pos()):
                max_scroll = max(0.0, float(self.content_height - self.viewport.height))
                self.scroll_y = max(0.0, min(max_scroll, self.scroll_y - event.y * 44.0))
                return True
        return False

    def draw_scrollbar(self, surf: pygame.Surface):
        if self.content_height <= self.viewport.height:
            return
        track_x = self.viewport.right - 6
        track_h = self.viewport.height - 8
        track_y = self.viewport.y + 4
        surf.blit(RenderCache.box(4, track_h, (16, 20, 26, 200), radius=2), (track_x, track_y))

        ratio = self.viewport.height / float(self.content_height)
        thumb_h = max(28, int(track_h * ratio))
        max_scroll = max(1.0, float(self.content_height - self.viewport.height))
        thumb_y = track_y + int((track_h - thumb_h) * (self.scroll_y / max_scroll))
        surf.blit(RenderCache.box(4, thumb_h, PALETTE["accent_gold"], radius=2), (track_x, thumb_y))


def draw_button(
    surf: pygame.Surface,
    rect: pygame.Rect,
    label: str,
    mouse_pos: Tuple[int, int],
    variant: str = "default",
    disabled: bool = False,
    font_size: int = 12,
    radius: int = 3,
) -> bool:
    hovered = (not disabled) and rect.collidepoint(mouse_pos)
    if disabled:
        fill = (18, 22, 28, 200)
        border = PALETTE["border_subtle"]
        txt_col = PALETTE["text_muted"]
    elif variant == "blue":
        fill = PALETTE["accent_blue_hover"] if hovered else PALETTE["accent_blue"]
        border = PALETTE["border_gold"] if hovered else PALETTE["border_bright"]
        txt_col = PALETTE["ink_black"]
    elif variant == "green":
        fill = PALETTE["accent_green_hover"] if hovered else PALETTE["accent_green"]
        border = PALETTE["text_primary"] if hovered else PALETTE["border_green"]
        txt_col = PALETTE["text_primary"]
    elif variant == "red":
        fill = PALETTE["accent_red_hover"] if hovered else PALETTE["accent_red"]
        border = PALETTE["text_primary"] if hovered else PALETTE["border_red"]
        txt_col = PALETTE["text_primary"]
    else:
        fill = PALETTE["card_hover"] if hovered else PALETTE["card_bg"]
        border = PALETTE["border_gold"] if hovered else PALETTE["border_subtle"]
        txt_col = PALETTE["text_primary"]

    surf.blit(RenderCache.box(rect.width, rect.height, fill, border=border, border_w=1, radius=radius, top_highlight=not disabled), rect.topleft)
    if label:
        t_surf = RenderCache.text(label, size=font_size, color=txt_col, bold=True, max_width=rect.width - 12)
        surf.blit(t_surf, (rect.centerx - t_surf.get_width() // 2, rect.centery - t_surf.get_height() // 2))
    return hovered


def draw_modal_frame(
    surf: pygame.Surface,
    rect: pygame.Rect,
    title: str,
    subtitle: str = "",
    badge_text: str = "",
    badge_color: Tuple[int, int, int] = (176, 138, 52),
):
    surf.blit(RenderCache.box(rect.width, rect.height, PALETTE["glass_panel"], border=PALETTE["border_subtle"], border_w=1, radius=4, top_highlight=True), rect.topleft)
    hdr_rect = pygame.Rect(rect.x + 1, rect.y + 1, rect.width - 2, 54)
    surf.blit(RenderCache.box(hdr_rect.width, hdr_rect.height, PALETTE["glass_header"], radius=3), hdr_rect.topleft)
    pygame.draw.line(surf, PALETTE["border_subtle"], (hdr_rect.left, hdr_rect.bottom), (hdr_rect.right, hdr_rect.bottom), 1)

    draw_diamond_pip(surf, hdr_rect.x + 20, hdr_rect.centery, radius=7, fill=PALETTE["card_bg"], border=PALETTE["accent_gold"], active=True)

    t_y = hdr_rect.y + (9 if subtitle else 16)
    surf.blit(RenderCache.text(title.upper(), size=17, color=PALETTE["text_primary"], bold=True, max_width=rect.width - 260), (hdr_rect.x + 38, t_y))
    if subtitle:
        surf.blit(RenderCache.text(subtitle, size=11, color=PALETTE["accent_gold"], bold=True, max_width=rect.width - 260), (hdr_rect.x + 38, hdr_rect.y + 32))

    if badge_text:
        b_surf = RenderCache.text(badge_text, size=11, color=PALETTE["text_primary"], bold=True)
        bw = max(112, b_surf.get_width() + 26)
        bx = hdr_rect.right - bw - 14
        by = hdr_rect.y + 14
        surf.blit(RenderCache.box(bw, 26, PALETTE["card_bg"], border=badge_color, border_w=1, radius=3), (bx, by))
        surf.blit(b_surf, (bx + (bw - b_surf.get_width()) // 2, by + (26 - b_surf.get_height()) // 2))