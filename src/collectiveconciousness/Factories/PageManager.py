from __future__ import annotations
import pygame
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Tuple

from .UIFactory import PALETTE, RenderCache, TweenEngine, get_gl_renderer
from .MainMenuFactory import MainMenuFactory
from .SettingsFactory import SettingsFactory
from .ResearchFactory import AlmanacFactory
from .LoadoutFactory import LoadoutFactory
from .ProfileFactory import ProfileFactory
from .CinematicEffects import CinematicBackdropFX
from .TweenService import TweenService, TweenInfo, Tween, Enum


@dataclass
class AppContext:
    tweens: TweenEngine
    sfx_mgr: Any
    music_mgr: Any
    decal_mgr: Any
    loading_page: Any
    get_backdrop: Callable[[], Optional[pygame.Surface]]
    get_bg_color: Callable[[], Tuple[int, int, int]]
    is_fullscreen: Callable[[], bool]
    set_fullscreen: Callable[[bool], None]
    shared_state: Dict[str, Any] = field(default_factory=dict)


class BaseRendererGroup:
    group_id: str = "base"

    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.is_active: bool = False

    def on_enter(self, payload: Optional[Dict[str, Any]] = None):
        self.is_active = True

    def on_exit(self):
        self.is_active = False

    def on_resize(self, bounds: Tuple[int, int]):
        pass

    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        return False

    def update(self, dt: float, bounds: Tuple[int, int]):
        pass

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], fps: int = 60):
        pass


class PageManager:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self._groups: Dict[str, BaseRendererGroup] = {}
        self._active_id: Optional[str] = None
        self._pending_id: Optional[str] = None
        self._fade_alpha: float = 0.0
        self._fade_tween: Optional[Tween] = None
        self._fade_surface: Optional[pygame.Surface] = None
        self._fade_surface_size: Tuple[int, int] = (0, 0)

    @property
    def active_group_id(self) -> Optional[str]:
        return self._active_id

    @property
    def active_group(self) -> Optional[BaseRendererGroup]:
        if self._active_id is None:
            return None
        return self._groups.get(self._active_id)

    def register(self, group_id: str, group: BaseRendererGroup) -> BaseRendererGroup:
        group.group_id = group_id
        self._groups[group_id] = group
        return group

    def get(self, group_id: str) -> Optional[BaseRendererGroup]:
        return self._groups.get(group_id)

    def _cancel_active_fade(self):
        if self._fade_tween is not None and self._fade_tween.IsPlaying:
            self._fade_tween.Cancel()
        self._fade_tween = None
        self._pending_id = None

    def switch_to(
        self,
        group_id: str,
        payload: Optional[Dict[str, Any]] = None,
        *,
        use_fade: bool = True,
        fade_duration: float = 0.24,
    ):
        target = self._groups.get(group_id)
        if target is None:
            raise KeyError(f"PageManager: Renderer Group '{group_id}' belum terdaftar.")

        if self._pending_id is None and self._active_id == group_id and not payload:
            return
        if self._pending_id == group_id and not payload:
            return

        self._cancel_active_fade()

        def _commit_switch():
            prev = self.active_group
            if prev is not None:
                prev.on_exit()
            self._pending_id = None
            self._active_id = group_id
            target.on_enter(payload=payload)

        if not use_fade or self._active_id is None:
            _commit_switch()
            self._fade_alpha = 0.0
            return

        self._pending_id = group_id
        half = max(0.06, fade_duration * 0.5)
        tw_out = TweenService.TweenValue(
            self._fade_alpha,
            255.0,
            lambda v: setattr(self, "_fade_alpha", v),
            TweenInfo.new(half, Enum.EasingStyle.Quad, Enum.EasingDirection.Out),
            name="page_router_fade",
        )
        self._fade_tween = tw_out

        def _after_out(state: Enum.PlaybackState):
            if state != Enum.PlaybackState.Completed:
                return
            _commit_switch()
            self._fade_tween = TweenService.TweenValue(
                255.0,
                0.0,
                lambda v: setattr(self, "_fade_alpha", v),
                TweenInfo.new(half, Enum.EasingStyle.Quad, Enum.EasingDirection.In),
                name="page_router_fade",
            )

        tw_out.Completed.Once(_after_out)

    def on_resize(self, bounds: Tuple[int, int]):
        for grp in self._groups.values():
            grp.on_resize(bounds)

    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        grp = self.active_group
        if grp is None:
            return False
        return grp.handle_event(event, bounds)

    def update(self, dt: float, bounds: Tuple[int, int]):
        grp = self.active_group
        if grp is not None:
            grp.update(dt, bounds)

    def draw_fade(self, surf: pygame.Surface, bounds: Tuple[int, int]):
        if self._fade_alpha <= 1.0:
            return
        sw, sh = bounds
        a = int(min(255, round(self._fade_alpha)))
        gl = get_gl_renderer()
        if gl is not None:
            gl.draw_box(0, 0, sw, sh, (8, 10, 15, a), radius=0)
            return
        if self._fade_surface is None or self._fade_surface_size != (sw, sh):
            self._fade_surface = pygame.Surface((sw, sh))
            self._fade_surface.fill((8, 10, 15))
            self._fade_surface_size = (sw, sh)
        self._fade_surface.set_alpha(a)
        surf.blit(self._fade_surface, (0, 0))

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], fps: int = 60, include_fade: bool = True):
        grp = self.active_group
        if grp is not None:
            grp.draw(surf, bounds, fps=fps)
        if include_fade:
            self.draw_fade(surf, bounds)


