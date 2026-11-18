import pygame
from typing import Callable, Optional
from .UIFactory import (
    UIFactory,
    UISlider,
    UIWidget,
    ZZZ_PALETTE,
    draw_diagonal_stripes,
    draw_zzz_box,
)
from ..Essentials.JSONManager import JSONManager
from ..Database.Database import write_db, read_db


class SettingsModalPanel(UIWidget):
    """Panel Modal Dialog Settings bergaya Zenless Zone Zero."""

    def __init__(self, width: int = 560, height: int = 400, cfg: Optional[dict] = None):
        super().__init__(width=width, height=height)
        self.cfg = cfg or {}

    def do_render(self, surface: pygame.Surface):
        x, y, w, h = self.x, self.y, self.width, self.height

        draw_zzz_box(surface, self.rect, bg_color=ZZZ_PALETTE["asphalt_panel"], border_color=ZZZ_PALETTE["border_rim"], shadow_offset=5, border_radius=14)

        # Top Diagonal Hazard Header
        header_rect = pygame.Rect(x + 2, y + 2, w - 4, 46)
        draw_diagonal_stripes(surface, header_rect, ZZZ_PALETTE["card_surface"], (25, 27, 34), stripe_w=8, gap=8, border_radius=12)
        pygame.draw.line(surface, ZZZ_PALETTE["ink_black"], (x + 2, y + 48), (x + w - 2, y + 48), 2)


class ZZZSettingRowCard(UIWidget):
    """Kartu Baris Pengaturan bergaya ZZZ."""

    def __init__(self, width: int = 460, height: int = 44):
        super().__init__(width=width, height=height)

    def do_render(self, surface: pygame.Surface):
        pygame.draw.rect(surface, ZZZ_PALETTE["card_surface"], self.rect, border_radius=10)
        pygame.draw.rect(surface, ZZZ_PALETTE["border_rim"], self.rect, width=1, border_radius=10)


