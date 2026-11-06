import pygame
import os
import json
from typing import Optional, Dict, List, Tuple, Callable
from .UIFactory import UIFactory, UIWidget, UILabel
from .LoadoutFactory import UnitCardSlotWidget
from ..Essentials.JSONManager import JSONManager
from ..Database.Database import read_db, UnitConstruct, WeaponConstruct

# ==============================================================================
# CONFIGURATIONS & LAYOUT METRICS (RESEARCH / TECH TREE)
# ==============================================================================
RESEARCH_CONFIG = {
    "texts": {
        "title": "Tech Tree & Research",
    },

    "modal_width": 920,
    "modal_height": 540,
    "card_width": 140,
    "card_height": 65,
    
    "branch_spacing_x": 190,  # Jarak horizontal (Parent -> Child Column)
    "branch_spacing_y": 16,   # Jarak vertikal antar kartu unit sejajar
    "category_spacing_y": 35, # Jarak vertikal antar kategori
    
    "scroll_speed": 28.0,
    "unlocked_line_color": (80, 200, 240), # Cyan/Biru jika Unlocked
    "locked_line_color": (70, 80, 95),     # Abu-abu jika Locked
    "line_width": 2
}

ROMAN_NUMERALS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]

def get_roman_tier(depth: int) -> str:
    """Konversi kedalaman kedudukan tree (1-indexed) ke Angka Romawi."""
    if 1 <= depth <= len(ROMAN_NUMERALS):
        return ROMAN_NUMERALS[depth - 1]
    return str(depth)


