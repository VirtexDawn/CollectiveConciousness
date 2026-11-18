import pygame
import os
import getpass
from typing import Optional, Dict, Tuple, List
from .UIFactory import (
    UIFactory,
    UIWidget,
    UILabel,
    ZZZ_PALETTE,
    draw_diagonal_stripes,
    draw_zzz_box,
    draw_skew_tag,
)
from ..Database.Database import read_db

_AVATAR_CACHE: Dict[Tuple[str, int, int], pygame.Surface] = {}


def get_cached_avatar(img_path: str, w: int, h: int) -> Optional[pygame.Surface]:
    """Memuat dan menskalakan avatar menggunakan metode fit (aspect-ratio preserved)."""
    target_w = max(1, int(w))
    target_h = max(1, int(h))
    key = (img_path, target_w, target_h)
    if key in _AVATAR_CACHE:
        return _AVATAR_CACHE[key]
    if img_path and os.path.exists(img_path):
        try:
            img = pygame.image.load(img_path).convert_alpha()
            src_w, src_h = img.get_size()
            canvas = pygame.Surface((target_w, target_h), pygame.SRCALPHA)
            if src_w > 0 and src_h > 0:
                scale = min(target_w / src_w, target_h / src_h)
                new_w = max(1, int(round(src_w * scale)))
                new_h = max(1, int(round(src_h * scale)))
                scaled = pygame.transform.smoothscale(img, (new_w, new_h))
                canvas.blit(scaled, ((target_w - new_w) // 2, (target_h - new_h) // 2))
            _AVATAR_CACHE[key] = canvas
            return canvas
        except Exception as e:
            print(f"[ProfileCard] Warning: Gagal memuat avatar '{img_path}': {e}")
    return None


class ProxyStatTileWidget(UIWidget):
    """Kotak statistik individual pada kartu identitas Proxy bergaya ZZZ."""

    def __init__(
        self,
        title: str,
        value_str: str,
        accent_color: Tuple[int, int, int],
        width: int = 186,
        height: int = 62,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.accent_color = accent_color
        self.style_scope = style_scope or {}

        self._lbl_title = UILabel(
            text=title.upper(),
            font_size=10,
            text_color=ZZZ_PALETTE["text_muted"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._lbl_val = UILabel(
            text=value_str,
            font_size=18,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self.add(self._lbl_title)
        self.add(self._lbl_val)
        self.reposition_children()

    def reposition_children(self):
        self._lbl_title.set_position(self.x + 14, self.y + 8)
        self._lbl_val.set_position(self.x + 14, self.y + 27)

    def do_render(self, surface: pygame.Surface):
        pygame.draw.rect(surface, ZZZ_PALETTE["ink_black"], (self.x + 2, self.y + 2, self.width, self.height), border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], self.rect, border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], self.rect, width=1, border_radius=10)
        pygame.draw.rect(surface, self.accent_color, (self.x + 1, self.y + 10, 5, self.height - 20), border_radius=3)


class ProfileCardWidget(UIWidget):
    """Kartu Profil Pemain bergaya Zenless Zone Zero Inter-Knot Proxy License."""

    def __init__(
        self,
        player_name: str = "Player",
        total_kills: int = 0,
        total_deaths: int = 0,
        total_production: int = 0,
        starting_resource: int = 0,
        avatar_image_path: Optional[str] = None,
        width: int = 620,
        height: int = 296,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.style_scope = style_scope or {}
        self.player_name = player_name

        # Area gambar dalam: (136 - 4) x (180 - 4) = 132 x 176 (Rasio 3:4)
        self.av_w = 136
        self.av_h = 180
        self._avatar_surface = get_cached_avatar(avatar_image_path, self.av_w - 4, self.av_h - 4)

        # Header Labels
        self._header_title = UILabel(
            text="PROXY LICENSE  //  DOSSIER",
            font_size=15,
            text_color=ZZZ_PALETTE["off_white"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._badge_lbl = UILabel(
            text="VERIFIED",
            font_size=10,
            text_color=ZZZ_PALETTE["ink_black"],
            is_bold=True,
            style_scope=self.style_scope
        )

        # Avatar Sticker & Name Banner
        self._av_tag = UILabel(
            text="PROXY ID",
            font_size=9,
            text_color=ZZZ_PALETTE["ink_black"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._lbl_name = UILabel(
            text=player_name.upper(),
            font_size=17,
            text_color=ZZZ_PALETTE["volt_lime"],
            is_bold=True,
            style_scope=self.style_scope
        )
        self._lbl_role = UILabel(
            text="COMMANDER // INTER-KNOT NETWORK",
            font_size=10,
            text_color=ZZZ_PALETTE["text_muted"],
            is_bold=True,
            style_scope=self.style_scope
        )

        self.add(self._header_title)
        self.add(self._badge_lbl)
        self.add(self._av_tag)
        self.add(self._lbl_name)
        self.add(self._lbl_role)

        # 4 Stat Tiles (Grid 2x2)
        stat_defs = [
            ("TOTAL KILLS", f"{total_kills:,}", ZZZ_PALETTE["volt_lime"]),
            ("TOTAL DEATHS", f"{total_deaths:,}", ZZZ_PALETTE["hot_coral"]),
            ("PRODUCTION", f"{total_production:,}", ZZZ_PALETTE["electric_cyan"]),
            ("STARTING RES", f"{starting_resource:,}", ZZZ_PALETTE["street_orange"]),
        ]
        self._stat_tiles: List[ProxyStatTileWidget] = []
        for s_title, s_val, s_col in stat_defs:
            tile = ProxyStatTileWidget(
                title=s_title,
                value_str=s_val,
                accent_color=s_col,
                width=192,
                height=62,
                style_scope=self.style_scope
            )
            self._stat_tiles.append(tile)
            self.add(tile)

        self.reposition_children()

    def reposition_children(self):
        self._header_title.set_position(self.x + 20, self.y + 13)
        self._badge_lbl.set_position(self.x + self.width - self._badge_lbl.width - 24, self.y + 15)

        av_x = self.x + 26
        av_y = self.y + 58
        self._av_tag.set_position(
            av_x + (self.av_w - self._av_tag.width) // 2,
            av_y + self.av_h + 8 + (22 - self._av_tag.height) // 2
        )

        right_x = self.x + 196
        self._lbl_name.set_position(right_x, self.y + 62)
        self._lbl_role.set_position(right_x, self.y + 88)

        grid_y = self.y + 120
        for idx, tile in enumerate(self._stat_tiles):
            r = idx // 2
            c = idx % 2
            tile.set_position(right_x + c * 204, grid_y + r * 74)

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height

        draw_zzz_box(surface, self.rect, bg_color=ZZZ_PALETTE["asphalt_panel"], border_color=ZZZ_PALETTE["border_rim"], shadow_offset=5, border_radius=14)

        # Diagonal Hazard Header Bar
        header_rect = pygame.Rect(x + 2, y + 2, w - 4, 42)
        draw_diagonal_stripes(surface, header_rect, ZZZ_PALETTE["card_surface"], (25, 27, 34), stripe_w=8, gap=8, border_radius=12)
        pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 44), (x + w - 2, y + 44), 2)

        # Top Right Skewed Verified Pill
        pill_w = self._badge_lbl.width + 22
        pill_rect = pygame.Rect(x + w - pill_w - 14, y + 11, pill_w, 20)
        draw_skew_tag(surface, pill_rect, ZZZ_PALETTE["volt_lime"], ZZZ_PALETTE["ink_black"], skew=6)

        # Avatar Frame 3:4 with Offset Shadow
        av_x, av_y = x + 26, y + 58
        av_rect = pygame.Rect(av_x, av_y, self.av_w, self.av_h)
        draw_zzz_box(surface, av_rect, bg_color=ZZZ_PALETTE["asphalt_dark"], border_color=ZZZ_PALETTE["volt_lime"], shadow_offset=3, border_radius=12)

        if self._avatar_surface:
            surface.blit(self._avatar_surface, (av_x + 2, av_y + 2))

        # Skewed Sticker Below Avatar
        tag_rect = pygame.Rect(av_x + 18, av_y + self.av_h + 8, self.av_w - 36, 22)
        draw_skew_tag(surface, tag_rect, ZZZ_PALETTE["street_orange"], ZZZ_PALETTE["ink_black"], skew=6)


class ProfileFactory:
    """Factory khusus untuk mengelola Halaman Profil Pemain."""

    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory
        self.avatar_path = os.path.join(
            "src", "collectiveconciousness", "Decals", "Portrait", "CombatMedic.jpg"
        )

    def get_desktop_username(self) -> str:
        try:
            return getpass.getuser()
        except Exception:
            return os.environ.get("USERNAME") or os.environ.get("USER") or "Player"

    def create_profile_page(self) -> UIWidget:
        player_name = self.get_desktop_username()

        profile_data = read_db('player', sub_domain='Profile')
        if isinstance(profile_data, list) and profile_data:
            profile_data = profile_data[0]
        elif not isinstance(profile_data, dict):
            profile_data = {}

        return ProfileCardWidget(
            player_name=player_name,
            total_kills=profile_data.get("TotalKills", 0),
            total_deaths=profile_data.get("TotalDeath", 0),
            total_production=profile_data.get("TotalProduction", 0),
            starting_resource=profile_data.get("StartingResource", 0),
            avatar_image_path=self.avatar_path,
            width=620,
            height=296,
            style_scope=self.factory.style_scope
        )