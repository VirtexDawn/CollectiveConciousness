import pygame
from typing import Optional, Dict, Callable, List, Any, Tuple
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    ZZZModalPanel,
    ZZZScrollContainer,
    ZZZStatCard,
    ZZZKeyValueCard,
    ZZZ_PALETTE,
    draw_zzz_box,
    draw_skew_tag,
    resolve_portrait_path,
    get_cached_unit_image,
)
from ..Database.Database import UnitConstruct, WeaponConstruct, TraitConstruct

ALMANAC_SHOW_CONFIG = {
    "texts": {
        "title_prefix": "INTEL DOSSIER  //  {unit_name}",
        "unknown_unit": "Unknown Unit",
        "stats_header": "COMBAT & MOBILITY PARAMETERS",
        "passives_header": "PASSIVE TRAITS & DOCTRINES",
        "weapons_header": "EQUIPPED ABILITIES & ARMAMENT",
        "extra_header": "ADDITIONAL SPECIFICATIONS",
        "no_passives": "No Passive Traits Equipped",
        "no_weapons": "No Active Armament Data",
    },
    "modal_width": 1220,
    "modal_height": 720,
    "padding_x": 26,
    "left_col_width": 264,
    "portrait_height": 344,
    "scroll_speed": 34.0,
}

RESEARCH_SHOW_CONFIG = ALMANAC_SHOW_CONFIG

PRIMARY_STAT_BLOCKS = [
    ("Health", "HEALTH", "HP", 300.0, ZZZ_PALETTE["volt_lime"]),
    ("Armor", "ARMOR", "ARM", 20.0, ZZZ_PALETTE["electric_cyan"]),
    ("Point", "DEPLOY POINT", "PTS", 10.0, ZZZ_PALETTE["street_orange"]),
    ("Movement", "MOVEMENT", "TILE", 8.0, (120, 225, 255)),
    ("Shield", "SHIELD", "SHD", 300.0, (165, 235, 255)),
    ("Damage", "FIREPOWER", "DMG", 200.0, ZZZ_PALETTE["hot_coral"]),
    ("Range", "RANGE", "RNG", 10.0, (195, 110, 255)),
]

WEAPON_STAT_PRIORITY = [
    "damage", "armorpenetration", "armor_penetration", "penetration", "cost",
    "range", "ammo", "target", "area", "radius", "aoe", "cooldown", "trait", "traits", "effect", "description",
]

IGNORED_EXTRA_KEYS = {
    "id", "ID", "UnitID", "unit_id", "name", "Name", "raw_key", "parent_ref", "parent_id",
    "Parent", "parent", "children", "image_path", "Portrait", "portrait", "Unlocked", "unlocked",
    "Tier", "tier", "sub_domain", "subDomain", "Sub_Domain", "Stats", "Abilities", "PassivesDetails",
    "WeaponID", "weapon_id", "Weapon_ID", "PrimaryWeaponID", "weapons", "WeaponDetails", "Price", "price", "Cost", "cost"
}


def _humanize_key(raw_key: str) -> str:
    spaced = raw_key.replace("_", " ").strip()
    return "".join((" " + ch if i > 0 and ch.isupper() and spaced[i - 1].islower() else ch) for i, ch in enumerate(spaced)).title()


def _format_value(val: Any) -> str:
    if isinstance(val, bool):
        return "Yes" if val else "No"
    if isinstance(val, float):
        return f"{val:.2f}".rstrip("0").rstrip(".")
    if isinstance(val, list):
        return ", ".join(str(x) for x in val) if val else "None"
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
    unit_key = full_data.get("raw_key") or full_data.get("Name") or full_data.get("name")

    u_construct = None
    for ref in (unit_key, unit_id):
        if ref and not isinstance(u_construct, dict):
            try:
                u_construct = UnitConstruct(ref)
            except Exception:
                pass

    if isinstance(u_construct, dict):
        for k, v in u_construct.items():
            if k not in IGNORED_EXTRA_KEYS or k in ("Stats", "Abilities", "PassivesDetails", "Name", "name", "UnitID", "Portrait", "sub_domain", "Unlocked", "unlocked", "Tier"):
                if k not in full_data or full_data[k] in (None, "") or k in ("Stats", "Abilities", "PassivesDetails", "Name"):
                    full_data[k] = v

    stats = full_data.get("Stats") if isinstance(full_data.get("Stats"), dict) else {}
    if not full_data.get("Abilities") and isinstance(stats.get("AbilityIDs"), list):
        resolved = []
        for ab_id in stats["AbilityIDs"]:
            try:
                w_data = WeaponConstruct(ab_id)
                resolved.append(w_data if isinstance(w_data, dict) else {"Name": f"Ability #{ab_id}", "AbilityID": ab_id})
            except Exception:
                resolved.append({"Name": f"Ability #{ab_id}", "AbilityID": ab_id})
        full_data["Abilities"] = resolved
    return full_data