class ResearchPanelWidget(UIWidget):
    """Panel Modal Tech Tree HD dengan penanganan event click presisi."""

    def __init__(
        self,
        categories_data: Dict[str, List[Dict]],
        on_unit_select: Optional[Callable[[Dict], None]] = None,
        width: int = RESEARCH_CONFIG["modal_width"],
        height: int = RESEARCH_CONFIG["modal_height"],
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.on_unit_select = on_unit_select
        self.style_scope = style_scope or {}
        self.categories_data = categories_data
        self.cfg = RESEARCH_CONFIG
        txt_cfg = self.cfg["texts"]
        
        self.scroll_y: float = 0.0
        self.max_scroll_y: float = 0.0

        self.node_connections: List[Tuple[UnitCardSlotWidget, List[UnitCardSlotWidget]]] = []
        self.content_container = UIWidget(width=width - 30, height=height - 60)

        self._title = UILabel(text=txt_cfg["title"], font_size=18, text_color=(230, 235, 240), is_bold=True, style_scope=self.style_scope)
        self.add(self._title)

        self._build_tree()
        self.add(self.content_container)
        self.reposition_children()

    def set_position(self, x: int, y: int):
        super().set_position(x, y)
        self.reposition_children()

    def _build_tree(self):
        self.node_connections.clear()
        start_x = 25
        curr_y = 15

        category_colors = {
            "Infantry": (245, 170, 60),
            "Support": (80, 210, 110),
            "Auxiliary": (80, 180, 230),
            "Armored": (220, 110, 240)
        }

        for cat_name, root_nodes in self.categories_data.items():
            if not root_nodes:
                continue

            color = category_colors.get(cat_name, (220, 225, 230))
            cat_lbl = UILabel(text=cat_name, font_size=15, text_color=color, is_bold=True, style_scope=self.style_scope)
            cat_lbl._rel_x = start_x
            cat_lbl._rel_y = curr_y
            self.content_container.add(cat_lbl)
            curr_y += 30

            for root_node in root_nodes:
                root_w, next_y = self._layout_branch(root_node, col_x=start_x, start_y=curr_y, depth=1)
                curr_y = next_y

            curr_y += self.cfg["category_spacing_y"]

        self.max_scroll_y = max(0.0, float(curr_y - (self.height - 70)))

    def _layout_branch(self, node: Dict, col_x: int, start_y: int, depth: int = 1) -> Tuple[UnitCardSlotWidget, int]:
        card_w = self.cfg["card_width"]
        card_h = self.cfg["card_height"]
        step_x = self.cfg["branch_spacing_x"]
        spacing_y = self.cfg["branch_spacing_y"]

        node["Tier"] = get_roman_tier(depth)

        children = node.get("children", [])
        
        # Buat UnitCardSlotWidget SEKALI saja dengan Callback yang Terhubung Tepat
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
            child_w, next_y = self._layout_branch(child, col_x + step_x, curr_y, depth=depth + 1)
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
        self._title.set_position(self.x + 20, self.y + 14)

        base_x = self.x + 20
        base_y = self.y + 52 + int(self.scroll_y)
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

        clip_rect = pygame.Rect(self.x + 2, self.y + 48, self.width - 4, self.height - 52)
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

        self.content_container.draw(surface)
        surface.set_clip(old_clip)

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        colors_cfg = self.style_scope.get("colors", {})
        bg_color = tuple(colors_cfg.get("panel_bg", [22, 27, 34]))
        accent_cyan = tuple(colors_cfg.get("accent_cyan", [80, 200, 240]))

        pygame.draw.rect(surface, bg_color, (x, y, w, h), border_radius=6)
        pygame.draw.rect(surface, (55, 68, 85), (x, y, w, h), width=1, border_radius=6)
        pygame.draw.line(surface, accent_cyan, (x + 4, y), (x + w - 4, y), 2)
        pygame.draw.line(surface, (45, 55, 68), (x + 2, y + 46), (x + w - 2, y + 46), 1)


class ResearchFactory:
    """Factory khusus untuk mengelola Halaman Tech Tree / Research terintegrasi Database."""

    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory

    def get_research_tree_data(self) -> Dict[str, List[Dict]]:
        categories = ["Infantry", "Support", "Auxiliary", "Armored"]
        raw_rows_by_cat = {cat: [] for cat in categories}

        # 1. Pembacaan SQLite DB domain 'research'
        try:
            db_rows = read_db('research')
            items = []
            if isinstance(db_rows, list):
                items = [r for r in db_rows if isinstance(r, dict)]
            elif isinstance(db_rows, dict):
                if 'sub_domain' in db_rows:
                    items = [db_rows]
                else:
                    for k, v in db_rows.items():
                        if isinstance(v, list):
                            items.extend([x for x in v if isinstance(x, dict)])
                        elif isinstance(v, dict):
                            items.append(v)

            for r in items:
                sub = r.get('sub_domain') or r.get('subDomain') or r.get('Sub_Domain')
                for cat in categories:
                    if sub and str(sub).strip().lower() == cat.lower():
                        raw_rows_by_cat[cat].append(r)
        except Exception as e:
            print(f"[ResearchFactory] DB Read error: {e}")

        # 2. Pembacaan File JSON jika SQLite DB Kosong
        factories_dir = os.path.dirname(os.path.abspath(__file__))
        for cat in categories:
            if not raw_rows_by_cat[cat]:
                possible_paths = [
                    os.path.join(factories_dir, "Custom", f"{cat}.json"),
                    os.path.join("src", "collectiveconciousness", "Factories", "Custom", f"{cat}.json"),
                    os.path.join("Factories", "Custom", f"{cat}.json"),
                ]
                for p in possible_paths:
                    if os.path.exists(p):
                        try:
                            mgr = JSONManager(default_filepath=p)
                            cfg = mgr.load_config()
                            if cfg and isinstance(cfg, dict):
                                for u_name, u_info in cfg.items():
                                    if isinstance(u_info, dict):
                                        raw_rows_by_cat[cat].append({
                                            "name": u_name,
                                            "sub_domain": cat,
                                            "parent_id": u_info.get("Parent"),
                                            "unlocked": u_info.get("Unlocked", False),
                                            "attributes": {"UnitID": u_info.get("UnitID", 0)}
                                        })
                                break
                        except Exception as e:
                            print(f"[ResearchFactory] JSON load error '{p}': {e}")

        # 3. Hubungkan Parent (id int / name string) ke Children & Integrasikan UnitConstruct
        category_trees = {cat: [] for cat in categories}

        for cat in categories:
            raw_list = raw_rows_by_cat[cat]
            if not raw_list:
                continue

            normalized_nodes = []
            for r in raw_list:
                node_id = r.get('id') or r.get('ID')
                name = r.get('name') or r.get('Name') or 'Unit'
                
                p_ref = r.get('parent_id')
                if p_ref is None:
                    p_ref = r.get('Parent') or r.get('parent')
                
                attrs = r.get('attributes') or r.get('Attributes') or {}
                if isinstance(attrs, str):
                    try:
                        attrs = json.loads(attrs)
                    except Exception:
                        attrs = {}
                if isinstance(attrs, dict) and p_ref is None:
                    p_ref = attrs.get('Parent') or attrs.get('parent_id') or attrs.get('parent')

                if str(p_ref).strip() in ['', 'NULL', 'None', 'null', 'none']:
                    p_ref = None

                unlocked = bool(r.get('unlocked', r.get('Unlocked', False)))
                unit_id = attrs.get('UnitID', r.get('UnitID', 0)) if isinstance(attrs, dict) else r.get('UnitID', 0)

                constructor_data = {}
                if unit_id:
                    try:
                        res = UnitConstruct(unit_id)
                        if isinstance(res, dict):
                            constructor_data = res
                    except Exception:
                        pass

                n_dict = {
                    "id": node_id,
                    "name": name,
                    "parent_ref": p_ref,
                    "Unlocked": unlocked,
                    "UnitID": unit_id,
                    "Price": constructor_data.get("Price", constructor_data.get("Cost", 0)),
                    "image_path": constructor_data.get("image_path"),
                    "children": []
                }
                
                # Gabungkan data atribut tambahan dari database
                for k, v in constructor_data.items():
                    if k not in n_dict:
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

    def create_research_page(self, on_unit_select: Optional[Callable[[Dict], None]] = None) -> UIWidget:
        categories_data = self.get_research_tree_data()
        return ResearchPanelWidget(
            categories_data=categories_data,
            on_unit_select=on_unit_select,
            width=RESEARCH_CONFIG["modal_width"],
            height=RESEARCH_CONFIG["modal_height"],
            style_scope=self.factory.style_scope
        )