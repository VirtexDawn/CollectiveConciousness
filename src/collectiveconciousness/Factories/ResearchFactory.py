import pygame
import hashlib
from typing import Optional, Dict, List, Tuple, Callable, Any
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    ZZZModalPanel,
    ZZZScrollContainer,
    UnitCardSlotWidget,
    ZZZ_PALETTE,
    draw_skew_tag,
)
from ..Essentials.DecalManager import get_decal_manager
from ..Database.Database import read_db, UnitConstruct

ALMANAC_CONFIG = {
    "texts": {
        "title": "UNIT ARCHIVE  //  ALMANAC",
        "subtitle": "DIVISION DIRECTORY & PROGRESSION TREE  //  SELECT CARD FOR INTEL",
    },
    "modal_width": 1360,
    "modal_height": 720,
    "card_width": 176,
    "card_height": 256,
    "branch_spacing_x": 244,
    "branch_spacing_y": 22,
    "category_spacing_y": 44,
    "scroll_speed": 36.0,
    "unlocked_line_color": ZZZ_PALETTE["volt_lime"],
    "locked_line_color": (68, 74, 88),
    "line_width": 4,
}

RESEARCH_CONFIG = ALMANAC_CONFIG
ROMAN_NUMERALS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
PREFERRED_CATEGORY_ORDER = ["Warrior", "Marksman", "Support", "Infantry", "Auxiliary", "Armored", "Hero"]

KNOWN_CATEGORY_COLORS: Dict[str, Tuple[int, int, int]] = {
    "warrior": ZZZ_PALETTE["street_orange"],
    "marksman": ZZZ_PALETTE["electric_cyan"],
    "support": ZZZ_PALETTE["volt_lime"],
    "infantry": ZZZ_PALETTE["street_orange"],
    "auxiliary": ZZZ_PALETTE["electric_cyan"],
    "armored": (195, 110, 255),
    "hero": (255, 205, 55),
}

