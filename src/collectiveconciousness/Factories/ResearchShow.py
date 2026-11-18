import pygame
from typing import Optional, Dict, Callable, List, Any, Tuple
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    TacticalButton,
    ZZZ_PALETTE,
    draw_diagonal_stripes,
    draw_zzz_box,
    draw_skew_tag,
)
from .LoadoutFactory import resolve_portrait_path, get_cached_unit_image
from ..Database.Database import UnitConstruct, WeaponConstruct, TraitConstruct

# ==============================================================================
# CONFIGURATIONS & LAYOUT METRICS (ALMANAC UNIT DOSSIER - ZZZ EDITION)
# ==============================================================================
# Area gambar dalam dossier: (196 - 4) x (260 - 4) = 192 x 256 (Rasio 3:4)
ALMANAC_SHOW_CONFIG = {
    "texts": {
        "title_prefix": "INTEL DOSSIER  //  {unit_name}",
        "close_btn": "BACK",
        "unknown_unit": "Unknown Unit",
        "stats_header": "COMBAT & MOBILITY PARAMETERS",
        "passives_header": "PASSIVE TRAITS & DOCTRINES",
        "weapons_header": "EQUIPPED ABILITIES & ARMAMENT",
        "extra_header": "ADDITIONAL SPECIFICATIONS",
        "no_passives": "No Passive Traits Equipped",
        "no_weapons": "No Active Armament Data",
    },

    "modal_width": 850,
    "modal_height": 516,

    "padding_x": 20,
    "padding_y": 14,

    "left_col_width": 196,
    "portrait_height": 260,

    "close_btn_width": 88,
    "close_btn_height": 30,
    "scroll_speed": 26.0,
}

RESEARCH_SHOW_CONFIG = ALMANAC_SHOW_CONFIG

PRIMARY_STAT_BLOCKS: List[Tuple[str, str, str, float, Tuple[int, int, int]]] = [
    ("Health", "HEALTH", "HP", 300.0, ZZZ_PALETTE["volt_lime"]),
    ("Armor", "ARMOR", "ARM", 20.0, ZZZ_PALETTE["electric_cyan"]),
    ("Point", "DEPLOY POINT", "PTS", 10.0, ZZZ_PALETTE["street_orange"]),
    ("Movement", "MOVEMENT", "TILE", 8.0, (120, 225, 255)),
    ("Shield", "SHIELD", "SHD", 300.0, (165, 235, 255)),
    ("Damage", "FIREPOWER", "DMG", 200.0, ZZZ_PALETTE["hot_coral"]),
    ("Range", "RANGE", "RNG", 10.0, (195, 110, 255)),
]

WEAPON_STAT_PRIORITY: List[str] = [
    "damage",
    "armorpenetration",
    "armor_penetration",
    "penetration",
    "cost",
    "range",
    "ammo",
    "target",
    "area",
    "radius",
    "aoe",
    "cooldown",
    "trait",
    "traits",
    "effect",
    "description",
]

IGNORED_EXTRA_KEYS = {
    "id", "ID", "UnitID", "unit_id", "name", "Name", "raw_key", "parent_ref", "parent_id",
    "Parent", "parent", "children", "image_path", "Portrait", "portrait", "Unlocked", "unlocked",
    "Tier", "tier", "sub_domain", "subDomain", "Sub_Domain", "Stats", "Abilities", "PassivesDetails",
    "WeaponID", "weapon_id", "Weapon_ID", "PrimaryWeaponID", "weapons", "WeaponDetails",
    "Price", "price", "Cost", "cost"
}


def _humanize_key(raw_key: str) -> str:
    spaced = raw_key.replace("_", " ").strip()
    result = []
    for i, ch in enumerate(spaced):
        if i > 0 and ch.isupper() and spaced[i - 1].islower():
            result.append(" ")
        result.append(ch)
    return "".join(result).title()


def _format_value(val: Any) -> str:
    if isinstance(val, bool):
        return "Yes" if val else "No"
    if isinstance(val, float):
        return f"{val:.2f}".rstrip("0").rstrip(".")
    if isinstance(val, list):
        if not val:
            return "None"
        return ", ".join(str(x) for x in val)
    if isinstance(val, dict):
        return " | ".join(f"{_humanize_key(str(k))}: {_format_value(v)}" for k, v in val.items())
    return str(val)


def _get_weapon_stat_accent(raw_key: str) -> Tuple[int, int, int]:
    k = raw_key.lower().replace("_", "").replace(" ", "")
    if any(t in k for t in ("damage", "dmg", "power", "attack")):
        return ZZZ_PALETTE["hot_coral"]
    if any(t in k for t in ("pen", "pierce", "shred", "ap")):
        return ZZZ_PALETTE["street_orange"]
    if any(t in k for t in ("cost", "point", "pts", "energy")):
        return ZZZ_PALETTE["volt_lime"]
    if any(t in k for t in ("range", "rng", "radius", "aoe", "area")):
        return ZZZ_PALETTE["electric_cyan"]
    if any(t in k for t in ("ammo", "mag", "charge", "supply")):
        return ZZZ_PALETTE["volt_lime"]
    if any(t in k for t in ("target", "class", "type")):
        return (95, 235, 145)
    if any(t in k for t in ("trait", "effect", "status", "special")):
        return (195, 115, 255)
    return ZZZ_PALETTE["off_white"]


