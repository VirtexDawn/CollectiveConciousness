from typing import Callable, Optional
from .UIFactory import (
    UIFactory,
    UISlider,
    UIWidget,
    TDSModalPanel,
    TDSKeyValueCard,
    TDS_PALETTE,
    UI_PRESETS,
)
from ..Database.Database import write_db, read_db


class SettingsFactory:
    """Factory khusus untuk membuat Halaman/Modal Settings bergaya Modern Roblox TDS."""

    def __init__(self, ui_factory: UIFactory):
        self.factory = ui_factory
        self.style_cfg = {
            "dialog": {
                "width": UI_PRESETS["settings"]["dialog_width"],
                "height": UI_PRESETS["settings"]["dialog_height"],
            }
        }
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
        dlg_w = UI_PRESETS["settings"]["dialog_width"]
        dlg_h = UI_PRESETS["settings"]["dialog_height"]
        tab_w = UI_PRESETS["settings"]["tab_width"]
        container = UIWidget(width=dlg_w + tab_w, height=dlg_h)

        left_tabs = self.factory.create_vbox(spacing=10)
        left_tabs.set_position(0, 72)
        for icon_txt, tab_key in [("GAME", "Gameplay"), ("AUDIO", "Sound"), ("SYS", "Game")]:
            left_tabs.add(
                self.factory.create_tab_button(
                    icon_str=icon_txt,
                    width=tab_w,
                    height=UI_PRESETS["tab_button"]["height"],
                    is_active=(self.current_sub_tab == tab_key),
                    on_click=lambda e, tk=tab_key: self._switch_tab(tk, on_refresh),
                    style_cfg=self.style_cfg
                )
            )
        container.add(left_tabs)

        modal = TDSModalPanel(
            width=dlg_w,
            height=dlg_h,
            title=f"SETTINGS  //  {self.current_sub_tab.upper()}",
            header_height=60,
            on_close=on_close,
            style_scope=self.factory.style_scope
        )
        modal.set_position(tab_w, 0)
        container.add(modal)

        panel_w = dlg_w - 60
        if self.current_sub_tab == "Gameplay":
            sub_content = self._build_gameplay_subpage(panel_w)
        elif self.current_sub_tab == "Sound":
            sub_content = self._build_sound_subpage(panel_w, current_bgm_vol, current_sfx_vol, on_music_volume_change, on_sfx_volume_change)
        else:
            sub_content = self._build_game_subpage(panel_w, kwargs.get("is_fullscreen", False), kwargs.get("on_toggle_fullscreen"))

        sub_content.set_position(tab_w + 30, 82)
        container.add(sub_content)
        return container

    def _switch_tab(self, tab_name: str, on_refresh: Optional[Callable]):
        if self.current_sub_tab != tab_name:
            self.current_sub_tab = tab_name
            if on_refresh:
                on_refresh()

    def _make_toggle_row(self, panel_w: int, label_text: str, is_on: bool, on_toggle: Callable[[bool], None]) -> UIWidget:
        row = TDSKeyValueCard(key_text=label_text, width=panel_w, height=56, style_scope=self.factory.style_scope)
        tog = self.factory.create_toggle(is_on=is_on, on_toggle=on_toggle, style_cfg=self.style_cfg)
        tog.set_position(panel_w - tog.width - 18, (56 - tog.height) // 2)
        row.add(tog)
        return row

    def _make_slider_row(self, panel_w: int, title_fmt: str, value: float, min_val: float, max_val: float, on_val: Callable[[int], None]) -> UIWidget:
        card = TDSKeyValueCard(key_text="", width=panel_w, height=92, style_scope=self.factory.style_scope)
        lbl = self.factory.create_label(title_fmt.format(val=int(value)), font_size=15, color=TDS_PALETTE["off_white"], is_bold=True)
        lbl.set_position(18, 12)
        slider = UISlider(value=value, min_value=min_val, max_value=max_val, width=panel_w - 36)
        slider.set_position(18, 46)

        @slider.event("on_change")
        def _on_chg(e):
            v = int(e.new_value)
            lbl.set_text(title_fmt.format(val=v))
            on_val(v)

        card.add(lbl)
        card.add(slider)
        return card

    def _build_gameplay_subpage(self, panel_w: int) -> UIWidget:
        vbox = self.factory.create_vbox(spacing=16)
        # Raw Health Values & Night Time Combat telah dihapus sesuai permintaan
        vbox.add(
            TDSKeyValueCard(
                key_text="NO GAMEPLAY MODIFIERS CONFIGURED",
                width=panel_w,
                height=56,
                style_scope=self.factory.style_scope
            )
        )
        return vbox

    def _build_sound_subpage(self, panel_w: int, bgm_vol: float, sfx_vol: float, on_bgm: Optional[Callable[[float], None]], on_sfx: Optional[Callable[[float], None]]) -> UIWidget:
        vbox = self.factory.create_vbox(spacing=18)
        db_m = read_db("settings", sub_domain="Sound", key="Music")
        db_s = read_db("settings", sub_domain="Sound", key="SFX")

        def _chg_m(v: int):
            write_db("settings", sub_domain="Sound", key="Music", value=v)
            if on_bgm:
                on_bgm(v / 100.0)

        def _chg_s(v: int):
            write_db("settings", sub_domain="Sound", key="SFX", value=v)
            if on_sfx:
                on_sfx(v / 100.0)

        vbox.add(self._make_slider_row(panel_w, "MUSIC VOLUME  //  {val}%", float(db_m) if db_m is not None else bgm_vol * 100.0, 0, 100, _chg_m))
        vbox.add(self._make_slider_row(panel_w, "SFX VOLUME  //  {val}%", float(db_s) if db_s is not None else sfx_vol * 100.0, 0, 100, _chg_s))
        return vbox

    def _build_game_subpage(self, panel_w: int, is_fullscreen: bool = False, on_toggle_fs: Optional[Callable[[bool], None]] = None) -> UIWidget:
        vbox = self.factory.create_vbox(spacing=16)

        def _fs_cb(val: bool):
            write_db("settings", sub_domain="Game", key="Fullscreen", value=val)
            if on_toggle_fs:
                on_toggle_fs(val)

        vbox.add(self._make_toggle_row(panel_w, "FULLSCREEN MODE  (F11)", is_fullscreen, _fs_cb))

        # Combat Animation Speed dihapus, digantikan Trainer Mode di dalam Sub-Section Game
        trainer_mode = bool(read_db("settings", sub_domain="Game", key="TrainerMode") or False)
        vbox.add(
            self._make_toggle_row(
                panel_w,
                "TRAINER MODE",
                trainer_mode,
                lambda v: write_db("settings", sub_domain="Game", key="TrainerMode", value=v)
            )
        )
        return vbox