class SettingsFactory:
    """Factory khusus untuk membuat Halaman/Modal Settings bergaya ZZZ."""

    def __init__(
        self,
        ui_factory: UIFactory,
        style_config_path: str = "src/collectiveconciousness/Factories/Custom/SettingsStyle.json"
    ):
        self.factory = ui_factory
        self.style_cfg = {"dialog": {"width": 560, "height": 400}}
        self.current_sub_tab: str = "Gameplay"

        self.current_sub_tab: str = "Gameplay"

    def create_settings_page(
        self,
        current_bgm_vol: float = 0.4,
        current_sfx_vol: float = 1.0,
        on_music_volume_change: Optional[Callable[[float], None]] = None,
        on_sfx_volume_change: Optional[Callable[[float], None]] = None,
        on_close: Optional[Callable] = None,
        on_refresh: Optional[Callable] = None,
        **kwargs
    ) -> UIWidget:
        """Membangun Popup Modal Dialog Settings dengan Tab Vertikal Samping Kiri ala ZZZ."""

        dialog_cfg = self.style_cfg.get("dialog", {})
        dlg_w = max(560, dialog_cfg.get("width", 560))
        dlg_h = max(400, dialog_cfg.get("height", 400))

        tab_w = 56
        container = UIWidget(width=dlg_w + tab_w, height=dlg_h)

        left_tabs_vbox = self.factory.create_vbox(spacing=8)
        left_tabs_vbox.set_position(0, 58)

        tab_gameplay = self.factory.create_tab_button(
            icon_str="GAME",
            width=tab_w,
            height=48,
            is_active=(self.current_sub_tab == "Gameplay"),
            on_click=lambda e: self._switch_tab("Gameplay", on_refresh),
            style_cfg=self.style_cfg
        )
        tab_sound = self.factory.create_tab_button(
            icon_str="AUDIO",
            width=tab_w,
            height=48,
            is_active=(self.current_sub_tab == "Sound"),
            on_click=lambda e: self._switch_tab("Sound", on_refresh),
            style_cfg=self.style_cfg
        )
        tab_game = self.factory.create_tab_button(
            icon_str="SYS",
            width=tab_w,
            height=48,
            is_active=(self.current_sub_tab == "Game"),
            on_click=lambda e: self._switch_tab("Game", on_refresh),
            style_cfg=self.style_cfg
        )

        left_tabs_vbox.add(tab_gameplay)
        left_tabs_vbox.add(tab_sound)
        left_tabs_vbox.add(tab_game)
        container.add(left_tabs_vbox)

        modal = SettingsModalPanel(width=dlg_w, height=dlg_h, cfg=self.style_cfg)
        modal.set_position(tab_w, 0)
        container.add(modal)

        title_text = f"OPTIONS  //  {self.current_sub_tab.upper()}"
        title_label = self.factory.create_label(title_text, font_size=15, color=ZZZ_PALETTE["off_white"], is_bold=True)
        title_label.set_position(tab_w + 20, 14)
        container.add(title_label)

        btn_close = self.factory.create_button("X", width=32, height=28, is_red=True, on_click=on_close)
        btn_close.set_position(tab_w + dlg_w - 44, 10)
        container.add(btn_close)

        content_area = UIWidget(width=dlg_w - 48, height=dlg_h - 72)
        content_area.set_position(tab_w + 24, 64)

        is_fullscreen = kwargs.get("is_fullscreen", False)
        on_toggle_fullscreen = kwargs.get("on_toggle_fullscreen")

        if self.current_sub_tab == "Gameplay":
            sub_content = self._build_gameplay_subpage(dlg_w - 48)
        elif self.current_sub_tab == "Sound":
            sub_content = self._build_sound_subpage(
                panel_w=dlg_w - 48,
                current_bgm_vol=current_bgm_vol,
                current_sfx_vol=current_sfx_vol,
                on_music_volume_change=on_music_volume_change,
                on_sfx_volume_change=on_sfx_volume_change
            )
        else:
            sub_content = self._build_game_subpage(
                panel_w=dlg_w - 48,
                is_fullscreen=is_fullscreen,
                on_toggle_fullscreen=on_toggle_fullscreen
            )

        content_area.add(sub_content)
        container.add(content_area)

        return container

    def _switch_tab(self, tab_name: str, on_refresh: Optional[Callable]):
        if self.current_sub_tab != tab_name:
            self.current_sub_tab = tab_name
            if on_refresh:
                on_refresh()

    def _build_gameplay_subpage(self, panel_w: int) -> UIWidget:
        """Sub-page: Gameplay Options (RawHealthValue, NightTime)."""
        vbox = self.factory.create_vbox(spacing=12)

        raw_health_val = read_db('settings', sub_domain='Gameplay', key='RawHealthValue')
        raw_health_val = bool(raw_health_val) if raw_health_val is not None else False

        night_time_val = read_db('settings', sub_domain='Gameplay', key='NightTime')
        night_time_val = bool(night_time_val) if night_time_val is not None else False

        items = [
            (
                "RAW HEALTH VALUES",
                raw_health_val,
                lambda v: write_db('settings', sub_domain='Gameplay', key='RawHealthValue', value=v)
            ),
            (
                "NIGHT TIME COMBAT",
                night_time_val,
                lambda v: write_db('settings', sub_domain='Gameplay', key='NightTime', value=v)
            ),
        ]

        for label_text, is_on, toggle_cb in items:
            row = ZZZSettingRowCard(width=panel_w, height=44)
            lbl = self.factory.create_label(label_text, font_size=12, color=ZZZ_PALETTE["off_white"], is_bold=True)
            tog = self.factory.create_toggle(is_on=is_on, on_toggle=toggle_cb, style_cfg=self.style_cfg)

            lbl.set_position(16, (44 - lbl.height) // 2)
            tog.set_position(panel_w - tog.width - 14, (44 - tog.height) // 2)

            row.add(lbl)
            row.add(tog)
            vbox.add(row)

            if label_text == "NIGHT TIME COMBAT":
                note = self.factory.create_label("// NOTE: DOES NOT APPLY IN INTER-KNOT LOBBY", font_size=10, color=ZZZ_PALETTE["volt_lime"], is_bold=True)
                vbox.add(note)

        return vbox

    def _build_sound_subpage(
        self,
        panel_w: int,
        current_bgm_vol: float,
        current_sfx_vol: float,
        on_music_volume_change: Optional[Callable[[float], None]],
        on_sfx_volume_change: Optional[Callable[[float], None]]
    ) -> UIWidget:
        """Sub-page: Sound Options (Music, SFX)."""
        vbox = self.factory.create_vbox(spacing=14)

        db_music = read_db('settings', sub_domain='Sound', key='Music')
        music_val = float(db_music) if db_music is not None else (current_bgm_vol * 100.0)

        db_sfx = read_db('settings', sub_domain='Sound', key='SFX')
        sfx_val = float(db_sfx) if db_sfx is not None else (current_sfx_vol * 100.0)

        # Music Card
        bgm_card = ZZZSettingRowCard(width=panel_w, height=74)
        bgm_lbl = self.factory.create_label(f"MUSIC VOLUME  //  {int(music_val)}%", font_size=12, color=ZZZ_PALETTE["off_white"], is_bold=True)
        bgm_lbl.set_position(16, 10)
        bgm_slider = UISlider(value=music_val, min_value=0, max_value=100, width=panel_w - 32)
        bgm_slider.set_position(16, 36)

        @bgm_slider.event("on_change")
        def _on_bgm(e):
            val_int = int(e.new_value)
            bgm_lbl.set_text(f"MUSIC VOLUME  //  {val_int}%")
            write_db('settings', sub_domain='Sound', key='Music', value=val_int)
            if on_music_volume_change:
                on_music_volume_change(val_int / 100.0)

        bgm_card.add(bgm_lbl)
        bgm_card.add(bgm_slider)
        vbox.add(bgm_card)

        # SFX Card
        sfx_card = ZZZSettingRowCard(width=panel_w, height=74)
        sfx_lbl = self.factory.create_label(f"SFX VOLUME  //  {int(sfx_val)}%", font_size=12, color=ZZZ_PALETTE["off_white"], is_bold=True)
        sfx_lbl.set_position(16, 10)
        sfx_slider = UISlider(value=sfx_val, min_value=0, max_value=100, width=panel_w - 32)
        sfx_slider.set_position(16, 36)

        @sfx_slider.event("on_change")
        def _on_sfx(e):
            val_int = int(e.new_value)
            sfx_lbl.set_text(f"SFX VOLUME  //  {val_int}%")
            write_db('settings', sub_domain='Sound', key='SFX', value=val_int)
            if on_sfx_volume_change:
                on_sfx_volume_change(val_int / 100.0)

        sfx_card.add(sfx_lbl)
        sfx_card.add(sfx_slider)
        vbox.add(sfx_card)

        now_playing = self.factory.create_label(
            "// AUDIO DECK: INTER-KNOT LOUNGE STREAM",
            font_size=10,
            color=ZZZ_PALETTE["volt_lime"],
            is_bold=True
        )
        vbox.add(now_playing)

        return vbox

    def _build_game_subpage(
        self,
        panel_w: int,
        is_fullscreen: bool = False,
        on_toggle_fullscreen: Optional[Callable[[bool], None]] = None
    ) -> UIWidget:
        """Sub-page: Game Settings (Fullscreen Mode, AnimationSpeed)."""
        vbox = self.factory.create_vbox(spacing=14)

        # Fullscreen / Windowed Toggle Card
        fs_row = ZZZSettingRowCard(width=panel_w, height=44)
        fs_lbl = self.factory.create_label(
            "FULLSCREEN MODE  (F11)",
            font_size=12,
            color=ZZZ_PALETTE["off_white"],
            is_bold=True
        )

        def _handle_fs_toggle(val: bool):
            write_db('settings', sub_domain='Game', key='Fullscreen', value=val)
            if on_toggle_fullscreen:
                on_toggle_fullscreen(val)

        fs_tog = self.factory.create_toggle(is_on=is_fullscreen, on_toggle=_handle_fs_toggle, style_cfg=self.style_cfg)
        fs_lbl.set_position(16, (44 - fs_lbl.height) // 2)
        fs_tog.set_position(panel_w - fs_tog.width - 14, (44 - fs_tog.height) // 2)
        fs_row.add(fs_lbl)
        fs_row.add(fs_tog)
        vbox.add(fs_row)

        # Animation Speed Card
        db_speed = read_db('settings', sub_domain='Game', key='AnimationSpeed')
        anim_speed = int(db_speed) if db_speed is not None else 1

        speed_card = ZZZSettingRowCard(width=panel_w, height=74)
        speed_lbl = self.factory.create_label(f"COMBAT ANIMATION SPEED  //  {anim_speed}X", font_size=12, color=ZZZ_PALETTE["off_white"], is_bold=True)
        speed_lbl.set_position(16, 10)
        speed_slider = UISlider(value=anim_speed, min_value=1, max_value=5, width=panel_w - 32)
        speed_slider.set_position(16, 36)

        @speed_slider.event("on_change")
        def _on_speed(e):
            val_int = int(e.new_value)
            speed_lbl.set_text(f"COMBAT ANIMATION SPEED  //  {val_int}X")
            write_db('settings', sub_domain='Game', key='AnimationSpeed', value=val_int)

        speed_card.add(speed_lbl)
        speed_card.add(speed_slider)
        vbox.add(speed_card)

        return vbox