import pygame
from typing import Callable, Optional
from .UIFactory import UIFactory, UISlider, UIWidget
from ..Essentials.JSONManager import JSONManager
from ..Database.Database import write_db, read_db


class SettingsModalPanel(UIWidget):
    """Panel Modal Dialog Settings kustom ber-bevel sesuai JSON style."""

    def __init__(self, width: int = 540, height: int = 400, cfg: Optional[dict] = None):
        super().__init__(width=width, height=height)
        self.cfg = cfg or {}

    def do_render(self, surface: pygame.Surface):
        x, y = self.x, self.y
        w, h = self.width, self.height
        dialog_cfg = self.cfg.get("dialog", {})

        bg_color = tuple(dialog_cfg.get("bg_color", [22, 27, 34]))
        border_color = tuple(dialog_cfg.get("border_color", [55, 68, 85]))
        accent_line = tuple(dialog_cfg.get("accent_line", [80, 200, 240]))

        pygame.draw.rect(surface, bg_color, (x, y, w, h), border_radius=6)
        pygame.draw.rect(surface, border_color, (x, y, w, h), width=1, border_radius=6)
        pygame.draw.line(surface, accent_line, (x + 4, y), (x + w - 4, y), 2)


class SettingsFactory:
    """Factory khusus untuk membuat Halaman/Modal Settings yang terintegrasi penuh ke Database."""

    def __init__(
        self,
        ui_factory: UIFactory,
        style_config_path: str = "src/collectiveconciousness/Factories/Custom/SettingsStyle.json"
    ):
        self.factory = ui_factory
        self.json_mgr = JSONManager(default_filepath=style_config_path)
        self.style_cfg = self.json_mgr.load_config()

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
        """Membangun Popup Modal Dialog Settings dengan Tab Vertikal Samping Kiri."""

        dialog_cfg = self.style_cfg.get("dialog", {})
        dlg_w = dialog_cfg.get("width", 540)
        dlg_h = dialog_cfg.get("height", 400)

        container = UIWidget(width=dlg_w + 46, height=dlg_h)

        left_tabs_vbox = self.factory.create_vbox(spacing=4)
        left_tabs_vbox.set_position(0, 45)

        tab_gameplay = self.factory.create_tab_button(
            icon_str="[=]",
            is_active=(self.current_sub_tab == "Gameplay"),
            on_click=lambda e: self._switch_tab("Gameplay", on_refresh),
            style_cfg=self.style_cfg
        )
        tab_sound = self.factory.create_tab_button(
            icon_str="[~]",
            is_active=(self.current_sub_tab == "Sound"),
            on_click=lambda e: self._switch_tab("Sound", on_refresh),
            style_cfg=self.style_cfg
        )
        tab_game = self.factory.create_tab_button(
            icon_str="[+]",
            is_active=(self.current_sub_tab == "Game"),
            on_click=lambda e: self._switch_tab("Game", on_refresh),
            style_cfg=self.style_cfg
        )

        left_tabs_vbox.add(tab_gameplay)
        left_tabs_vbox.add(tab_sound)
        left_tabs_vbox.add(tab_game)
        container.add(left_tabs_vbox)

        modal = SettingsModalPanel(width=dlg_w, height=dlg_h, cfg=self.style_cfg)
        modal.set_position(46, 0)
        container.add(modal)

        title_text = self.current_sub_tab
        title_label = self.factory.create_label(title_text, font_size=18, is_bold=True)
        title_label.set_position(46 + (dlg_w - title_label.width) // 2, 14)
        container.add(title_label)

        btn_close = self.factory.create_button("X", width=28, height=26, is_red=True, on_click=on_close)
        btn_close.set_position(46 + dlg_w - 38, 12)
        container.add(btn_close)

        content_area = UIWidget(width=dlg_w - 60, height=dlg_h - 70)
        content_area.set_position(80, 65)

        if self.current_sub_tab == "Gameplay":
            sub_content = self._build_gameplay_subpage()
        elif self.current_sub_tab == "Sound":
            sub_content = self._build_sound_subpage(
                current_bgm_vol=current_bgm_vol,
                current_sfx_vol=current_sfx_vol,
                on_music_volume_change=on_music_volume_change,
                on_sfx_volume_change=on_sfx_volume_change
            )
        else:
            sub_content = self._build_game_subpage()

        content_area.add(sub_content)
        container.add(content_area)

        return container

    def _build_sound_subpage(
        self,
        current_bgm_vol: float,
        current_sfx_vol: float,
        on_music_volume_change: Optional[Callable[[float], None]],
        on_sfx_volume_change: Optional[Callable[[float], None]]
    ) -> UIWidget:
        """Sub-page: Sound Options (Music & SFX) tersambung ke DB dan Audio Manager."""
        vbox = self.factory.create_vbox(spacing=16)

        # 1. Utamakan pembacaan nilai tersimpan di DB
        db_music = read_db('settings', sub_domain='Sound', key='Music')
        music_val = float(db_music) if db_music is not None else (current_bgm_vol * 100.0)

        db_sfx = read_db('settings', sub_domain='Sound', key='SFX')
        sfx_val = float(db_sfx) if db_sfx is not None else (current_sfx_vol * 100.0)

        # 2. Music Slider
        bgm_lbl = self.factory.create_label(f"Music: {int(music_val)}%", font_size=12, is_bold=True)
        bgm_slider = UISlider(value=music_val, min_value=0, max_value=100, width=360)

        @bgm_slider.event("on_change")
        def _on_bgm(e):
            val_int = int(e.new_value)
            bgm_lbl.set_text(f"Music: {val_int}%")

            # Tulis ke Database
            write_db('settings', sub_domain='Sound', key='Music', value=val_int)

            # Panggil callback UICore untuk mengubah volume Pygame secara langsung (0.0 .. 1.0)
            if on_music_volume_change:
                on_music_volume_change(val_int / 100.0)

        vbox.add(bgm_lbl)
        vbox.add(bgm_slider)

        # 3. SFX Slider
        sfx_lbl = self.factory.create_label(f"Effects: {int(sfx_val)}%", font_size=12, is_bold=True)
        sfx_slider = UISlider(value=sfx_val, min_value=0, max_value=100, width=360)

        @sfx_slider.event("on_change")
        def _on_sfx(e):
            val_int = int(e.new_value)
            sfx_lbl.set_text(f"Effects: {val_int}%")

            # Tulis ke Database
            write_db('settings', sub_domain='Sound', key='SFX', value=val_int)

            # Panggil callback UICore untuk mengubah volume SFX secara langsung (0.0 .. 1.0)
            if on_sfx_volume_change:
                on_sfx_volume_change(val_int / 100.0)

        vbox.add(sfx_lbl)
        vbox.add(sfx_slider)

        now_playing = self.factory.create_label(
            "Currently playing: Dying hope -\nOnkel - lobby",
            font_size=11,
            color=(160, 200, 230),
            is_bold=True
        )
        vbox.add(now_playing)

        return vbox

    def _switch_tab(self, tab_name: str, on_refresh: Optional[Callable]):
        if self.current_sub_tab != tab_name:
            self.current_sub_tab = tab_name
            if on_refresh:
                on_refresh()

    def _build_gameplay_subpage(self) -> UIWidget:
        """Sub-page: Gameplay Options (RawHealthValue, NightTime)."""
        vbox = self.factory.create_vbox(spacing=12)

        raw_health_val = read_db('settings', sub_domain='Gameplay', key='RawHealthValue')
        raw_health_val = bool(raw_health_val) if raw_health_val is not None else False

        night_time_val = read_db('settings', sub_domain='Gameplay', key='NightTime')
        night_time_val = bool(night_time_val) if night_time_val is not None else False

        items = [
            (
                "Raw health values",
                raw_health_val,
                lambda v: write_db('settings', sub_domain='Gameplay', key='RawHealthValue', value=v)
            ),
            (
                "Night time",
                night_time_val,
                lambda v: write_db('settings', sub_domain='Gameplay', key='NightTime', value=v)
            ),
        ]

        for label_text, is_on, toggle_cb in items:
            row = UIWidget(width=420, height=26)
            lbl = self.factory.create_label(label_text, font_size=12, is_bold=True)
            tog = self.factory.create_toggle(is_on=is_on, on_toggle=toggle_cb, style_cfg=self.style_cfg)

            lbl.set_position(0, (26 - lbl.height) // 2)
            tog.set_position(310, 0)

            row.add(lbl)
            row.add(tog)
            vbox.add(row)

            if label_text == "Night time":
                note = self.factory.create_label("(Note: does not apply in the lobby)", font_size=9, color=(140, 150, 165))
                vbox.add(note)

        return vbox

    def _build_sound_subpage(
        self,
        current_bgm_vol: float,
        current_sfx_vol: float,
        on_music_volume_change: Optional[Callable[[float], None]],
        on_sfx_volume_change: Optional[Callable[[float], None]]
    ) -> UIWidget:
        """Sub-page: Sound Options (Music, SFX)."""
        vbox = self.factory.create_vbox(spacing=16)

        # Prioritaskan pembacaan dari DB. Jika DB kosong, baru gunakan fallback nilai dari Pygame
        db_music = read_db('settings', sub_domain='Sound', key='Music')
        music_val = float(db_music) if db_music is not None else (current_bgm_vol * 100.0)

        db_sfx = read_db('settings', sub_domain='Sound', key='SFX')
        sfx_val = float(db_sfx) if db_sfx is not None else (current_sfx_vol * 100.0)

        # Music Slider
        bgm_lbl = self.factory.create_label(f"Music: {int(music_val)}%", font_size=12, is_bold=True)
        bgm_slider = UISlider(value=music_val, min_value=0, max_value=100, width=360)

        @bgm_slider.event("on_change")
        def _on_bgm(e):
            val_int = int(e.new_value)
            bgm_lbl.set_text(f"Music: {val_int}%")

            # 1. Simpan ke database
            write_db('settings', sub_domain='Sound', key='Music', value=val_int)

            # 2. Trigger callback ubah volume BGM Pygame
            if on_music_volume_change:
                on_music_volume_change(val_int / 100.0)

        vbox.add(bgm_lbl)
        vbox.add(bgm_slider)

        # SFX Slider
        sfx_lbl = self.factory.create_label(f"Effects: {int(sfx_val)}%", font_size=12, is_bold=True)
        sfx_slider = UISlider(value=sfx_val, min_value=0, max_value=100, width=360)

        @sfx_slider.event("on_change")
        def _on_sfx(e):
            val_int = int(e.new_value)
            sfx_lbl.set_text(f"Effects: {val_int}%")

            # 1. Simpan ke database
            write_db('settings', sub_domain='Sound', key='SFX', value=val_int)

            # 2. Trigger callback ubah volume SFX Pygame
            if on_sfx_volume_change:
                on_sfx_volume_change(val_int / 100.0)

        vbox.add(sfx_lbl)
        vbox.add(sfx_slider)

        now_playing = self.factory.create_label(
            "Currently playing: Dying hope -\nOnkel - lobby",
            font_size=11,
            color=(160, 200, 230),
            is_bold=True
        )
        vbox.add(now_playing)

        return vbox

    def _build_game_subpage(self) -> UIWidget:
        """Sub-page: Game Settings (AnimationSpeed)."""
        vbox = self.factory.create_vbox(spacing=16)

        db_speed = read_db('settings', sub_domain='Game', key='AnimationSpeed')
        anim_speed = int(db_speed) if db_speed is not None else 1

        speed_lbl = self.factory.create_label(f"Animation speed: {anim_speed}x", font_size=12, is_bold=True)
        speed_slider = UISlider(value=anim_speed, min_value=1, max_value=5, width=360)

        @speed_slider.event("on_change")
        def _on_speed(e):
            val_int = int(e.new_value)
            speed_lbl.set_text(f"Animation speed: {val_int}x")
            write_db('settings', sub_domain='Game', key='AnimationSpeed', value=val_int)

        vbox.add(speed_lbl)
        vbox.add(speed_slider)

        return vbox