AUTO_CATEGORY_PALETTE = [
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
    idx = int(hashlib.md5(key.encode("utf-8")).hexdigest()[:8], 16) % len(AUTO_CATEGORY_PALETTE)
    return AUTO_CATEGORY_PALETTE[idx]


def get_roman_tier(depth: int) -> str:
    return ROMAN_NUMERALS[depth - 1] if 1 <= depth <= len(ROMAN_NUMERALS) else str(depth)


class AlmanacCategoryHeaderWidget(UIWidget):
    def __init__(self, category_name: str, unit_count: int, accent_color: Tuple[int, int, int], width: int = 1260, height: int = 38, style_scope: Optional[dict] = None):
        super().__init__(width=width, height=height)
        self.accent_color = accent_color
        self._title_lbl = UILabel(category_name.upper(), font_size=15, text_color=ZZZ_PALETTE["ink_black"], is_bold=True, style_scope=style_scope)
        self._count_lbl = UILabel(f"{unit_count} UNIT{'S' if unit_count != 1 else ''}", font_size=13, text_color=ZZZ_PALETTE["off_white"], is_bold=True, style_scope=style_scope)
        self.add(self._title_lbl)
        self.add(self._count_lbl)
        self.reposition_children()

    def reposition_children(self):
        self._title_lbl.set_position(self.x + 22, self.y + (self.height - self._title_lbl.height) // 2)
        self._count_lbl.set_position(self.x + self.width - self._count_lbl.width - 20, self.y + (self.height - self._count_lbl.height) // 2)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], (x, y, w, h), border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], (x, y, w, h), width=1, border_radius=10)
        tag_w = max(148, self._title_lbl.width + 34)
        draw_skew_tag(surface, pygame.Rect(x + 2, y + 2, tag_w, h - 4), self.accent_color, ZZZ_PALETTE["ink_black"], skew=9)


class _AlmanacTreeScrollViewport(ZZZScrollContainer):
    """Scroll viewport yang merender garis konektor tech tree sebelum kartu unit."""

    def __init__(self, width: int, height: int, cfg: dict):
        super().__init__(width=width, height=height, axis="vertical", scroll_speed=cfg["scroll_speed"])
        self.cfg = cfg
        self.node_connections: List[Tuple[UnitCardSlotWidget, List[UnitCardSlotWidget]]] = []

    def do_render(self, surface: pygame.Surface):
        line_w = self.cfg["line_width"]
        for parent_w, children in self.node_connections:
            p_x, p_y = parent_w.x + parent_w.width, parent_w.y + (parent_w.height // 2)
            for child_w in children:
                c_x, c_y = child_w.x, child_w.y + (child_w.height // 2)
                mid_x = (p_x + c_x) // 2
                is_unlocked = bool(child_w.unit_data.get("Unlocked", False)) if isinstance(child_w.unit_data, dict) else False
                col = self.cfg["unlocked_line_color"] if is_unlocked else self.cfg["locked_line_color"]
                pygame.draw.line(surface, col, (p_x, p_y), (mid_x, p_y), line_w)
                pygame.draw.line(surface, col, (mid_x, p_y), (mid_x, c_y), line_w)
                pygame.draw.line(surface, col, (mid_x, c_y), (c_x, c_y), line_w)
                pygame.draw.circle(surface, col, (mid_x, p_y), 5)
                pygame.draw.circle(surface, col, (mid_x, c_y), 5)


class AlmanacPanelWidget(ZZZModalPanel):
    def __init__(
        self,
        categories_data: Dict[str, List[Dict]],
        on_unit_select: Optional[Callable[[Dict], None]] = None,
        width: int = ALMANAC_CONFIG["modal_width"],
        height: int = ALMANAC_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        self.cfg = ALMANAC_CONFIG
        self.style_scope = style_scope or {}
        self.on_unit_select = on_unit_select
        self.categories_data = categories_data

        total_units, unlocked_units = self._count_units()
        super().__init__(
            width=width,
            height=height,
            title=self.cfg["texts"]["title"],
            subtitle=self.cfg["texts"]["subtitle"],
            badge_text=f"CATALOGED  {unlocked_units} / {total_units}",
            header_height=70,
            style_scope=style_scope
        )

        self.scroll_view = _AlmanacTreeScrollViewport(width=width - 16, height=height - 80, cfg=self.cfg)
        self._build_tree()
        self.add(self.scroll_view)
        self.reposition_children()

    def _count_tree_nodes(self, nodes: List[Dict]) -> Tuple[int, int]:
        total = unlocked = 0
        for n in nodes:
            total += 1
            unlocked += 1 if n.get("Unlocked", False) else 0
            st, su = self._count_tree_nodes(n.get("children", []))
            total += st
            unlocked += su
        return total, unlocked

    def _count_units(self) -> Tuple[int, int]:
        total = unlocked = 0
        for root_nodes in self.categories_data.values():
            t, u = self._count_tree_nodes(root_nodes)
            total += t
            unlocked += u
        return total, unlocked

    def _build_tree(self):
        start_x, curr_y = 32, 18
        for cat_name, root_nodes in self.categories_data.items():
            if not root_nodes:
                continue
            cat_total, _ = self._count_tree_nodes(root_nodes)
            header = AlmanacCategoryHeaderWidget(cat_name, cat_total, get_category_accent_color(cat_name), width=self.width - 84, style_scope=self.style_scope)
            self.scroll_view.add_item(header, rel_x=start_x, rel_y=curr_y)
            curr_y += 50

            for root_node in root_nodes:
                root_node["sub_domain"] = root_node.get("sub_domain") or cat_name
                _, curr_y = self._layout_branch(root_node, col_x=start_x, start_y=curr_y, depth=1, category_name=cat_name)
            curr_y += self.cfg["category_spacing_y"]

        self.scroll_view.set_content_size(curr_y)

    def _layout_branch(self, node: Dict, col_x: int, start_y: int, depth: int = 1, category_name: str = "") -> Tuple[UnitCardSlotWidget, int]:
        card_w, card_h = self.cfg["card_width"], self.cfg["card_height"]
        step_x, spacing_y = self.cfg["branch_spacing_x"], self.cfg["branch_spacing_y"]

        node["Tier"] = get_roman_tier(depth)
        if category_name and not node.get("sub_domain"):
            node["sub_domain"] = category_name

        children = node.get("children", [])
        node_widget = UnitCardSlotWidget(unit_data=node, slot_index=None, width=card_w, height=card_h, on_click=self.on_unit_select, style_scope=self.style_scope)

        if not children:
            self.scroll_view.add_item(node_widget, rel_x=col_x, rel_y=start_y)
            return node_widget, start_y + card_h + spacing_y

        curr_y = start_y
        child_widgets, child_centers = [], []
        for child in children:
            cw, next_y = self._layout_branch(child, col_x + step_x, curr_y, depth + 1, category_name)
            child_widgets.append(cw)
            child_centers.append(cw._rel_y + (card_h // 2))
            curr_y = next_y

        parent_y = (child_centers[0] + child_centers[-1]) // 2 - (card_h // 2)
        self.scroll_view.add_item(node_widget, rel_x=col_x, rel_y=parent_y)
        self.scroll_view.node_connections.append((node_widget, child_widgets))
        return node_widget, max(curr_y, parent_y + card_h + spacing_y)

    def reposition_children(self):
        super().reposition_children()
        if hasattr(self, "scroll_view"):
            self.scroll_view.set_position(self.x + 8, self.y + 72)


class AlmanacFactory:
    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def _normalize_db_items(self, raw: Any) -> List[Dict]:
        if isinstance(raw, list):
            return [r for r in raw if isinstance(r, dict)]
        if isinstance(raw, dict):
            if "sub_domain" in raw:
                return [raw]
            out = []
            for v in raw.values():
                if isinstance(v, list):
                    out.extend(x for x in v if isinstance(x, dict))
                elif isinstance(v, dict):
                    out.append(v)
            return out
        return []

    def _format_cat(self, raw_cat: str) -> str:
        cleaned = str(raw_cat).strip()
        for pref in PREFERRED_CATEGORY_ORDER:
            if pref.lower() == cleaned.lower():
                return pref
        return cleaned[:1].upper() + cleaned[1:] if cleaned else "General"

    def get_research_tree_data(self) -> Dict[str, List[Dict]]:
        raw_by_cat: Dict[str, List[Dict]] = {}
        decal_mgr = get_decal_manager()

        try:
            for r in self._normalize_db_items(read_db("research")):
                if r.get("sub_domain"):
                    raw_by_cat.setdefault(self._format_cat(r["sub_domain"]), []).append(r)
        except Exception:
            pass

        if not raw_by_cat:
            try:
                for u in self._normalize_db_items(read_db("units")):
                    cat = self._format_cat(u.get("sub_domain") or "Combat")
                    raw_by_cat.setdefault(cat, []).append({
                        "id": u.get("id"),
                        "name": u.get("Name") or u.get("name"),
                        "sub_domain": cat,
                        "unlocked": True,
                        "UnitID": u.get("UnitID"),
                        "Portrait": u.get("Portrait", ""),
                    })
            except Exception:
                pass

        priority = {name.lower(): i for i, name in enumerate(PREFERRED_CATEGORY_ORDER)}
        ordered_cats = sorted(raw_by_cat.keys(), key=lambda c: (priority.get(c.lower(), 99), c.lower()))
        trees: Dict[str, List[Dict]] = {cat: [] for cat in ordered_cats}

        for cat in ordered_cats:
            nodes = []
            for r in raw_by_cat[cat]:
                raw_name = r.get("name") or r.get("Name") or "Unit"
                unit_id = r.get("UnitID", 0)
                c_data = {}
                try:
                    c_data = (UnitConstruct(unit_id) if unit_id else None) or UnitConstruct(raw_name) or {}
                    if not isinstance(c_data, dict):
                        c_data = {}
                except Exception:
                    c_data = {}

                display_name = c_data.get("Name") or raw_name
                portrait_url = r.get("Portrait") or c_data.get("Portrait") or ""
                n_dict = {
                    "id": r.get("id"),
                    "raw_key": raw_name,
                    "name": display_name,
                    "Name": display_name,
                    "sub_domain": cat,
                    "parent_ref": r.get("parent") if r.get("parent") is not None else r.get("parent_id"),
                    "Unlocked": bool(r.get("unlocked", r.get("Unlocked", False))),
                    "UnitID": c_data.get("UnitID", unit_id),
                    "Portrait": portrait_url,
                    "image_path": decal_mgr.resolve_portrait_path({"Name": display_name, "raw_key": raw_name, "Portrait": portrait_url}),
                    "children": [],
                }
                for k, v in c_data.items():
                    if k not in n_dict and k not in ("Price", "price", "Cost", "cost"):
                        n_dict[k] = v
                nodes.append(n_dict)

            roots = []
            for node in nodes:
                p_ref = node["parent_ref"]
                parent_node = None
                if p_ref is not None:
                    p_str = str(p_ref).strip().lower()
                    for cand in nodes:
                        if cand is not node and any(
                            cand[k] is not None and str(cand[k]).strip().lower() == p_str
                            for k in ("id", "raw_key", "name", "UnitID")
                        ):
                            parent_node = cand
                            break
                (parent_node["children"] if parent_node else roots).append(node)
            trees[cat] = roots
        return trees

    def create_almanac_page(self, on_unit_select: Optional[Callable[[Dict], None]] = None) -> UIWidget:
        return AlmanacPanelWidget(self.get_research_tree_data(), on_unit_select=on_unit_select, style_scope=self.factory.style_scope)

    def create_research_page(self, on_unit_select: Optional[Callable[[Dict], None]] = None) -> UIWidget:
        return self.create_almanac_page(on_unit_select=on_unit_select)


ResearchPanelWidget = AlmanacPanelWidget
ResearchFactory = AlmanacFactory