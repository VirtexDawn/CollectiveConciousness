import os
import getpass
import pygame
from typing import Optional, List
from .UIFactory import (
    UIFactory,
    UIAssetCache,
    UIWidget,
    UILabel,
    ZZZModalPanel,
    ZZZStatCard,
    ZZZ_PALETTE,
    draw_zzz_box,
    draw_skew_tag,
)
from ..Database.Database import read_db


def get_cached_avatar(img_path: str, w: int, h: int) -> Optional[pygame.Surface]:
    return UIAssetCache.get_fitted_image(img_path, w, h)


class ProfileCardWidget(ZZZModalPanel):
    """Kartu Profil Pemain bergaya Zenless Zone Zero Inter-Knot Proxy License (1080p)."""

    def __init__(
        self,
        player_name: str = "Player",
        total_kills: int = 0,
        total_deaths: int = 0,
        total_production: int = 0,
        starting_resource: int = 0,
        avatar_image_path: Optional[str] = None,
        width: int = 840,
        height: int = 386,
        style_scope: Optional[dict] = None
    ):
        super().__init__(
            width=width,
            height=height,
            title="PROXY LICENSE  //  DOSSIER",
            badge_text="VERIFIED",
            header_height=54,
            style_scope=style_scope
        )
        self.av_w, self.av_h = 184, 240
        self._avatar_surface = get_cached_avatar(avatar_image_path, self.av_w - 4, self.av_h - 4)

        self._av_tag = UILabel("PROXY ID", font_size=12, text_color=ZZZ_PALETTE["ink_black"], is_bold=True, style_scope=style_scope)
        self._lbl_name = UILabel(player_name.upper(), font_size=22, text_color=ZZZ_PALETTE["volt_lime"], is_bold=True, style_scope=style_scope)
        self._lbl_role = UILabel("COMMANDER // INTER-KNOT NETWORK", font_size=13, text_color=ZZZ_PALETTE["text_muted"], is_bold=True, style_scope=style_scope)

        self.add(self._av_tag)
        self.add(self._lbl_name)
        self.add(self._lbl_role)

        stat_defs = [
            ("TOTAL KILLS", f"{total_kills:,}", ZZZ_PALETTE["volt_lime"]),
            ("TOTAL DEATHS", f"{total_deaths:,}", ZZZ_PALETTE["hot_coral"]),
            ("PRODUCTION", f"{total_production:,}", ZZZ_PALETTE["electric_cyan"]),
            ("STARTING RES", f"{starting_resource:,}", ZZZ_PALETTE["street_orange"]),
        ]
        self._stat_tiles: List[ZZZStatCard] = []
        for s_title, s_val, s_col in stat_defs:
            tile = ZZZStatCard(title=s_title, value_str=s_val, accent_color=s_col, width=268, height=82, style_scope=style_scope)
            self._stat_tiles.append(tile)
            self.add(tile)

        self.reposition_children()

    def reposition_children(self):
        super().reposition_children()
        if not hasattr(self, "_stat_tiles"):
            return
        av_x, av_y = self.x + 32, self.y + 72
        self._av_tag.set_position(
            av_x + (self.av_w - self._av_tag.width) // 2,
            av_y + self.av_h + 10 + (28 - self._av_tag.height) // 2
        )
        right_x = self.x + 252
        self._lbl_name.set_position(right_x, self.y + 74)
        self._lbl_role.set_position(right_x, self.y + 108)

        grid_y = self.y + 148
        for idx, tile in enumerate(self._stat_tiles):
            tile.set_position(right_x + (idx % 2) * 284, grid_y + (idx // 2) * 96)

    def do_render(self, surface: pygame.Surface):
        super().do_render(surface)
        av_x, av_y = self.x + 32, self.y + 72
        draw_zzz_box(surface, pygame.Rect(av_x, av_y, self.av_w, self.av_h), bg_color=ZZZ_PALETTE["asphalt_dark"], border_color=ZZZ_PALETTE["volt_lime"], shadow_offset=4, border_radius=14)
        if self._avatar_surface:
            surface.blit(self._avatar_surface, (av_x + 2, av_y + 2))
        draw_skew_tag(surface, pygame.Rect(av_x + 24, av_y + self.av_h + 10, self.av_w - 48, 28), ZZZ_PALETTE["street_orange"], ZZZ_PALETTE["ink_black"], skew=7)


class ProfileFactory:
    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory
        self.avatar_path = os.path.join("src", "collectiveconciousness", "Decals", "Portrait", "CombatMedic.jpg")

    def get_desktop_username(self) -> str:
        try:
            return getpass.getuser()
        except Exception:
            return os.environ.get("USERNAME") or os.environ.get("USER") or "Player"

    def create_profile_page(self) -> UIWidget:
        profile_data = read_db("player", sub_domain="Profile")
        if isinstance(profile_data, list) and profile_data:
            profile_data = profile_data[0]
        elif not isinstance(profile_data, dict):
            profile_data = {}

        return ProfileCardWidget(
            player_name=self.get_desktop_username(),
            total_kills=profile_data.get("TotalKills", 0),
            total_deaths=profile_data.get("TotalDeath", 0),
            total_production=profile_data.get("TotalProduction", 0),
            starting_resource=profile_data.get("StartingResource", 0),
            avatar_image_path=self.avatar_path,
            style_scope=self.factory.style_scope
        )