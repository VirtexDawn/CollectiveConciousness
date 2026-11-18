import pygame
import hashlib
from typing import Optional, Dict, List, Tuple, Callable, Any
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    ZZZ_PALETTE,
    draw_diagonal_stripes,
    draw_zzz_box,
    draw_skew_tag,
)
from .LoadoutFactory import UnitCardSlotWidget
from ..Essentials.DecalManager import get_decal_manager
from ..Database.Database import read_db, UnitConstruct

# ==============================================================================
# CONFIGURATIONS & LAYOUT METRICS (UNIT ALMANAC & PROGRESSION TREE - ZZZ STYLE)
# ==============================================================================
# Area gambar dalam kartu tree: (124 - 4) x (188 - 28) = 120 x 160 (Rasio 3:4)
ALMANAC_CONFIG = {
    "texts": {
        "title": "UNIT ARCHIVE  //  ALMANAC",
        "subtitle": "DIVISION DIRECTORY & PROGRESSION TREE  //  SELECT CARD FOR INTEL",
    },

    "modal_width": 940,
    "modal_height": 520,
    "card_width": 124,
    "card_height": 188,

    "branch_spacing_x": 176,
    "branch_spacing_y": 16,
    "category_spacing_y": 34,

    "scroll_speed": 28.0,
    "unlocked_line_color": ZZZ_PALETTE["volt_lime"],
    "locked_line_color": (68, 74, 88),
    "line_width": 3
}

RESEARCH_CONFIG = ALMANAC_CONFIG

ROMAN_NUMERALS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]

PREFERRED_CATEGORY_ORDER: List[str] = [
    "Warrior",
    "Marksman",
    "Support",
    "Infantry",
    "Auxiliary",
    "Armored",
    "Hero",
]

KNOWN_CATEGORY_COLORS: Dict[str, Tuple[int, int, int]] = {
    "warrior": ZZZ_PALETTE["street_orange"],
    "marksman": ZZZ_PALETTE["electric_cyan"],
    "support": ZZZ_PALETTE["volt_lime"],
    "infantry": ZZZ_PALETTE["street_orange"],
    "auxiliary": ZZZ_PALETTE["electric_cyan"],
    "armored": (195, 110, 255),
    "hero": (255, 205, 55),
}

AUTO_CATEGORY_PALETTE: List[Tuple[int, int, int]] = [
    ZZZ_PALETTE["hot_coral"],
    ZZZ_PALETTE["electric_cyan"],
    (175, 135, 255),
    ZZZ_PALETTE["street_orange"],
    ZZZ_PALETTE["volt_lime"],
]


def get_category_accent_color(category_name: str) -> Tuple[int, int, int]:
    key = category_name.strip().lower()
    if key in KNOWN_CATEGORY_COLORS:
        return KNOWN_CATEGORY_COLORS[key]

    digest = hashlib.md5(key.encode("utf-8")).hexdigest()
    idx = int(digest[:8], 16) % len(AUTO_CATEGORY_PALETTE)
    return AUTO_CATEGORY_PALETTE[idx]


def get_roman_tier(depth: int) -> str:
    if 1 <= depth <= len(ROMAN_NUMERALS):
        return ROMAN_NUMERALS[depth - 1]
    return str(depth)