class PassiveBlockWidget(UIWidget):
    def __init__(self, passive_name: str, is_empty: bool = False, width: int = 360, style_scope: Optional[dict] = None):
        self.is_empty = is_empty
        display_name, badge_text, desc_text = passive_name, ("NONE" if is_empty else "PASSIVE"), ""

        if not is_empty:
            t_info = TraitConstruct(passive_name)
            if isinstance(t_info, dict):
                display_name = t_info.get("name", passive_name)
                params = t_info.get("params", [])
                if params:
                    badge_text = f"+{params[0]}" if ("regen" in display_name.lower() or "repair" in display_name.lower()) else str(params[0])
                desc_text = str(t_info.get("description", "")).strip()
            elif "-" in passive_name:
                parts = passive_name.rsplit("-", 1)
                if parts[1].strip().replace(".", "", 1).isdigit():
                    display_name, badge_text = parts[0].strip(), parts[1].strip()

        super().__init__(width=width, height=42 if is_empty else (62 if desc_text else 44))
        self._lbl_name = UILabel(display_name.upper(), font_size=14, text_color=ZZZ_PALETTE["text_muted"] if is_empty else ZZZ_PALETTE["off_white"], is_bold=not is_empty, style_scope=style_scope)
        self._lbl_tag = UILabel(badge_text, font_size=12, text_color=ZZZ_PALETTE["text_muted"] if is_empty else ZZZ_PALETTE["ink_black"], is_bold=True, style_scope=style_scope)
        self._lbl_desc = UILabel(desc_text, font_size=12, text_color=ZZZ_PALETTE["text_muted"], style_scope=style_scope) if desc_text else None
        self.add(self._lbl_name)
        self.add(self._lbl_tag)
        if self._lbl_desc:
            self.add(self._lbl_desc)
        self.reposition_children()

    def reposition_children(self):
        if self._lbl_desc:
            self._lbl_name.set_position(self.x + 16, self.y + 8)
            self._lbl_tag.set_position(self.x + self.width - self._lbl_tag.width - 18, self.y + 9)
            self._lbl_desc.set_position(self.x + 16, self.y + 33)
        else:
            self._lbl_name.set_position(self.x + 16, self.y + (self.height - self._lbl_name.height) // 2)
            self._lbl_tag.set_position(self.x + self.width - self._lbl_tag.width - 18, self.y + (self.height - self._lbl_tag.height) // 2)

    def do_render(self, surface: pygame.Surface):
        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"] if self.is_empty else ZZZ_PALETTE["card_surface"], self.rect, border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], self.rect, width=1, border_radius=10)
        if not self.is_empty:
            pw = self._lbl_tag.width + 24
            py = (self.y + 6) if self._lbl_desc else (self.y + (self.height - 23) // 2)
            draw_skew_tag(surface, pygame.Rect(self.x + self.width - pw - 6, py, pw, 23), ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"], skew=6)


class WeaponStatBoxWidget(UIWidget):
    def __init__(self, label: str, value: str, accent: Tuple[int, int, int], width: int = 160, height: int = 56, style_scope: Optional[dict] = None):
        super().__init__(width=width, height=height)
        self.accent = accent
        short = "ARMOR PEN" if label.upper() == "ARMOR PENETRATION" else label.upper()
        self._lbl_k = UILabel(short, font_size=11, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)
        self._lbl_v = UILabel(value, font_size=16, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self.add(self._lbl_k)
        self.add(self._lbl_v)
        self.reposition_children()

    def reposition_children(self):
        self._lbl_k.set_position(self.x + 14, self.y + 7)
        self._lbl_v.set_position(self.x + 14, self.y + 26)

    def do_render(self, surface: pygame.Surface):
        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], self.rect, border_radius=9)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], self.rect, width=1, border_radius=9)
        pygame.draw.rect(surface, self.accent, (self.x + 1, self.y + 8, 5, self.height - 16), border_radius=3)


class WeaponCardWidget(UIWidget):
    def __init__(self, weapon_dict: Dict[str, Any], index: int = 0, width: int = 760, style_scope: Optional[dict] = None):
        w_name = weapon_dict.get("Name") or weapon_dict.get("name") or f"Ability #{index + 1}"
        ab_id = weapon_dict.get("AbilityID") or weapon_dict.get("ability_id") or weapon_dict.get("id")
        sub_dom = weapon_dict.get("sub_domain")

        dmg_val = next((v for k, v in weapon_dict.items() if str(k).lower().strip() in ("damage", "dmg")), None)
        iter_val = next((v for k, v in weapon_dict.items() if str(k).lower().strip() in ("iteration", "iterations")), None)
        has_dmg = dmg_val is not None and str(dmg_val).strip() != ""

        specs = []
        for k, v in weapon_dict.items():
            if k in ("name", "Name", "id", "ID", "AbilityID", "ability_id", "sub_domain", "TraitDetails") or v is None or str(v).strip() == "":
                continue
            kl = str(k).lower().strip()
            if kl in ("iteration", "iterations") and (has_dmg or (isinstance(v, (int, float)) and v <= 1)):
                continue
            val_str = _format_value(v)
            if kl in ("damage", "dmg") and iter_val is not None and str(iter_val).strip() not in ("", "0", "1"):
                val_str = f"{val_str}x{_format_value(iter_val)}"
            specs.append((kl.replace(" ", ""), _humanize_key(str(k)), val_str, _get_weapon_stat_accent(str(k))))

        specs.sort(key=lambda it: (next((i for i, p in enumerate(WEAPON_STAT_PRIORITY) if it[0] == p or p in it[0]), 99), it[0]))

        cols, pad_x, gap_x, gap_y, box_h = 4, 14, 10, 9, 56
        inner_w = width - pad_x * 2
        single_w = (inner_w - gap_x * (cols - 1)) // cols
        placements, cur_col, cur_row = [], 0, 0

        for nk, l_str, v_str, acc in specs:
            span = 2 if (len(v_str) > 10 or nk in ("trait", "traits", "effect", "description")) else 1
            if cur_col + span > cols:
                cur_row += 1
                cur_col = 0
            placements.append((pad_x + cur_col * (single_w + gap_x), 46 + cur_row * (box_h + gap_y), single_w * span + gap_x * (span - 1), l_str, v_str, acc))
            cur_col += span
            if cur_col >= cols:
                cur_row += 1
                cur_col = 0

        total_rows = max(1, (cur_row + 1) if (cur_col > 0 or not placements) else cur_row)
        super().__init__(width=width, height=46 + total_rows * box_h + (total_rows - 1) * gap_y + 14)

        self._w_slot = UILabel(f"SLOT 0{index + 1}", font_size=12, text_color=ZZZ_PALETTE["ink_black"], is_bold=True, style_scope=style_scope)
        self._w_title = UILabel(str(w_name).upper(), font_size=15, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self.cat_text = str(sub_dom).upper() if sub_dom else ""
        self._w_cat = UILabel(self.cat_text, font_size=11, text_color=ZZZ_PALETTE["ink_black"], is_bold=True, style_scope=style_scope)
        self.id_text = f"ID #{ab_id}" if ab_id is not None else ""
        self._w_id = UILabel(self.id_text, font_size=11, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)

        self.add(self._w_slot)
        self.add(self._w_title)
        if self.cat_text:
            self.add(self._w_cat)
        if self.id_text:
            self.add(self._w_id)

        self._stat_boxes = []
        if not placements:
            fb = WeaponStatBoxWidget("TYPE", "Standard Combat Ability", ZZZ_PALETTE["volt_lime"], width=inner_w, height=box_h, style_scope=style_scope)
            self.add(fb)
            self._stat_boxes.append((fb, pad_x, 46))
        else:
            for rx, ry, bw, l_str, v_str, acc in placements:
                sb = WeaponStatBoxWidget(l_str, v_str, acc, width=bw, height=box_h, style_scope=style_scope)
                self.add(sb)
                self._stat_boxes.append((sb, rx, ry))
        self.reposition_children()

    def reposition_children(self):
        self._w_slot.set_position(self.x + 24, self.y + 10)
        self._w_title.set_position(self.x + 102, self.y + 9)
        rc = self.x + self.width - 18
        if self.id_text:
            self._w_id.set_position(rc - self._w_id.width, self.y + 11)
            rc -= (self._w_id.width + 22)
        if self.cat_text:
            self._w_cat.set_position(rc - self._w_cat.width, self.y + 11)
        for box, rx, ry in self._stat_boxes:
            box.set_position(self.x + rx, self.y + ry)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 3, w, h), border_radius=12)
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], self.rect, border_radius=12)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], self.rect, width=1, border_radius=12)
        pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (x + 12, y + 37), (x + w - 12, y + 37), 2)
        draw_skew_tag(surface, pygame.Rect(x + 14, y + 8, 76, 21), ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"], skew=6)
        if self.cat_text:
            draw_skew_tag(surface, pygame.Rect(self._w_cat.x - 11, y + 8, self._w_cat.width + 22, 21), ZZZ_PALETTE["street_orange"], ZZZ_PALETTE["ink_black"], skew=6)


class AlmanacShowWidget(ZZZModalPanel):
    """Panel Modal Almanac Dossier bergaya Zenless Zone Zero (1080p)."""

    def __init__(
        self,
        unit_data: Dict,
        on_close: Optional[Callable[[], None]] = None,
        width: int = ALMANAC_SHOW_CONFIG["modal_width"],
        height: int = ALMANAC_SHOW_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        self.cfg = ALMANAC_SHOW_CONFIG
        self.style_scope = style_scope or {}
        self.unit_data = resolve_full_unit_data(unit_data or {})

        stats = self.unit_data.get("Stats") if isinstance(self.unit_data.get("Stats"), dict) else {}
        u_name = str(self.unit_data.get("Name") or self.unit_data.get("name") or self.cfg["texts"]["unknown_unit"]).upper()
        tier_val = str(self.unit_data.get("Tier", "I"))
        div_val = str(self.unit_data.get("sub_domain") or "Combat Unit").upper()
        uid_val = self.unit_data.get("UnitID", self.unit_data.get("id", "-"))

        super().__init__(
            width=width,
            height=height,
            title=self.cfg["texts"]["title_prefix"].format(unit_name=u_name),
            subtitle=f"DIVISION: {div_val}   //   TIER {tier_val}   //   UNIT ID #{uid_val}",
            header_height=68,
            shadow_offset=6,
            on_close=(lambda e=None: on_close()) if on_close else None,
            style_scope=style_scope
        )

        left_w, port_h = self.cfg["left_col_width"], self.cfg["portrait_height"]
        self._portrait_surf = get_cached_unit_image(resolve_portrait_path(self.unit_data), left_w - 4, port_h - 4)
        self.is_unlocked = bool(self.unit_data.get("Unlocked", self.unit_data.get("unlocked", False)))

        class_list = stats.get("Class") if isinstance(stats.get("Class"), list) else []
        class_str = " / ".join(str(c).upper() for c in class_list) if class_list else div_val

        self._status_lbl = UILabel("STATUS: UNLOCKED" if self.is_unlocked else "STATUS: LOCKED", font_size=14, text_color=ZZZ_PALETTE["ink_black"] if self.is_unlocked else ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self._tier_lbl = UILabel(f"TIER {tier_val}", font_size=13, text_color=ZZZ_PALETTE["ink_black"], is_bold=True, style_scope=style_scope)
        self._cls_t = UILabel("UNIT CLASSIFICATION", font_size=11, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)
        self._cls_v = UILabel(class_str, font_size=16, text_color=ZZZ_PALETTE["volt_lime"], is_bold=True, style_scope=style_scope)
        self._div_t = UILabel("BRANCH DIVISION", font_size=11, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)
        self._div_v = UILabel(div_val, font_size=16, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)

        for w_item in (self._status_lbl, self._tier_lbl, self._cls_t, self._cls_v, self._div_t, self._div_v):
            self.add(w_item)

        right_w = width - left_w - 68
        self.scroll_details = ZZZScrollContainer(width=right_w, height=height - 96, axis="vertical", scroll_speed=self.cfg["scroll_speed"])
        self._build_sections(right_w, stats)
        self.add(self.scroll_details)
        self.reposition_children()

    def _add_header(self, title: str, curr_y: int) -> int:
        lbl = UILabel(f"//  {title}", font_size=14, text_color=ZZZ_PALETTE["volt_lime"], is_bold=True, style_scope=self.style_scope)
        self.scroll_details.add_item(lbl, rel_x=8, rel_y=curr_y)
        return curr_y + 26

    def _build_sections(self, content_w: int, stats: Dict[str, Any]):
        txt = self.cfg["texts"]
        curr_y, inner_w = 10, content_w - 20
        stat_cards, handled = [], {"AbilityIDs", "Passives", "Class"}
        cols, gap_x = 3, 12
        card_w = (inner_w - gap_x * (cols - 1)) // cols

        for key_name, label_t, suffix, max_ref, color in PRIMARY_STAT_BLOCKS:
            if key_name in stats and isinstance(stats[key_name], (int, float)) and not isinstance(stats[key_name], bool):
                handled.add(key_name)
                val = float(stats[key_name])
                stat_cards.append(ZZZStatCard(label_t, _format_value(val), color, suffix, val / max(1.0, max_ref), width=card_w, height=86, style_scope=self.style_scope))

        for k, v in stats.items():
            if k not in handled and isinstance(v, (int, float)) and not isinstance(v, bool):
                val = float(v)
                stat_cards.append(ZZZStatCard(_humanize_key(str(k)), _format_value(val), ZZZ_PALETTE["street_orange"], "VAL", val / max(100.0, val * 1.5), width=card_w, height=86, style_scope=self.style_scope))

        if stat_cards:
            curr_y = self._add_header(txt["stats_header"], curr_y)
            for idx, card in enumerate(stat_cards):
                self.scroll_details.add_item(card, rel_x=8 + (idx % cols) * (card_w + gap_x), rel_y=curr_y + (idx // cols) * 96)
            curr_y += ((len(stat_cards) + cols - 1) // cols) * 96 + 10

        passives = stats.get("Passives") if isinstance(stats.get("Passives"), list) else []
        curr_y = self._add_header(txt["passives_header"], curr_y)
        if not passives:
            ep = PassiveBlockWidget(txt["no_passives"], is_empty=True, width=inner_w, style_scope=self.style_scope)
            self.scroll_details.add_item(ep, rel_x=8, rel_y=curr_y)
            curr_y += ep.height + 14
        else:
            for p_name in passives:
                pc = PassiveBlockWidget(str(p_name), width=inner_w, style_scope=self.style_scope)
                self.scroll_details.add_item(pc, rel_x=8, rel_y=curr_y)
                curr_y += pc.height + 10
            curr_y += 6

        abilities = self.unit_data.get("Abilities") if isinstance(self.unit_data.get("Abilities"), list) else []
        curr_y = self._add_header(txt["weapons_header"], curr_y)
        if not abilities:
            nw = ZZZKeyValueCard("Armament Status", txt["no_weapons"], width=inner_w, height=42, style_scope=self.style_scope)
            self.scroll_details.add_item(nw, rel_x=8, rel_y=curr_y)
            curr_y += 54
        else:
            for idx, ab in enumerate(abilities):
                if isinstance(ab, dict):
                    wc = WeaponCardWidget(ab, index=idx, width=inner_w, style_scope=self.style_scope)
                    self.scroll_details.add_item(wc, rel_x=8, rel_y=curr_y)
                    curr_y += wc.height + 10
            curr_y += 6

        extras = [(_humanize_key(str(k)), _format_value(v)) for k, v in self.unit_data.items() if k not in IGNORED_EXTRA_KEYS and v is not None and str(v).strip() != ""]
        if extras:
            curr_y = self._add_header(txt["extra_header"], curr_y)
            ew = (inner_w - 12) // 2
            for idx, (ek, ev) in enumerate(extras):
                self.scroll_details.add_item(ZZZKeyValueCard(ek, ev, width=ew, height=40, style_scope=self.style_scope), rel_x=8 + (idx % 2) * (ew + 12), rel_y=curr_y + (idx // 2) * 48)
            curr_y += ((len(extras) + 1) // 2) * 48 + 10

        self.scroll_details.set_content_size(curr_y)

    def reposition_children(self):
        super().reposition_children()
        if not hasattr(self, "scroll_details"):
            return
        left_x = self.x + self.cfg["padding_x"]
        top_y = self.y + 82
        left_w, port_h = self.cfg["left_col_width"], self.cfg["portrait_height"]

        self._tier_lbl.set_position(left_x + 18, top_y + 10)
        self._status_lbl.set_position(left_x + (left_w - self._status_lbl.width) // 2, top_y + port_h + 10 + (34 - self._status_lbl.height) // 2)
        self._cls_t.set_position(left_x + 16, top_y + port_h + 62)
        self._cls_v.set_position(left_x + 16, top_y + port_h + 81)
        self._div_t.set_position(left_x + 16, top_y + port_h + 132)
        self._div_v.set_position(left_x + 16, top_y + port_h + 151)
        self.scroll_details.set_position(left_x + left_w + 18, top_y)

    def do_render(self, surface: pygame.Surface):
        super().do_render(surface)
        left_x = self.x + self.cfg["padding_x"]
        top_y = self.y + 82
        left_w, port_h = self.cfg["left_col_width"], self.cfg["portrait_height"]

        draw_zzz_box(surface, pygame.Rect(left_x, top_y, left_w, port_h), bg_color=ZZZ_PALETTE["asphalt_dark"], shadow_offset=4, border_radius=14)
        if self._portrait_surf:
            surface.blit(self._portrait_surf, (left_x + 2, top_y + 2))
        draw_skew_tag(surface, pygame.Rect(left_x + 8, top_y + 7, 76, 24), ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"], skew=7)

        status_y = top_y + port_h + 10
        status_rect = pygame.Rect(left_x, status_y, left_w, 34)
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (left_x + 2, status_y + 3, left_w, 34), border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["volt_lime"] if self.is_unlocked else ZZZ_PALETTE["hot_coral"], status_rect, border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], status_rect, width=2, border_radius=10)

        for cy in (top_y + port_h + 54, top_y + port_h + 124):
            pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], (left_x, cy, left_w, 60), border_radius=12)
            pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (left_x, cy, left_w, 60), width=1, border_radius=12)

        right_x = left_x + left_w + 18
        right_w = self.width - (right_x - self.x) - self.cfg["padding_x"]
        pygame.draw.rect(surface, ZZZ_PALETTE["asphalt_dark"], (right_x, top_y, right_w, self.height - 96), border_radius=14)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (right_x, top_y, right_w, self.height - 96), width=1, border_radius=14)


class AlmanacShowFactory:
    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def create_almanac_show_page(self, unit_data: Dict, on_close: Optional[Callable[[], None]] = None) -> UIWidget:
        return AlmanacShowWidget(unit_data=unit_data, on_close=on_close, style_scope=self.factory.style_scope)

    def create_research_show_page(self, unit_data: Dict, on_close: Optional[Callable[[], None]] = None) -> UIWidget:
        return self.create_almanac_show_page(unit_data=unit_data, on_close=on_close)


ResearchShowWidget = AlmanacShowWidget
ResearchShowFactory = AlmanacShowFactory