class MainMenuRenderer(BaseRendererGroup):
    group_id = "main_menu"

    def __init__(
        self,
        ctx: AppContext,
        on_deploy_campaign: Optional[Callable[[Dict[str, Any]], None]] = None,
    ):
        super().__init__(ctx)
        self.on_deploy_campaign = on_deploy_campaign
        self.backdrop_fx = CinematicBackdropFX()
        self.main_menu = MainMenuFactory(tweens=ctx.tweens, sfx_mgr=ctx.sfx_mgr)
        self.settings_page = SettingsFactory(tweens=ctx.tweens, sfx_mgr=ctx.sfx_mgr)
        self.almanac_page = AlmanacFactory(tweens=ctx.tweens, sfx_mgr=ctx.sfx_mgr)
        self.loadout_page = LoadoutFactory(tweens=ctx.tweens, sfx_mgr=ctx.sfx_mgr)
        self.profile_page = ProfileFactory(
            tweens=ctx.tweens,
            sfx_mgr=ctx.sfx_mgr,
            on_slot_changed=lambda _slot: self.on_save_data_changed(),
        )
        self.current_main_page: str = "Lobby"
        self.current_sub_page: str = self._resolve_default_sub_page()
        self._page_enter_offset: float = 0.0
        self._gl_fx_rendered_frame: bool = False

    def _resolve_default_sub_page(self) -> str:
        keys = list(self.main_menu.campaigns_data.keys())
        if "Host Game" in keys:
            return "Host Game"
        return keys[0] if keys else "Host Game"

    def _get_current_shader_quality(self) -> str:
        gl = get_gl_renderer()
        if gl is not None and hasattr(gl, "shader_override"):
            return gl.shader_override
        if hasattr(self.settings_page, "shader_quality"):
            return self.settings_page.shader_quality
        return "Auto"

    def _on_shader_quality_changed(self, new_quality: str) -> None:
        gl = get_gl_renderer()
        if gl is not None and hasattr(gl, "set_shader_quality"):
            gl.set_shader_quality(new_quality, persist=False)

    def on_save_data_changed(self):
        self.main_menu.refresh_currencies()
        self.main_menu.refresh_squad_preview()
        self.loadout_page.invalidate_cache()
        self.profile_page.invalidate_cache()
        if hasattr(self.almanac_page, "invalidate_cache"):
            self.almanac_page.invalidate_cache()
        if hasattr(self.settings_page, "refresh_from_db"):
            self.settings_page.refresh_from_db()
        gl = get_gl_renderer()
        if gl is not None and hasattr(gl, "sync_shader_quality_from_db"):
            gl.sync_shader_quality_from_db()

    def on_enter(self, payload: Optional[Dict[str, Any]] = None):
        super().on_enter(payload)
        self._gl_fx_rendered_frame = False
        self.on_save_data_changed()
        if payload and "sub_page" in payload:
            self.switch_main_page(payload["sub_page"])
        if self.ctx.music_mgr:
            self.ctx.music_mgr.play_category("Lobby", shuffle=False, keep_if_already_in_category=True)
        self._page_enter_offset = 12.0
        TweenService.TweenValue(
            12.0,
            0.0,
            lambda v: setattr(self, "_page_enter_offset", v),
            TweenInfo.new(0.22, Enum.EasingStyle.Cubic, Enum.EasingDirection.Out),
            name="menu_enter_slide",
        )

    def switch_main_page(self, page_name: str):
        if page_name == "Shop":
            self.loadout_page.set_sub_mode("SHOP")
            page_name = "Loadout"
        if self.current_main_page == page_name:
            return
        self.current_main_page = page_name
        if page_name == "Lobby":
            if self.current_sub_page not in self.main_menu.campaigns_data:
                self.current_sub_page = self._resolve_default_sub_page()
            self.main_menu.refresh_currencies()
            self.main_menu.refresh_squad_preview()
        elif page_name == "Loadout":
            self.loadout_page.invalidate_cache()
        elif page_name == "Research":
            if hasattr(self.almanac_page, "invalidate_cache"):
                self.almanac_page.invalidate_cache()
        elif page_name == "Settings":
            if hasattr(self.settings_page, "refresh_from_db"):
                self.settings_page.refresh_from_db()
        self.main_menu.set_active_page(page_name)
        self._page_enter_offset = 14.0
        TweenService.TweenValue(
            14.0,
            0.0,
            lambda v: setattr(self, "_page_enter_offset", v),
            TweenInfo.new(0.18, Enum.EasingStyle.Cubic, Enum.EasingDirection.Out),
            name="menu_tab_slide",
        )

    def switch_sub_page(self, sub_page_name: str):
        if self.current_sub_page != sub_page_name:
            self.current_sub_page = sub_page_name
            self.main_menu.trigger_channel_transition()

    def _handle_select_sub_campaign(self, campaign_item: Dict[str, Any]):
        if self.on_deploy_campaign:
            self.on_deploy_campaign(campaign_item)

    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        if event.type == pygame.KEYDOWN and not self.profile_page.is_editing:
            if event.key == pygame.K_q:
                if self.ctx.sfx_mgr:
                    self.ctx.sfx_mgr.play("UIClick")
                self.switch_main_page(self.main_menu.cycle_page(-1))
                return True
            if event.key == pygame.K_e:
                if self.ctx.sfx_mgr:
                    self.ctx.sfx_mgr.play("UIClick")
                self.switch_main_page(self.main_menu.cycle_page(1))
                return True
            if event.key == pygame.K_ESCAPE and self.current_main_page != "Lobby":
                if not self._dispatch_subpage_event(event, bounds):
                    self.switch_main_page("Lobby")
                return True
        if self.main_menu.handle_chrome_event(event, bounds, on_nav_click=self.switch_main_page):
            return True
        return self._dispatch_subpage_event(event, bounds)

    def _dispatch_subpage_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        if self.current_main_page == "Lobby":
            return self.main_menu.handle_lobby_event(
                event,
                bounds,
                current_sub_page=self.current_sub_page,
                on_sub_page_change=self.switch_sub_page,
                on_select_sub_campaign=self._handle_select_sub_campaign,
                on_open_loadout=lambda u_key=None: (
                    self.loadout_page.select_operative(u_key) if u_key else None,
                    self.switch_main_page("Loadout"),
                ),
            )
        if self.current_main_page == "Loadout":
            return self.loadout_page.handle_event(event, bounds)
        if self.current_main_page == "Research":
            return self.almanac_page.handle_event(event, bounds)
        if self.current_main_page == "Profile":
            return self.profile_page.handle_event(event, bounds)
        if self.current_main_page == "Settings":
            return self.settings_page.handle_event(
                event,
                bounds,
                current_bgm_vol=self.ctx.music_mgr.volume,
                current_sfx_vol=self.ctx.sfx_mgr.volume,
                is_fullscreen=self.ctx.is_fullscreen(),
                on_toggle_fullscreen=self.ctx.set_fullscreen,
                on_music_volume_change=self.ctx.music_mgr.set_volume,
                on_sfx_volume_change=self.ctx.sfx_mgr.set_volume,
                on_close=lambda: self.switch_main_page("Lobby"),
                on_shader_quality_change=self._on_shader_quality_changed,
            )
        return False

    def update(self, dt: float, bounds: Tuple[int, int]):
        self._gl_fx_rendered_frame = False
        self.backdrop_fx.update(dt, bounds)

    def draw_backdrop_fx(self, surf: pygame.Surface, bounds: Tuple[int, int]):
        gl = get_gl_renderer()
        if gl is not None and self._gl_fx_rendered_frame:
            return
        base_intensity = 1.0 if self.current_main_page == "Lobby" else 0.35
        fx_scale = getattr(gl, "fx_intensity_scale", 1.0) if gl is not None else 1.0
        self.backdrop_fx.draw(surf, bounds, intensity=base_intensity * fx_scale)
        if gl is not None:
            self._gl_fx_rendered_frame = True

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], fps: int = 60):
        if get_gl_renderer() is None:
            bg = self.ctx.get_backdrop()
            if bg is not None:
                surf.blit(bg, (0, 0))
            else:
                surf.fill(self.ctx.get_bg_color())
        self.draw_backdrop_fx(surf, bounds)
        y_off = int(round(self._page_enter_offset))
        if self.current_main_page == "Lobby":
            self.main_menu.draw_lobby(surf, bounds, current_sub_page=self.current_sub_page, y_offset=y_off)
        elif self.current_main_page == "Loadout":
            self.loadout_page.draw(surf, bounds, y_offset=y_off)
        elif self.current_main_page == "Research":
            self.almanac_page.draw(surf, bounds, y_offset=y_off)
        elif self.current_main_page == "Profile":
            self.profile_page.draw(surf, bounds, y_offset=y_off)
        elif self.current_main_page == "Settings":
            self.settings_page.draw(
                surf,
                bounds,
                current_bgm_vol=self.ctx.music_mgr.volume,
                current_sfx_vol=self.ctx.sfx_mgr.volume,
                is_fullscreen=self.ctx.is_fullscreen(),
                y_offset=y_off,
                current_shader_quality=self._get_current_shader_quality(),
            )
        self.main_menu.draw_chrome(surf, bounds, fps=fps)


class GameplayPageGroup(BaseRendererGroup):
    group_id = "gameplay"

    def __init__(self, ctx: AppContext, world_renderer: BaseRendererGroup, ingame_renderer: BaseRendererGroup):
        super().__init__(ctx)
        self.world_renderer = world_renderer
        self.ingame_renderer = ingame_renderer

    def on_enter(self, payload: Optional[Dict[str, Any]] = None):
        super().on_enter(payload)
        self.world_renderer.on_enter(payload)
        self.ingame_renderer.on_enter(payload)

    def on_exit(self):
        self.ingame_renderer.on_exit()
        self.world_renderer.on_exit()
        super().on_exit()

    def on_resize(self, bounds: Tuple[int, int]):
        self.world_renderer.on_resize(bounds)
        self.ingame_renderer.on_resize(bounds)

    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        if self.ingame_renderer.handle_event(event, bounds):
            return True
        return self.world_renderer.handle_event(event, bounds)

    def update(self, dt: float, bounds: Tuple[int, int]):
        self.world_renderer.update(dt, bounds)
        self.ingame_renderer.update(dt, bounds)

    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int], fps: int = 60):
        self.world_renderer.draw(surf, bounds, fps=fps)
        self.ingame_renderer.draw(surf, bounds, fps=fps)