class AlmanacCategoryHeaderWidget(UIWidget):
    """Header banner chunky bergaya ZZZ untuk tiap sub_domain unit di dalam Almanac."""

    def __init__(
        self,
        category_name: str,
        unit_count: int,
        accent_color: Tuple[int, int, int],
        width: int = 860,
        height: int = 30,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.category_name = category_name
        self.unit_count = unit_count
        self.accent_color = accent_color
        self.style_scope = style_scope or {}

        self._title_lbl = UILabel(
            text=category_name.upper(),
            font_size=12,
            text_color=ZZZ_PALETTE["ink_black"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._count_lbl = UILabel(
            text=f"{unit_count} UNIT{'S' if unit_count != 1 else ''}",
            font_size=10,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )

        self.add(self._title_lbl)
        self.add(self._count_lbl)
        self.reposition_children()

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def reposition_children(self):
        self._title_lbl.set_position(self.x + 18, self.y + (self.height - self._title_lbl.height) // 2)
        self._count_lbl.set_position(
            self.x + self.width - self._count_lbl.width - 16,
            self.y + (self.height - self._count_lbl.height) // 2
        )

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height

        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], (x, y, w, h), border_radius=8)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (x, y, w, h), width=1, border_radius=8)

        tag_w = max(116, self._title_lbl.width + 28)
        tag_rect = pygame.Rect(x + 2, y + 2, tag_w, h - 4)
        draw_skew_tag(surface, tag_rect, self.accent_color, ZZZ_PALETTE["ink_black"], skew=8)


class AlmanacPanelWidget(UIWidget):
    """Panel Modal Almanac & Progression Tree bergaya Zenless Zone Zero."""

    def __init__(
        self,
        categories_data: Dict[str, List[Dict]],
        on_unit_select: Optional[Callable[[Dict], None]] = None,
        width: int = ALMANAC_CONFIG["modal_width"],
        height: int = ALMANAC_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.on_unit_select = on_unit_select
        self.style_scope = style_scope or {}
        self.categories_data = categories_data
        self.cfg = ALMANAC_CONFIG
        txt_cfg = self.cfg["texts"]

        self.scroll_y: float = 0.0
        self.max_scroll_y: float = 0.0

        self.node_connections: List[Tuple[UnitCardSlotWidget, List[UnitCardSlotWidget]]] = []
        self.content_container = UIWidget(width=width - 36, height=height - 76)

        total_units, unlocked_units = self._count_units()

        self._title = UILabel(
            text=txt_cfg["title"],
            font_size=17,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._subtitle = UILabel(
            text=txt_cfg["subtitle"],
            font_size=10,
            text_color=ZZZ_PALETTE["text_muted"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._counter_lbl = UILabel(
            text=f"CATALOGED  {unlocked_units} / {total_units}",
            font_size=10,
            text_color=ZZZ_PALETTE["ink_black"],
            is_bold=True,
            style_scope=self.style_scope
        )

        self.add(self._title)
        self.add(self._subtitle)
        self.add(self._counter_lbl)

        self._build_tree()
        self.add(self.content_container)
        self.reposition_children()

    def _count_tree_nodes(self, nodes: List[Dict]) -> Tuple[int, int]:
        total = 0
        unlocked = 0
        for n in nodes:
            total += 1
            if n.get("Unlocked", False):
                unlocked += 1
            sub_t, sub_u = self._count_tree_nodes(n.get("children", []))
            total += sub_t
            unlocked += sub_u
        return total, unlocked

    def _count_units(self) -> Tuple[int, int]:
        total = 0
        unlocked = 0
        for root_nodes in self.categories_data.values():
            t, u = self._count_tree_nodes(root_nodes)
            total += t
            unlocked += u
        return total, unlocked

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def _build_tree(self):
        self.node_connections.clear()
        start_x = 20
        curr_y = 14

        for cat_name, root_nodes in self.categories_data.items():
            if not root_nodes:
                continue

            color = get_category_accent_color(cat_name)
            cat_total, _ = self._count_tree_nodes(root_nodes)

            cat_header = AlmanacCategoryHeaderWidget(
                category_name=cat_name,
                unit_count=cat_total,
                accent_color=color,
                width=self.width - 76,
                height=30,
                style_scope=self.style_scope
            )
            cat_header._rel_x = start_x
            cat_header._rel_y = curr_y
            self.content_container.add(cat_header)
            curr_y += 40

            for root_node in root_nodes:
                root_node["sub_domain"] = root_node.get("sub_domain") or cat_name
                _, next_y = self._layout_branch(root_node, col_x=start_x, start_y=curr_y, depth=1, category_name=cat_name)
                curr_y = next_y

            curr_y += self.cfg["category_spacing_y"]

        self.max_scroll_y = max(0.0, float(curr_y - (self.height - 86)))

    def _layout_branch(
        self,
        node: Dict,
        col_x: int,
        start_y: int,
        depth: int = 1,
        category_name: str = ""
    ) -> Tuple[UnitCardSlotWidget, int]:
        card_w = self.cfg["card_width"]
        card_h = self.cfg["card_height"]
        step_x = self.cfg["branch_spacing_x"]
        spacing_y = self.cfg["branch_spacing_y"]

        node["Tier"] = get_roman_tier(depth)
        if category_name and not node.get("sub_domain"):
            node["sub_domain"] = category_name

        children = node.get("children", [])

        node_widget = UnitCardSlotWidget(
            unit_data=node,
            slot_index=None,
            width=card_w,
            height=card_h,
            on_click=self.on_unit_select,
            style_scope=self.style_scope
        )

        if not children:
            node_widget._rel_x = col_x
            node_widget._rel_y = start_y
            self.content_container.add(node_widget)
            return node_widget, start_y + card_h + spacing_y

        curr_y = start_y
        child_widgets = []
        child_center_ys = []

        for child in children:
            child_w, next_y = self._layout_branch(
                child,
                col_x + step_x,
                curr_y,
                depth=depth + 1,
                category_name=category_name
            )
            child_widgets.append(child_w)
            child_center_ys.append(child_w._rel_y + (card_h // 2))
            curr_y = next_y

        parent_y = (child_center_ys[0] + child_center_ys[-1]) // 2 - (card_h // 2)
        node_widget._rel_x = col_x
        node_widget._rel_y = parent_y
        self.content_container.add(node_widget)

        self.node_connections.append((node_widget, child_widgets))

        end_y = max(curr_y, parent_y + card_h + spacing_y)
        return node_widget, end_y

    def reposition_children(self):
        self._title.set_position(self.x + 22, self.y + 12)
        self._subtitle.set_position(self.x + 22, self.y + 38)
        self._counter_lbl.set_position(self.x + self.width - self._counter_lbl.width - 28, self.y + 19)

        base_x = self.x + 18
        base_y = self.y + 66 + int(self.scroll_y)
        self.content_container.set_position(base_x, base_y)

        for child in self.content_container.children:
            rel_x = getattr(child, '_rel_x', 0)
            rel_y = getattr(child, '_rel_y', 0)
            child.set_position(base_x + rel_x, base_y + rel_y)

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
        self._title.draw(surface)
        self._subtitle.draw(surface)
        self._counter_lbl.draw(surface)

        clip_rect = pygame.Rect(self.x + 4, self.y + 62, self.width - 8, self.height - 68)
        old_clip = surface.get_clip()
        surface.set_clip(clip_rect)

        line_w = self.cfg["line_width"]

        for parent_w, children in self.node_connections:
            p_x = parent_w.x + parent_w.width
            p_y = parent_w.y + (parent_w.height // 2)

            for child_w in children:
                c_x = child_w.x
                c_y = child_w.y + (child_w.height // 2)
                mid_x = (p_x + c_x) // 2

                is_unlocked = False
                if child_w.unit_data and isinstance(child_w.unit_data, dict):
                    is_unlocked = bool(child_w.unit_data.get("Unlocked", False))

                line_color = self.cfg["unlocked_line_color"] if is_unlocked else self.cfg["locked_line_color"]

                pygame.draw.line(surface, line_color, (p_x, p_y), (mid_x, p_y), line_w)
                pygame.draw.line(surface, line_color, (mid_x, p_y), (mid_x, c_y), line_w)
                pygame.draw.line(surface, line_color, (mid_x, c_y), (c_x, c_y), line_w)
                pygame.draw.circle(surface, line_color, (mid_x, p_y), 4)
                pygame.draw.circle(surface, line_color, (mid_x, c_y), 4)

        self.content_container.draw(surface)
        surface.set_clip(old_clip)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height

        draw_zzz_box(surface, self.rect, bg_color=ZZZ_PALETTE["asphalt_panel"], border_color=ZZZ_PALETTE["border_rim"], shadow_offset=5, border_radius=14)

        header_rect = pygame.Rect(x + 2, y + 2, w - 4, 58)
        draw_diagonal_stripes(surface, header_rect, ZZZ_PALETTE["card_surface"], (25, 27, 34), stripe_w=8, gap=8, border_radius=12)
        pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 60), (x + w - 2, y + 60), 2)

        pill_w = self._counter_lbl.width + 24
        pill_rect = pygame.Rect(x + w - pill_w - 16, y + 15, pill_w, 22)
        draw_skew_tag(surface, pill_rect, ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"], skew=6)


class AlmanacFactory:
    """Factory modular untuk mengelola Halaman Almanac langsung dari RAM Cache Database ('research' & 'units')."""

    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def _normalize_db_items(self, raw_db_result: Any) -> List[Dict]:
        if isinstance(raw_db_result, list):
            return [r for r in raw_db_result if isinstance(r, dict)]
        if isinstance(raw_db_result, dict):
            if "sub_domain" in raw_db_result:
                return [raw_db_result]
            collected = []
            for v in raw_db_result.values():
                if isinstance(v, list):
                    collected.extend([x for x in v if isinstance(x, dict)])
                elif isinstance(v, dict):
                    collected.append(v)
            return collected
        return []

    def _format_category_name(self, raw_cat: str) -> str:
        cleaned = str(raw_cat).strip()
        for pref in PREFERRED_CATEGORY_ORDER:
            if pref.lower() == cleaned.lower():
                return pref
        return cleaned[:1].upper() + cleaned[1:] if cleaned else "General"

    def _sort_categories(self, discovered_keys: List[str]) -> List[str]:
        priority_map = {name.lower(): idx for idx, name in enumerate(PREFERRED_CATEGORY_ORDER)}
        return sorted(
            discovered_keys,
            key=lambda c: (priority_map.get(c.lower(), len(PREFERRED_CATEGORY_ORDER)), c.lower())
        )

    def get_research_tree_data(self) -> Dict[str, List[Dict]]:
        raw_rows_by_cat: Dict[str, List[Dict]] = {}
        decal_mgr = get_decal_manager()

        try:
            research_items = self._normalize_db_items(read_db("research"))
            for r in research_items:
                sub = r.get("sub_domain")
                if sub:
                    cat_name = self._format_category_name(sub)
                    raw_rows_by_cat.setdefault(cat_name, []).append(r)
        except Exception as e:
            print(f"[AlmanacFactory] DB 'research' read error: {e}")

        # Fallback: jika tabel 'research' belum memiliki node, bangun direktori dari tabel 'units'
        if not raw_rows_by_cat:
            try:
                unit_items = self._normalize_db_items(read_db("units"))
                for u in unit_items:
                    sub = u.get("sub_domain") or "Combat"
                    cat_name = self._format_category_name(sub)
                    raw_rows_by_cat.setdefault(cat_name, []).append({
                        "id": u.get("id"),
                        "name": u.get("Name") or u.get("name"),
                        "sub_domain": cat_name,
                        "unlocked": True,
                        "UnitID": u.get("UnitID"),
                        "Portrait": u.get("Portrait", ""),
                    })
            except Exception as e:
                print(f"[AlmanacFactory] DB 'units' fallback read error: {e}")

        ordered_categories = self._sort_categories(list(raw_rows_by_cat.keys()))
        category_trees: Dict[str, List[Dict]] = {cat: [] for cat in ordered_categories}

        for cat in ordered_categories:
            raw_list = raw_rows_by_cat.get(cat, [])
            if not raw_list:
                continue

            normalized_nodes = []
            for r in raw_list:
                node_id = r.get("id")
                raw_key_name = r.get("name") or r.get("Name") or "Unit"
                p_ref = r.get("parent") if r.get("parent") is not None else r.get("parent_id")
                unlocked = bool(r.get("unlocked", r.get("Unlocked", False)))
                unit_id = r.get("UnitID", 0)

                constructor_data = {}
                try:
                    if unit_id:
                        res_by_id = UnitConstruct(unit_id)
                        if isinstance(res_by_id, dict):
                            constructor_data = res_by_id
                    if not constructor_data and raw_key_name:
                        res_by_name = UnitConstruct(raw_key_name)
                        if isinstance(res_by_name, dict):
                            constructor_data = res_by_name
                except Exception:
                    pass

                display_name = constructor_data.get("Name") or raw_key_name
                portrait_url = (
                    r.get("Portrait")
                    or constructor_data.get("Portrait")
                    or r.get("image_path")
                    or constructor_data.get("image_path")
                    or ""
                )
                resolved_img = decal_mgr.resolve_portrait_path({
                    "Name": display_name,
                    "raw_key": raw_key_name,
                    "Portrait": portrait_url,
                })

                n_dict = {
                    "id": node_id,
                    "raw_key": raw_key_name,
                    "name": display_name,
                    "Name": display_name,
                    "sub_domain": cat,
                    "parent_ref": p_ref,
                    "Unlocked": unlocked,
                    "UnitID": constructor_data.get("UnitID", unit_id),
                    "Portrait": portrait_url,
                    "image_path": resolved_img,
                    "children": []
                }

                for k, v in constructor_data.items():
                    if k not in n_dict and k not in ("Price", "price", "Cost", "cost"):
                        n_dict[k] = v

                normalized_nodes.append(n_dict)

            roots = []
            for node in normalized_nodes:
                p_ref = node["parent_ref"]
                parent_node = None

                if p_ref is not None:
                    p_ref_str = str(p_ref).strip().lower()
                    for candidate in normalized_nodes:
                        if candidate is node:
                            continue
                        if candidate["id"] is not None and str(candidate["id"]).strip().lower() == p_ref_str:
                            parent_node = candidate
                            break
                        if candidate["raw_key"].strip().lower() == p_ref_str:
                            parent_node = candidate
                            break
                        if candidate["name"].strip().lower() == p_ref_str:
                            parent_node = candidate
                            break
                        if candidate["UnitID"] and str(candidate["UnitID"]).strip().lower() == p_ref_str:
                            parent_node = candidate
                            break

                if parent_node:
                    parent_node["children"].append(node)
                else:
                    roots.append(node)

            category_trees[cat] = roots

        return category_trees

    def create_almanac_page(self, on_unit_select: Optional[Callable[[Dict], None]] = None) -> UIWidget:
        categories_data = self.get_research_tree_data()
        return AlmanacPanelWidget(
            categories_data=categories_data,
            on_unit_select=on_unit_select,
            width=ALMANAC_CONFIG["modal_width"],
            height=ALMANAC_CONFIG["modal_height"],
            style_scope=self.factory.style_scope
        )

    def create_research_page(self, on_unit_select: Optional[Callable[[Dict], None]] = None) -> UIWidget:
        return self.create_almanac_page(on_unit_select=on_unit_select)


ResearchPanelWidget = AlmanacPanelWidget
ResearchFactory = AlmanacFactory