def resolve_full_unit_data(unit_data: Dict) -> Dict:
    if not isinstance(unit_data, dict):
        return {}

    full_data = dict(unit_data)
    unit_id = full_data.get("UnitID") or full_data.get("unit_id")
    unit_key_name = full_data.get("raw_key") or full_data.get("Name") or full_data.get("name")

    u_construct = None
    if unit_key_name:
        try:
            u_construct = UnitConstruct(unit_key_name)
        except Exception as e:
            print(f"[AlmanacShow] Warning UnitConstruct({unit_key_name}): {e}")

    if not isinstance(u_construct, dict) and unit_id:
        try:
            u_construct = UnitConstruct(unit_id)
        except Exception as e:
            print(f"[AlmanacShow] Warning UnitConstruct({unit_id}): {e}")

    if isinstance(u_construct, dict):
        for k, v in u_construct.items():
            if k in IGNORED_EXTRA_KEYS and k not in (
                "Stats", "Abilities", "PassivesDetails", "Name", "name",
                "UnitID", "Portrait", "sub_domain", "Unlocked", "unlocked", "Tier"
            ):
                continue
            if k not in full_data or full_data[k] in (None, "") or k in ("Stats", "Abilities", "PassivesDetails", "Name"):
                full_data[k] = v

    stats = full_data.get("Stats") if isinstance(full_data.get("Stats"), dict) else {}
    abilities = full_data.get("Abilities") if isinstance(full_data.get("Abilities"), list) else []

    if not abilities and isinstance(stats.get("AbilityIDs"), list):
        resolved_abilities = []
        for ab_id in stats["AbilityIDs"]:
            try:
                w_data = WeaponConstruct(ab_id)
                if isinstance(w_data, dict):
                    resolved_abilities.append(w_data)
                else:
                    resolved_abilities.append({"Name": f"Ability #{ab_id}", "AbilityID": ab_id})
            except Exception:
                resolved_abilities.append({"Name": f"Ability #{ab_id}", "AbilityID": ab_id})
        full_data["Abilities"] = resolved_abilities

    return full_data


