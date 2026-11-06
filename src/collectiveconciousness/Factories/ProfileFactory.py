import pygame
import os
import getpass
from typing import Optional, Dict, Tuple
from .UIFactory import UIFactory, UIWidget, UILabel
from ..Database.Database import read_db

_AVATAR_CACHE: Dict[Tuple[str, int, int], pygame.Surface] = {}

def get_cached_avatar(img_path: str, w: int, h: int) -> Optional[pygame.Surface]:
    key = (img_path, w, h)
    if key in _AVATAR_CACHE:
        return _AVATAR_CACHE[key]
    if img_path and os.path.exists(img_path):
        try:
            img = pygame.image.load(img_path).convert_alpha()
            scaled = pygame.transform.smoothscale(img, (w, h))
            _AVATAR_CACHE[key] = scaled
            return scaled
        except Exception as e:
            print(f"[ProfileCard] Warning: Gagal memuat avatar '{img_path}': {e}")
    return None


class ProfileCardWidget(UIWidget):
    """Panel Card Profil Pemain (Aspect Ratio Square 1:1)."""

    def __init__(
        self,
        player_name: str = "Player",
        total_kills: int = 0,
        total_deaths: int = 0,
        total_production: int = 0,
        starting_resource: int = 0,
        avatar_image_path: Optional[str] = None,
        width: int = 560,
        height: int = 250,
        style_scope: Optional[dict] = None
    ):
        super().__init__(width=width, height=height)
        self.style_scope = style_scope or {}
        self.player_name = player_name
        self.total_kills = total_kills
        self.total_deaths = total_deaths
        self.total_production = total_production
        self.starting_resource = starting_resource

        self.av_size = 140
        self._avatar_surface = get_cached_avatar(avatar_image_path, self.av_size, self.av_size)

        # 1. Header Title Label
        self._header_title = UILabel(text="Profile", font_size=16, text_color=(230, 235, 240), is_bold=True, style_scope=self.style_scope)

        # 2. Stats Labels (Dari Database)
        self._lbl_name = UILabel(text=f"Name:  {player_name}", font_size=13, text_color=(245, 245, 245), is_bold=True, style_scope=self.style_scope)
        self._lbl_kills = UILabel(text=f"Total Kills:  {total_kills:,}", font_size=12, text_color=(80, 220, 120), is_bold=True, style_scope=self.style_scope)
        self._lbl_deaths = UILabel(text=f"Total Death:  {total_deaths:,}", font_size=12, text_color=(240, 90, 90), is_bold=True, style_scope=self.style_scope)
        self._lbl_prod = UILabel(text=f"Total Production:  {total_production:,}", font_size=12, text_color=(80, 200, 240), is_bold=True, style_scope=self.style_scope)
        self._lbl_res = UILabel(text=f"Starting Resource:  {starting_resource:,}", font_size=12, text_color=(245, 215, 90), is_bold=True, style_scope=self.style_scope)

        self.add(self._header_title)
        self.add(self._lbl_name)
        self.add(self._lbl_kills)
        self.add(self._lbl_deaths)
        self.add(self._lbl_prod)
        self.add(self._lbl_res)

        self.reposition_children()

    def reposition_children(self):
        self._header_title.set_position(self.x + 16, self.y + 12)

        start_x = self.x + 175
        start_y = self.y + 50
        spacing = 28

        self._lbl_name.set_position(start_x, start_y)
        self._lbl_kills.set_position(start_x, start_y + spacing * 1)
        self._lbl_deaths.set_position(start_x, start_y + spacing * 2)
        self._lbl_prod.set_position(start_x, start_y + spacing * 3)
        self._lbl_res.set_position(start_x, start_y + spacing * 4)

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height

        colors_cfg = self.style_scope.get("colors", {})
        bg_color = tuple(colors_cfg.get("panel_bg", [22, 27, 34]))
        accent_cyan = tuple(colors_cfg.get("accent_cyan", [80, 200, 240]))
        border_color = (55, 68, 85)

        pygame.draw.rect(surface, bg_color, (x, y, w, h), border_radius=6)
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=1, border_radius=6)

        pygame.draw.line(surface, (45, 55, 68), (x + 2, y + 38), (x + w - 2, y + 38), 1)
        pygame.draw.line(surface, accent_cyan, (x + 4, y), (x + w - 4, y), 2)

        av_x, av_y = x + 16, y + 50
        av_w = av_h = self.av_size

        if self._avatar_surface:
            surface.blit(self._avatar_surface, (av_x, av_y))
        else:
            pygame.draw.rect(surface, (30, 36, 46), (av_x, av_y, av_w, av_h))

        pygame.draw.rect(surface, (60, 75, 95), (av_x, av_y, av_w, av_h), width=1)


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

        profile_card = ProfileCardWidget(
            player_name=player_name,
            total_kills=profile_data.get("TotalKills", 0),
            total_deaths=profile_data.get("TotalDeath", 0),
            total_production=profile_data.get("TotalProduction", 0),
            starting_resource=profile_data.get("StartingResource", 0),
            avatar_image_path=self.avatar_path,
            width=560,
            height=250,
            style_scope=self.factory.style_scope
        )

        return profile_card