class StatBlockCardWidget(UIWidget):
    """Kotak Stat Parameter bergaya ZZZ dengan segmented progress bar."""

    def __init__(
        self,
        title: str,
        value_num: float,
        unit_suffix: str,
        max_ref: float,
        accent_color: Tuple[int, int, int],
        width: int = 170,
        height: int = 72,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.value_num = value_num
        self.max_ref = max(1.0, max_ref)
        self.accent_color = accent_color
        self.style_scope = style_scope or {}

        val_str = _format_value(value_num)

        self._lbl_title = UILabel(
            text=title.upper(),
            font_size=10,
            text_color=ZZZ_PALETTE["text_muted"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._lbl_value = UILabel(
            text=val_str,
            font_size=20,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._lbl_unit = UILabel(
            text=unit_suffix.upper(),
            font_size=10,
            text_color=accent_color,
            is_bold=True,
            style_scope=self.style_scope
        )

        self.add(self._lbl_title)
        self.add(self._lbl_value)
        self.add(self._lbl_unit)
        self.reposition_children()

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def reposition_children(self):
        self._lbl_title.set_position(self.x + 12, self.y + 8)
        self._lbl_value.set_position(self.x + 12, self.y + 24)
        self._lbl_unit.set_position(self.x + self.width - self._lbl_unit.width - 12, self.y + 33)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height

        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 2, w, h), border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], (x, y, w, h), border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (x, y, w, h), width=1, border_radius=10)

        bar_x = x + 12
        bar_y = y + h - 13
        bar_w = w - 24
        segments = 8
        seg_gap = 3
        seg_w = (bar_w - seg_gap * (segments - 1)) // segments
        ratio = max(0.0, min(1.0, self.value_num / self.max_ref)) if self.value_num > 0 else 0.0
        active_segs = max(1, int(round(ratio * segments))) if self.value_num > 0 else 0

        for i in range(segments):
            sx = bar_x + i * (seg_w + seg_gap)
            col = self.accent_color if i < active_segs else ZZZ_PALETTE["asphalt_dark"]
            pygame.draw.rect(surface, col, (sx, bar_y, seg_w, 5), border_radius=2)


class PassiveBlockWidget(UIWidget):
    """Kotak Passive Trait bergaya ZZZ dengan badge nilai & deskripsi dari Traits DB."""

    def __init__(
        self,
        passive_name: str,
        is_empty_placeholder: bool = False,
        width: int = 260,
        height: int = 48,
        style_scope: Optional[dict] = None
    ):
        self.is_empty_placeholder = is_empty_placeholder
        self.style_scope = style_scope or {}

        display_name = passive_name
        badge_text = "NONE" if is_empty_placeholder else "PASSIVE"
        desc_text = ""

        if not is_empty_placeholder:
            trait_info = TraitConstruct(passive_name)
            if isinstance(trait_info, dict):
                display_name = trait_info.get("name", passive_name)
                params = trait_info.get("params", [])
                if params:
                    val_p = params[0]
                    badge_text = f"+{val_p}" if ("regen" in display_name.lower() or "repair" in display_name.lower()) else val_p
                desc_text = str(trait_info.get("description", "")).strip()
            elif "-" in passive_name:
                parts = passive_name.rsplit("-", 1)
                if parts[1].strip().replace(".", "", 1).isdigit():
                    display_name = parts[0].strip()
                    badge_text = parts[1].strip()

        actual_h = 34 if is_empty_placeholder else (50 if desc_text else 36)
        super().__init__(width=width, height=actual_h)
        self.has_desc = bool(desc_text)

        tag_color = ZZZ_PALETTE["text_muted"] if is_empty_placeholder else ZZZ_PALETTE["ink_black"]
        name_color = ZZZ_PALETTE["text_muted"] if is_empty_placeholder else ZZZ_PALETTE["off_white"]

        self._lbl_name = UILabel(
            text=display_name.upper(),
            font_size=11,
            text_color=name_color,
            is_bold=not is_empty_placeholder,
            style_scope=self.style_scope
        )
        self._lbl_tag = UILabel(
            text=badge_text,
            font_size=10,
            text_color=tag_color,
            is_bold=True,
            style_scope=self.style_scope
        )
        self._lbl_desc: Optional[UILabel] = None
        if desc_text:
            self._lbl_desc = UILabel(
                text=desc_text,
                font_size=9,
                text_color=ZZZ_PALETTE["text_muted"],
                is_bold=False,
                style_scope=self.style_scope
            )
            self.add(self._lbl_desc)

        self.add(self._lbl_name)
        self.add(self._lbl_tag)
        self.reposition_children()

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def reposition_children(self):
        if self._lbl_desc:
            self._lbl_name.set_position(self.x + 14, self.y + 7)
            self._lbl_tag.set_position(self.x + self.width - self._lbl_tag.width - 14, self.y + 7)
            self._lbl_desc.set_position(self.x + 14, self.y + 27)
        else:
            self._lbl_name.set_position(self.x + 14, self.y + (self.height - self._lbl_name.height) // 2)
            self._lbl_tag.set_position(self.x + self.width - self._lbl_tag.width - 14, self.y + (self.height - self._lbl_tag.height) // 2)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height

        bg = ZZZ_PALETTE["asphalt_dark"] if self.is_empty_placeholder else ZZZ_PALETTE["card_surface"]
        border = ZZZ_PALETTE["border_rim"]

        pygame.draw.rect(surface, bg, (x, y, w, h), border_radius=9)
        pygame.draw.rect(surface, border, (x, y, w, h), width=1, border_radius=9)

        if not self.is_empty_placeholder:
            pill_w = self._lbl_tag.width + 18
            pill_h = 19
            pill_x = x + w - pill_w - 6
            pill_y = (y + 5) if self._lbl_desc else (y + (h - pill_h) // 2)
            draw_skew_tag(surface, pygame.Rect(pill_x, pill_y, pill_w, pill_h), ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"], skew=5)


class WeaponStatBoxWidget(UIWidget):
    """Kotak individual untuk setiap stat milik Weapon/Ability."""

    def __init__(
        self,
        stat_label: str,
        stat_value: str,
        accent_color: Tuple[int, int, int],
        width: int = 120,
        height: int = 46,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.accent_color = accent_color
        self.style_scope = style_scope or {}

        short_label = stat_label.upper()
        if short_label == "ARMOR PENETRATION":
            short_label = "ARMOR PEN"

        self._lbl_key = UILabel(
            text=short_label,
            font_size=9,
            text_color=ZZZ_PALETTE["text_muted"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._lbl_val = UILabel(
            text=stat_value,
            font_size=13,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )

        self.add(self._lbl_key)
        self.add(self._lbl_val)
        self.reposition_children()

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def reposition_children(self):
        self._lbl_key.set_position(self.x + 12, self.y + 6)
        self._lbl_val.set_position(self.x + 12, self.y + 22)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height

        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], (x, y, w, h), border_radius=8)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (x, y, w, h), width=1, border_radius=8)
        pygame.draw.rect(surface, self.accent_color, (x + 1, y + 7, 4, h - 14), border_radius=2)


class KeyValueBlockWidget(UIWidget):
    """Kotak Key-Value bergaya ZZZ untuk atribut tambahan unit."""

    def __init__(
        self,
        key_text: str,
        val_text: str,
        width: int = 260,
        height: int = 32,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.style_scope = style_scope or {}

        self._lbl_key = UILabel(text=key_text.upper(), font_size=10, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=self.style_scope)
        self._lbl_val = UILabel(text=val_text, font_size=12, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=self.style_scope)

        self.add(self._lbl_key)
        self.add(self._lbl_val)
        self.reposition_children()

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def reposition_children(self):
        self._lbl_key.set_position(self.x + 12, self.y + (self.height - self._lbl_key.height) // 2)
        self._lbl_val.set_position(self.x + self.width - self._lbl_val.width - 12, self.y + (self.height - self._lbl_val.height) // 2)

    def do_render(self, surface: pygame.Surface):
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], (self.x, self.y, self.width, self.height), border_radius=8)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (self.x, self.y, self.width, self.height), width=1, border_radius=8)


class WeaponCardWidget(UIWidget):
    """Kartu Weapon/Ability bergaya ZZZ W-Engine / Skill Module."""

    def __init__(
        self,
        weapon_dict: Dict[str, Any],
        index: int = 0,
        width: int = 540,
        style_scope: Optional[dict] = None
    ):
        self.style_scope = style_scope or {}
        w_name = weapon_dict.get("Name") or weapon_dict.get("name") or f"Ability #{index + 1}"
        ab_id = weapon_dict.get("AbilityID") or weapon_dict.get("ability_id") or weapon_dict.get("id")
        sub_dom = weapon_dict.get("sub_domain")

        damage_val = None
        iteration_val = None
        for k, v in weapon_dict.items():
            kl = str(k).lower().strip()
            if kl in ("damage", "dmg"):
                damage_val = v
            elif kl in ("iteration", "iterations"):
                iteration_val = v

        has_damage = damage_val is not None and str(damage_val).strip() != ""

        raw_specs: List[Tuple[str, str, str, Tuple[int, int, int]]] = []
        for k, v in weapon_dict.items():
            if k in ("name", "Name", "id", "ID", "AbilityID", "ability_id", "sub_domain", "TraitDetails"):
                continue
            if v is None or str(v).strip() == "":
                continue

            kl = str(k).lower().strip()

            if kl in ("iteration", "iterations"):
                if has_damage:
                    continue
                if isinstance(v, (int, float)) and v <= 1:
                    continue

            if kl in ("damage", "dmg"):
                val_str = _format_value(v)
                if iteration_val is not None and str(iteration_val).strip() != "":
                    try:
                        iter_num = float(iteration_val)
                        if iter_num > 1:
                            val_str = f"{val_str}x{_format_value(iteration_val)}"
                    except (ValueError, TypeError):
                        if str(iteration_val).strip() not in ("0", "1"):
                            val_str = f"{val_str}x{_format_value(iteration_val)}"
            else:
                val_str = _format_value(v)

            norm_k = kl.replace(" ", "")
            raw_specs.append((
                norm_k,
                _humanize_key(str(k)),
                val_str,
                _get_weapon_stat_accent(str(k))
            ))

        def _priority_index(item: Tuple[str, str, str, Tuple[int, int, int]]) -> Tuple[int, str]:
            nk = item[0]
            for idx_p, key_p in enumerate(WEAPON_STAT_PRIORITY):
                if nk == key_p or key_p in nk:
                    return (idx_p, nk)
            return (len(WEAPON_STAT_PRIORITY), nk)

        raw_specs.sort(key=_priority_index)

        cols = 4
        pad_x = 12
        gap_x = 8
        gap_y = 7
        box_h = 46
        inner_w = width - pad_x * 2
        single_box_w = (inner_w - gap_x * (cols - 1)) // cols

        placements: List[Tuple[int, int, int, str, str, Tuple[int, int, int]]] = []
        cur_col = 0
        cur_row = 0

        for norm_k, label_str, val_str, accent in raw_specs:
            needs_wide = len(val_str) > 10 or norm_k in ("trait", "traits", "effect", "description")
            span = 2 if needs_wide else 1

            if cur_col + span > cols:
                cur_row += 1
                cur_col = 0

            box_w = single_box_w * span + gap_x * (span - 1)
            rel_x = pad_x + cur_col * (single_box_w + gap_x)
            rel_y = 38 + cur_row * (box_h + gap_y)
            placements.append((rel_x, rel_y, box_w, label_str, val_str, accent))

            cur_col += span
            if cur_col >= cols:
                cur_row += 1
                cur_col = 0

        total_rows = (cur_row + 1) if (cur_col > 0 or not placements) else cur_row
        total_rows = max(1, total_rows)
        calc_height = 38 + total_rows * box_h + (total_rows - 1) * gap_y + 12

        super().__init__(width=width, height=calc_height)

        self._w_slot = UILabel(
            text=f"SLOT 0{index + 1}",
            font_size=10,
            text_color=ZZZ_PALETTE["ink_black"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._w_title = UILabel(
            text=str(w_name).upper(),
            font_size=12,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )

        self.cat_text = str(sub_dom).upper() if sub_dom else ""
        self._w_cat = UILabel(
            text=self.cat_text,
            font_size=9,
            text_color=ZZZ_PALETTE["ink_black"],
            is_bold=True,
            style_scope=self.style_scope
        )

        self.id_text = f"ID #{ab_id}" if ab_id is not None else ""
        self._w_id = UILabel(
            text=self.id_text,
            font_size=9,
            text_color=ZZZ_PALETTE["text_muted"],
            is_bold=True,
            style_scope=self.style_scope
        )

        self.add(self._w_slot)
        self.add(self._w_title)
        if self.cat_text:
            self.add(self._w_cat)
        if self.id_text:
            self.add(self._w_id)

        self._stat_boxes: List[Tuple[WeaponStatBoxWidget, int, int]] = []
        if not placements:
            fallback_box = WeaponStatBoxWidget(
                stat_label="TYPE",
                stat_value="Standard Combat Ability",
                accent_color=ZZZ_PALETTE["volt_lime"],
                width=inner_w,
                height=box_h,
                style_scope=self.style_scope
            )
            self.add(fallback_box)
            self._stat_boxes.append((fallback_box, pad_x, 38))
        else:
            for rx, ry, bw, l_str, v_str, acc in placements:
                s_box = WeaponStatBoxWidget(
                    stat_label=l_str,
                    stat_value=v_str,
                    accent_color=acc,
                    width=bw,
                    height=box_h,
                    style_scope=self.style_scope
                )
                self.add(s_box)
                self._stat_boxes.append((s_box, rx, ry))

        self.reposition_children()

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def reposition_children(self):
        self._w_slot.set_position(self.x + 20, self.y + 9)
        self._w_title.set_position(self.x + 82, self.y + 8)

        right_cursor = self.x + self.width - 14
        if self.id_text:
            self._w_id.set_position(right_cursor - self._w_id.width, self.y + 9)
            right_cursor -= (self._w_id.width + 18)

        if self.cat_text:
            self._w_cat.set_position(right_cursor - self._w_cat.width, self.y + 9)

        for box, rx, ry in self._stat_boxes:
            box.set_position(self.x + rx, self.y + ry)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height

        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 3, w, h), border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], (x, y, w, h), border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (x, y, w, h), width=1, border_radius=10)
        pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (x + 10, y + 30), (x + w - 10, y + 30), 2)

        draw_skew_tag(surface, pygame.Rect(x + 12, y + 7, 60, 17), ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"], skew=5)

        if self.cat_text:
            cw = self._w_cat.width + 18
            cx = self._w_cat.x - 9
            draw_skew_tag(surface, pygame.Rect(cx, y + 7, cw, 17), ZZZ_PALETTE["street_orange"], ZZZ_PALETTE["ink_black"], skew=5)


class AlmanacShowWidget(UIWidget):
    """Panel Modal Almanac Dossier bergaya Zenless Zone Zero."""

    def __init__(
        self,
        unit_data: Dict,
        on_close: Optional[Callable[[], None]] = None,
        width: int = ALMANAC_SHOW_CONFIG["modal_width"],
        height: int = ALMANAC_SHOW_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.style_scope = style_scope or {}
        self.unit_data = resolve_full_unit_data(unit_data or {})
        self.on_close = on_close
        self.cfg = ALMANAC_SHOW_CONFIG
        txt_cfg = self.cfg["texts"]

        self.scroll_y: float = 0.0
        self.max_scroll_y: float = 0.0
        self.total_content_h: float = 0.0

        stats = self.unit_data.get("Stats") if isinstance(self.unit_data.get("Stats"), dict) else {}
        unit_name = self.unit_data.get("Name") or self.unit_data.get("name") or txt_cfg["unknown_unit"]
        tier_val = str(self.unit_data.get("Tier", self.unit_data.get("tier", "I")))
        is_unlocked = bool(self.unit_data.get("Unlocked", self.unit_data.get("unlocked", False)))
        division_val = str(self.unit_data.get("sub_domain") or "Combat Unit").upper()
        unit_id_val = self.unit_data.get("UnitID", self.unit_data.get("id", "-"))

        class_list = stats.get("Class") if isinstance(stats.get("Class"), list) else []
        class_str = " / ".join(str(c).upper() for c in class_list) if class_list else division_val

        left_w = self.cfg["left_col_width"]
        port_h = self.cfg["portrait_height"]
        img_path = resolve_portrait_path(self.unit_data)
        self._portrait_surf = get_cached_unit_image(img_path, left_w - 4, port_h - 4)

        self._title_label = UILabel(
            text=txt_cfg["title_prefix"].format(unit_name=str(unit_name).upper()),
            font_size=16,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._subtitle_label = UILabel(
            text=f"DIVISION: {division_val}   //   TIER {tier_val}   //   UNIT ID #{unit_id_val}",
            font_size=10,
            text_color=ZZZ_PALETTE["volt_lime"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._btn_close = TacticalButton(
            text=txt_cfg["close_btn"],
            width=self.cfg["close_btn_width"],
            height=self.cfg["close_btn_height"],
            is_red=True,
            on_click=self._handle_close_click,
            style_scope=self.style_scope
        )
        self.add(self._title_label)
        self.add(self._subtitle_label)
        self.add(self._btn_close)

        self.is_unlocked = is_unlocked
        status_text = "STATUS: UNLOCKED" if is_unlocked else "STATUS: LOCKED"
        status_color = ZZZ_PALETTE["ink_black"] if is_unlocked else ZZZ_PALETTE["off_white"]

        self._status_lbl = UILabel(text=status_text, font_size=11, text_color=status_color, is_bold=True, style_scope=self.style_scope)
        self._tier_badge_lbl = UILabel(text=f"TIER {tier_val}", font_size=10, text_color=ZZZ_PALETTE["ink_black"], is_bold=True, style_scope=self.style_scope)

        self._class_title_lbl = UILabel(text="UNIT CLASSIFICATION", font_size=9, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=self.style_scope)
        self._class_val_lbl = UILabel(text=class_str, font_size=13, text_color=ZZZ_PALETTE["volt_lime"], is_bold=True, style_scope=self.style_scope)

        self._div_title_lbl = UILabel(text="BRANCH DIVISION", font_size=9, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=self.style_scope)
        self._div_val_lbl = UILabel(text=division_val, font_size=13, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=self.style_scope)

        self.add(self._status_lbl)
        self.add(self._tier_badge_lbl)
        self.add(self._class_title_lbl)
        self.add(self._class_val_lbl)
        self.add(self._div_title_lbl)
        self.add(self._div_val_lbl)

        right_w = width - left_w - 56
        right_h = height - 76
        self.details_container = UIWidget(width=right_w, height=right_h)
        self._build_boxed_sections(right_w, stats)
        self.add(self.details_container)

        self.reposition_children()

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def _handle_close_click(self, event):
        if self.on_close:
            self.on_close()

    def _add_section_header(self, title: str, curr_y: int) -> int:
        lbl = UILabel(
            text=f"//  {title}",
            font_size=11,
            text_color=ZZZ_PALETTE["volt_lime"],
            is_bold=True,
            style_scope=self.style_scope
        )
        lbl._rel_x = 4
        lbl._rel_y = curr_y
        self.details_container.add(lbl)
        return curr_y + 20

    def _build_boxed_sections(self, content_w: int, stats: Dict[str, Any]):
        txt_cfg = self.cfg["texts"]
        curr_y = 6
        inner_w = content_w - 10

        stat_cards: List[StatBlockCardWidget] = []
        handled_stat_keys = {"AbilityIDs", "Passives", "Class"}

        cols = 3
        gap_x = 10
        card_w = (inner_w - gap_x * (cols - 1)) // cols
        card_h = 72

        for key_name, label_title, suffix, max_ref, color in PRIMARY_STAT_BLOCKS:
            if key_name in stats and isinstance(stats[key_name], (int, float)) and not isinstance(stats[key_name], bool):
                handled_stat_keys.add(key_name)
                stat_cards.append(
                    StatBlockCardWidget(
                        title=label_title,
                        value_num=float(stats[key_name]),
                        unit_suffix=suffix,
                        max_ref=max_ref,
                        accent_color=color,
                        width=card_w,
                        height=card_h,
                        style_scope=self.style_scope
                    )
                )

        for k, v in stats.items():
            if k not in handled_stat_keys and isinstance(v, (int, float)) and not isinstance(v, bool):
                handled_stat_keys.add(k)
                stat_cards.append(
                    StatBlockCardWidget(
                        title=_humanize_key(str(k)),
                        value_num=float(v),
                        unit_suffix="VAL",
                        max_ref=max(100.0, float(v) * 1.5),
                        accent_color=ZZZ_PALETTE["street_orange"],
                        width=card_w,
                        height=card_h,
                        style_scope=self.style_scope
                    )
                )

        if stat_cards:
            curr_y = self._add_section_header(txt_cfg["stats_header"], curr_y)
            for idx, card in enumerate(stat_cards):
                r = idx // cols
                c = idx % cols
                card._rel_x = 4 + c * (card_w + gap_x)
                card._rel_y = curr_y + r * (card_h + 8)
                self.details_container.add(card)

            total_rows = (len(stat_cards) + cols - 1) // cols
            curr_y += total_rows * (card_h + 8) + 8

        passives = stats.get("Passives") if isinstance(stats.get("Passives"), list) else []
        curr_y = self._add_section_header(txt_cfg["passives_header"], curr_y)

        if not passives:
            empty_p = PassiveBlockWidget(
                passive_name=txt_cfg["no_passives"],
                is_empty_placeholder=True,
                width=inner_w,
                height=34,
                style_scope=self.style_scope
            )
            empty_p._rel_x = 4
            empty_p._rel_y = curr_y
            self.details_container.add(empty_p)
            curr_y += empty_p.height + 12
        else:
            for p_name in passives:
                p_card = PassiveBlockWidget(
                    passive_name=str(p_name),
                    is_empty_placeholder=False,
                    width=inner_w,
                    style_scope=self.style_scope
                )
                p_card._rel_x = 4
                p_card._rel_y = curr_y
                self.details_container.add(p_card)
                curr_y += p_card.height + 8
            curr_y += 4

        abilities = self.unit_data.get("Abilities") if isinstance(self.unit_data.get("Abilities"), list) else []
        curr_y = self._add_section_header(txt_cfg["weapons_header"], curr_y)

        if not abilities:
            no_w_box = KeyValueBlockWidget(
                key_text="Armament Status",
                val_text=txt_cfg["no_weapons"],
                width=inner_w,
                height=34,
                style_scope=self.style_scope
            )
            no_w_box._rel_x = 4
            no_w_box._rel_y = curr_y
            self.details_container.add(no_w_box)
            curr_y += no_w_box.height + 12
        else:
            for idx, ab_item in enumerate(abilities):
                if isinstance(ab_item, dict):
                    w_card = WeaponCardWidget(
                        weapon_dict=ab_item,
                        index=idx,
                        width=inner_w,
                        style_scope=self.style_scope
                    )
                    w_card._rel_x = 4
                    w_card._rel_y = curr_y
                    self.details_container.add(w_card)
                    curr_y += w_card.height + 8
            curr_y += 4

        extra_items: List[Tuple[str, str]] = []
        for k, v in self.unit_data.items():
            if k in IGNORED_EXTRA_KEYS or v is None or str(v).strip() == "":
                continue
            extra_items.append((_humanize_key(str(k)), _format_value(v)))

        if extra_items:
            curr_y = self._add_section_header(txt_cfg["extra_header"], curr_y)
            e_cols = 2
            e_gap = 10
            e_w = (inner_w - e_gap) // e_cols
            e_h = 32
            for idx, (ek, ev) in enumerate(extra_items):
                r = idx // e_cols
                c = idx % e_cols
                box = KeyValueBlockWidget(
                    key_text=ek,
                    val_text=ev,
                    width=e_w,
                    height=e_h,
                    style_scope=self.style_scope
                )
                box._rel_x = 4 + c * (e_w + e_gap)
                box._rel_y = curr_y + r * (e_h + 6)
                self.details_container.add(box)

            e_rows = (len(extra_items) + e_cols - 1) // e_cols
            curr_y += e_rows * (e_h + 6) + 8

        self.total_content_h = float(curr_y)
        visible_h = float(self.height - 78)
        self.max_scroll_y = max(0.0, self.total_content_h - visible_h)

    def reposition_children(self):
        pad_x = self.cfg["padding_x"]
        pad_y = self.cfg["padding_y"]
        left_w = self.cfg["left_col_width"]
        port_h = self.cfg["portrait_height"]

        self._title_label.set_position(self.x + pad_x, self.y + pad_y)
        self._subtitle_label.set_position(self.x + pad_x, self.y + pad_y + 22)
        self._btn_close.set_position(self.x + self.width - pad_x - self.cfg["close_btn_width"], self.y + 13)

        left_x = self.x + pad_x
        top_body_y = self.y + 66

        self._tier_badge_lbl.set_position(left_x + 15, top_body_y + 8)

        status_y = top_body_y + port_h + 8
        self._status_lbl.set_position(
            left_x + (left_w - self._status_lbl.width) // 2,
            status_y + (26 - self._status_lbl.height) // 2
        )

        card1_y = top_body_y + port_h + 42
        self._class_title_lbl.set_position(left_x + 14, card1_y + 7)
        self._class_val_lbl.set_position(left_x + 14, card1_y + 23)

        card2_y = top_body_y + port_h + 98
        self._div_title_lbl.set_position(left_x + 14, card2_y + 7)
        self._div_val_lbl.set_position(left_x + 14, card2_y + 23)

        base_container_x = left_x + left_w + 18
        base_container_y = top_body_y + 2 + int(self.scroll_y)
        self.details_container.set_position(base_container_x, base_container_y)

        for child in self.details_container.children:
            rel_x = getattr(child, '_rel_x', 0)
            rel_y = getattr(child, '_rel_y', 0)
            child.set_position(base_container_x + rel_x, base_container_y + rel_y)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible or not self.enabled:
            return False

        if event.type == pygame.MOUSEWHEEL:
            if self.rect.collidepoint(pygame.mouse.get_pos()):
                self.scroll_y += event.y * self.cfg["scroll_speed"]
                self.scroll_y = max(-self.max_scroll_y, min(0.0, self.scroll_y))
                self.reposition_children()
                return True

        return super().handle_event(event)

    def draw(self, surface: pygame.Surface):
        if not self.visible:
            return

        self.do_render(surface)

        self._title_label.draw(surface)
        self._subtitle_label.draw(surface)
        self._btn_close.draw(surface)
        self._tier_badge_lbl.draw(surface)
        self._status_lbl.draw(surface)
        self._class_title_lbl.draw(surface)
        self._class_val_lbl.draw(surface)
        self._div_title_lbl.draw(surface)
        self._div_val_lbl.draw(surface)

        left_w = self.cfg["left_col_width"]
        clip_x = self.x + self.cfg["padding_x"] + left_w + 14
        clip_y = self.y + 66
        clip_w = self.width - (clip_x - self.x) - 18
        clip_h = self.height - 78

        old_clip = surface.get_clip()
        surface.set_clip(pygame.Rect(clip_x, clip_y, clip_w, clip_h))
        self.details_container.draw(surface)
        surface.set_clip(old_clip)

        if self.max_scroll_y > 0 and self.total_content_h > clip_h:
            track_x = clip_x + clip_w - 5
            track_y = clip_y + 6
            track_h = clip_h - 12
            thumb_h = max(24, int(track_h * (clip_h / self.total_content_h)))
            scroll_ratio = abs(self.scroll_y) / self.max_scroll_y
            thumb_y = track_y + int((track_h - thumb_h) * scroll_ratio)
            pygame.draw.rect(surface, ZZZ_PALETTE["volt_lime"], (track_x, thumb_y, 3, thumb_h), border_radius=2)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        pad_x = self.cfg["padding_x"]
        left_w = self.cfg["left_col_width"]
        port_h = self.cfg["portrait_height"]

        draw_zzz_box(surface, self.rect, bg_color=ZZZ_PALETTE["asphalt_panel"], border_color=ZZZ_PALETTE["border_rim"], shadow_offset=6, border_radius=14)

        header_rect = pygame.Rect(x + 2, y + 2, w - 4, 54)
        draw_diagonal_stripes(surface, header_rect, ZZZ_PALETTE["card_surface"], (25, 27, 34), stripe_w=8, gap=8, border_radius=12)
        pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 56), (x + w - 2, y + 56), 2)

        left_x = x + pad_x
        top_body_y = y + 66

        # 1. Portrait Block 3:4
        port_rect = pygame.Rect(left_x, top_body_y, left_w, port_h)
        draw_zzz_box(surface, port_rect, bg_color=ZZZ_PALETTE["asphalt_dark"], border_color=ZZZ_PALETTE["border_rim"], shadow_offset=3, border_radius=12)
        if self._portrait_surf:
            surface.blit(self._portrait_surf, (left_x + 2, top_body_y + 2))

        draw_skew_tag(surface, pygame.Rect(left_x + 6, top_body_y + 5, 62, 20), ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"], skew=6)

        # 2. Status Pill Block
        status_y = top_body_y + port_h + 8
        status_bg = ZZZ_PALETTE["volt_lime"] if self.is_unlocked else ZZZ_PALETTE["hot_coral"]
        status_rect = pygame.Rect(left_x, status_y, left_w, 26)
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (left_x + 2, status_y + 2, left_w, 26), border_radius=8)
        pygame.draw.rect(surface, status_bg, status_rect, border_radius=8)
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], status_rect, width=2, border_radius=8)

        # 3. Unit Classification Block
        card1_y = top_body_y + port_h + 42
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], (left_x, card1_y, left_w, 48), border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (left_x, card1_y, left_w, 48), width=1, border_radius=10)

        # 4. Branch Division Block
        card2_y = top_body_y + port_h + 98
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], (left_x, card2_y, left_w, 48), border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (left_x, card2_y, left_w, 48), width=1, border_radius=10)

        # 5. Right Dossier Container Frame
        right_x = left_x + left_w + 14
        right_w = w - (right_x - x) - pad_x
        right_h = h - 78
        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], (right_x, top_body_y, right_w, right_h), border_radius=12)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (right_x, top_body_y, right_w, right_h), width=1, border_radius=12)


class AlmanacShowFactory:
    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def create_almanac_show_page(
        self,
        unit_data: Dict,
        on_close: Optional[Callable[[], None]] = None
    ) -> UIWidget:
        return AlmanacShowWidget(
            unit_data=unit_data,
            on_close=on_close,
            width=ALMANAC_SHOW_CONFIG["modal_width"],
            height=ALMANAC_SHOW_CONFIG["modal_height"],
            style_scope=self.factory.style_scope
        )

    def create_research_show_page(
        self,
        unit_data: Dict,
        on_close: Optional[Callable[[], None]] = None
    ) -> UIWidget:
        return self.create_almanac_show_page(unit_data=unit_data, on_close=on_close)


ResearchShowWidget = AlmanacShowWidget
ResearchShowFactory = AlmanacShowFactory