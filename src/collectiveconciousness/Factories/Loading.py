import math
import random
import pygame
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple, Any
from ..MathUtils import SafeDelta, Saturate
from .UIFactory import (
    PALETTE,
    RenderCache,
    TweenEngine,
    draw_diamond_pip,
    gl_draw_diamond_pip,
    draw_corner_brackets,
    get_gl_renderer,
)

MAX_INTRO_DURATION: float = 6.0
DEFAULT_INTRO_DURATION: float = 5.2


def _ease_out_cubic(t: float) -> float:
    t = Saturate(t)
    return 1.0 - ((1.0 - t) ** 3)


def _ease_in_out_cubic(t: float) -> float:
    t = Saturate(t)
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def _ease_out_back(t: float) -> float:
    t = Saturate(t)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


@dataclass
class LoadingTask:
    """Satu unit pekerjaan preload/loading yang dieksekusi bertahap."""
    label: str
    fn: Callable[[], Any]
    weight: float = 1.0


class LoadingModule:
    """
    LoadingModules terpusat untuk keseluruhan game (GPU-accelerated via ModernGL):
    - Menjalankan antrean Preload / Scene Loading dengan progress telemetry.
    - Menjalankan animasi Intro 'Ace of Diamonds' (maks. 6 detik) sebelum Main Menu tampil.
    """

    def __init__(
        self,
        tweens: Optional[TweenEngine] = None,
        sfx_mgr=None,
        intro_duration: float = DEFAULT_INTRO_DURATION,
    ):
        self.tweens = tweens
        self.sfx_mgr = sfx_mgr
        self.intro_duration: float = max(2.0, min(MAX_INTRO_DURATION, float(intro_duration)))

        self.state: str = "IDLE"
        self._tasks: List[LoadingTask] = []
        self._task_index: int = 0
        self._total_weight: float = 1.0
        self._completed_weight: float = 0.0
        self._display_progress: float = 0.0
        self._current_label: str = "INITIALIZING SYSTEM..."
        self._header_title: str = "COLLECTIVE CONSCIOUSNESS"

        self._play_intro_after_preload: bool = False
        self._on_complete: Optional[Callable[[], None]] = None
        self._on_intro_start: Optional[Callable[[], None]] = None

        self._intro_elapsed: float = 0.0
        self._skipping: bool = False
        self._card_cache: Dict[Tuple[int, int], pygame.Surface] = {}
        self._embers: List[Dict[str, float]] = self._init_embers(34)

    @staticmethod
    def _init_embers(count: int) -> List[Dict[str, float]]:
        rng = random.Random(4207)
        embers: List[Dict[str, float]] = []
        for _ in range(count):
            embers.append({
                "x": rng.uniform(0.08, 0.92),
                "y": rng.uniform(0.05, 1.05),
                "speed": rng.uniform(0.035, 0.095),
                "drift": rng.uniform(0.008, 0.025),
                "phase": rng.uniform(0.0, math.tau),
                "size": rng.uniform(2.5, 5.5),
                "is_red": 1.0 if rng.random() < 0.45 else 0.0,
            })
        return embers

    @property
    def is_active(self) -> bool:
        return self.state != "IDLE"

    @property
    def is_intro_active(self) -> bool:
        return self.state == "INTRO"

    @property
    def is_intro_fading_out(self) -> bool:
        if self.state != "INTRO":
            return False
        fade_start = max(0.0, self.intro_duration - 0.85)
        return self._intro_elapsed >= fade_start

    @property
    def progress(self) -> float:
        if self._total_weight <= 0.0:
            return 1.0
        return max(0.0, min(1.0, self._completed_weight / self._total_weight))

    # ==========================================================================
    # PUBLIC API: BOOT PRELOAD + INTRO & SCENE LOADING
    # ==========================================================================
    def start_boot_sequence(
        self,
        tasks: List[LoadingTask],
        on_complete: Optional[Callable[[], None]] = None,
        on_intro_start: Optional[Callable[[], None]] = None,
    ):
        self._setup_tasks(
            tasks=tasks,
            header_title="COLLECTIVE CONSCIOUSNESS // SYSTEM BOOT",
            play_intro=True,
            on_complete=on_complete,
            on_intro_start=on_intro_start,
        )

    def start_loading(
        self,
        tasks: List[LoadingTask],
        header_title: str = "LOADING TACTICAL SECTOR",
        on_complete: Optional[Callable[[], None]] = None,
    ):
        self._setup_tasks(
            tasks=tasks,
            header_title=header_title,
            play_intro=False,
            on_complete=on_complete,
            on_intro_start=None,
        )

    def start_intro_only(self, on_complete: Optional[Callable[[], None]] = None):
        self._tasks = []
        self._on_complete = on_complete
        self._begin_intro()

    def _setup_tasks(
        self,
        tasks: List[LoadingTask],
        header_title: str,
        play_intro: bool,
        on_complete: Optional[Callable[[], None]],
        on_intro_start: Optional[Callable[[], None]],
    ):
        self._tasks = list(tasks)
        self._task_index = 0
        self._total_weight = sum(max(0.1, t.weight) for t in self._tasks) or 1.0
        self._completed_weight = 0.0
        self._display_progress = 0.0
        self._header_title = header_title.upper()
        self._play_intro_after_preload = play_intro
        self._on_complete = on_complete
        self._on_intro_start = on_intro_start
        self._current_label = self._tasks[0].label.upper() if self._tasks else "READY"

        if not self._tasks:
            if play_intro:
                self._begin_intro()
            else:
                self._finish_all()
        else:
            self.state = "PRELOAD" if play_intro else "SCENE_LOAD"

    def _begin_intro(self):
        self.state = "INTRO"
        self._intro_elapsed = 0.0
        self._skipping = False
        if self._on_intro_start:
            try:
                self._on_intro_start()
            except Exception:
                pass

    def skip_intro(self):
        if self.state != "INTRO" or self._skipping:
            return
        self._skipping = True
        fade_start = max(0.0, self.intro_duration - 0.55)
        if self._intro_elapsed < fade_start:
            self._intro_elapsed = fade_start

    def _finish_all(self):
        self.state = "IDLE"
        cb = self._on_complete
        self._on_complete = None
        if cb:
            cb()

    # ==========================================================================
    # UPDATE LOOP
    # ==========================================================================
    def update(self, dt: float):
        if self.state == "IDLE":
            return

        safe_dt = SafeDelta(dt, Minimum=0.001)

        for emb in self._embers:
            emb["y"] -= emb["speed"] * safe_dt
            if emb["y"] < -0.05:
                emb["y"] = 1.05

        if self.state in ("PRELOAD", "SCENE_LOAD"):
            target_p = self.progress
            self._display_progress += (target_p - self._display_progress) * min(1.0, safe_dt * 14.0)

            if self._task_index < len(self._tasks):
                task = self._tasks[self._task_index]
                self._current_label = task.label.upper()
                try:
                    task.fn()
                except Exception as exc:
                    print(f"[LoadingModule] Task warning ({task.label}): {exc}")
                self._completed_weight += max(0.1, task.weight)
                self._task_index += 1
            else:
                self._display_progress = 1.0
                if self._play_intro_after_preload:
                    self._begin_intro()
                else:
                    self._finish_all()
            return

        if self.state == "INTRO":
            self._intro_elapsed += safe_dt
            if self._intro_elapsed >= self.intro_duration:
                self._finish_all()

    # ==========================================================================
    # ACE OF DIAMONDS CARD BUILDER (CACHED SEKALI -> DI-UPLOAD KE GPU)
    # ==========================================================================
    def _get_ace_of_diamonds_card(self, w: int, h: int) -> pygame.Surface:
        w, h = max(120, int(w)), max(180, int(h))
        key = (w, h)
        cached = self._card_cache.get(key)
        if cached is not None:
            return cached

        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        radius = max(10, int(w * 0.065))

        gold_bright = (242, 206, 104)
        gold_mid = PALETTE.get("accent_gold", (212, 175, 55))
        gold_border = PALETTE.get("border_gold", (184, 146, 58))
        crimson_bright = (224, 52, 68)
        crimson_deep = (138, 22, 36)
        obsidian_card = (13, 17, 24, 252)
        obsidian_inner = (18, 23, 33, 245)

        pygame.draw.rect(surf, obsidian_card, (0, 0, w, h), border_radius=radius)
        pygame.draw.rect(surf, gold_border, (0, 0, w, h), width=2, border_radius=radius)

        inset1 = 7
        r1 = pygame.Rect(inset1, inset1, w - inset1 * 2, h - inset1 * 2)
        pygame.draw.rect(surf, gold_bright, r1, width=1, border_radius=max(6, radius - 3))

        inset2 = 13
        r2 = pygame.Rect(inset2, inset2, w - inset2 * 2, h - inset2 * 2)
        pygame.draw.rect(surf, obsidian_inner, r2, border_radius=max(4, radius - 5))
        pygame.draw.rect(surf, (212, 175, 55, 95), r2, width=1, border_radius=max(4, radius - 5))

        lattice = pygame.Surface(r2.size, pygame.SRCALPHA)
        step = max(22, w // 8)
        lw, lh = r2.size
        for off in range(-lh, lw + lh, step):
            pygame.draw.line(lattice, (212, 175, 55, 20), (off, 0), (off + lh, lh), 1)
            pygame.draw.line(lattice, (212, 175, 55, 20), (off, lh), (off + lh, 0), 1)
        surf.blit(lattice, r2.topleft)

        cx, cy = w // 2, h // 2
        ring_r = int(min(w, h) * 0.31)
        pygame.draw.circle(surf, (212, 175, 55, 55), (cx, cy), ring_r, 1)
        pygame.draw.circle(surf, (212, 175, 55, 32), (cx, cy), int(ring_r * 0.78), 1)

        pygame.draw.line(surf, (212, 175, 55, 65), (cx, r2.top + 14), (cx, r2.bottom - 14), 1)
        pygame.draw.line(surf, (212, 175, 55, 65), (r2.left + 14, cy), (r2.right - 14, cy), 1)

        rank_size = max(20, int(w * 0.13))
        idx_x = r2.left + int(w * 0.085)
        idx_y = r2.top + int(h * 0.035)
        ace_top = RenderCache.text("A", size=rank_size, color=gold_bright, bold=True)
        surf.blit(ace_top, (idx_x - ace_top.get_width() // 2, idx_y))
        pip_r = max(7, int(w * 0.036))
        self._draw_faceted_diamond(
            surf,
            idx_x,
            idx_y + ace_top.get_height() + pip_r + 2,
            rx=int(pip_r * 0.85),
            ry=pip_r,
            fill_main=crimson_bright,
            fill_dark=crimson_deep,
            border=gold_bright,
        )

        bot_x = r2.right - int(w * 0.085)
        bot_y = r2.bottom - int(h * 0.035)
        ace_bot = pygame.transform.rotate(ace_top, 180)
        surf.blit(ace_bot, (bot_x - ace_bot.get_width() // 2, bot_y - ace_bot.get_height()))
        self._draw_faceted_diamond(
            surf,
            bot_x,
            bot_y - ace_bot.get_height() - pip_r - 2,
            rx=int(pip_r * 0.85),
            ry=pip_r,
            fill_main=crimson_bright,
            fill_dark=crimson_deep,
            border=gold_bright,
        )

        ace_rx = int(w * 0.22)
        ace_ry = int(h * 0.21)

        halo_pts = [
            (cx, cy - ace_ry - 12),
            (cx + ace_rx + 12, cy),
            (cx, cy + ace_ry + 12),
            (cx - ace_rx - 12, cy),
        ]
        pygame.draw.polygon(surf, (212, 175, 55, 80), halo_pts, width=1)

        self._draw_faceted_diamond(
            surf,
            cx,
            cy,
            rx=ace_rx,
            ry=ace_ry,
            fill_main=crimson_bright,
            fill_dark=crimson_deep,
            border=gold_bright,
            border_w=2,
        )

        draw_corner_brackets(surf, r2.inflate(-8, -8), gold_mid, length=max(10, int(w * 0.06)), thickness=2)

        self._card_cache[key] = surf
        return surf

    @staticmethod
    def _draw_faceted_diamond(
        surf: pygame.Surface,
        cx: int,
        cy: int,
        rx: int,
        ry: int,
        fill_main: Tuple[int, int, int],
        fill_dark: Tuple[int, int, int],
        border: Tuple[int, int, int],
        border_w: int = 1,
    ):
        top = (cx, cy - ry)
        right = (cx + rx, cy)
        bottom = (cx, cy + ry)
        left = (cx - rx, cy)
        center = (cx, cy)

        light_facet = (
            min(255, fill_main[0] + 28),
            min(255, fill_main[1] + 28),
            min(255, fill_main[2] + 28),
        )
        mid_dark = (
            max(0, (fill_main[0] + fill_dark[0]) // 2),
            max(0, (fill_main[1] + fill_dark[1]) // 2),
            max(0, (fill_main[2] + fill_dark[2]) // 2),
        )

        pygame.draw.polygon(surf, light_facet, [top, center, left])
        pygame.draw.polygon(surf, fill_main, [top, right, center])
        pygame.draw.polygon(surf, mid_dark, [left, center, bottom])
        pygame.draw.polygon(surf, fill_dark, [center, right, bottom])

        pygame.draw.line(surf, (255, 230, 175, 110), top, bottom, 1)
        pygame.draw.line(surf, (255, 230, 175, 85), left, right, 1)
        pygame.draw.polygon(surf, border, [top, right, bottom, left], width=border_w)

    # ==========================================================================
    # RENDERERS: PRELOAD & ACE OF DIAMONDS INTRO
    # ==========================================================================
    def draw(self, surf: pygame.Surface, bounds: Tuple[int, int]):
        if self.state == "IDLE":
            return
        if self.state in ("PRELOAD", "SCENE_LOAD"):
            self._draw_preload_screen(surf, bounds)
        elif self.state == "INTRO":
            self._draw_ace_intro(surf, bounds)

    def _draw_preload_screen(self, surf: pygame.Surface, bounds: Tuple[int, int]):
        sw, sh = bounds
        gl = get_gl_renderer()
        cx, cy = sw // 2, sh // 2
        gold = PALETTE.get("accent_gold", (212, 175, 55))
        crimson = PALETTE.get("accent_red", (210, 56, 72))
        pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() * 0.006)
        emb_y = cy - 52

        bar_w = min(520, max(280, int(sw * 0.36)))
        bar_h = 8
        bar_rect = pygame.Rect(cx - bar_w // 2, cy + 16, bar_w, bar_h)
        fill_w = int(round((bar_w - 2) * max(0.0, min(1.0, self._display_progress))))
        pct = int(round(self._display_progress * 100))
        sub_txt = f"{self._current_label}  //  {pct:03d}%"

        if gl is not None:
            RenderCache.gl_box(0, 0, sw, sh, (9, 12, 17, 255), radius=0)
            vig_tex = gl.surface_to_texture(RenderCache.vignette(sw, sh, darkness=210), cache_key=("vignette", sw, sh, 210))
            gl.draw_texture(vig_tex, 0, 0, sw, sh)

            gl_draw_diamond_pip(cx, emb_y, radius=18.0 + 4.0 * pulse, fill=(212, 175, 55, 24), border=(212, 175, 55, int(65 + 55 * pulse)))
            gl_draw_diamond_pip(cx, emb_y, radius=14.0, fill=crimson, border=gold, active=True)

            title_s = RenderCache.text(self._header_title, size=14, color=gold, bold=True, max_width=sw - 80)
            RenderCache.gl_text(self._header_title, cx - title_s.get_width() * 0.5, cy - 16, size=14, color=gold, bold=True, max_width=sw - 80)

            RenderCache.gl_box(bar_rect.x, bar_rect.y, bar_w, bar_h, (18, 23, 32, 240), border=PALETTE.get("border_subtle", (52, 62, 78)), border_w=1, radius=2)
            if fill_w > 0:
                RenderCache.gl_box(bar_rect.x + 1, bar_rect.y + 1, fill_w, bar_h - 2, gold, radius=2)

            sub_s = RenderCache.text(sub_txt, size=10, color=PALETTE.get("text_secondary", (175, 185, 200)), bold=True, max_width=bar_w + 80)
            RenderCache.gl_text(sub_txt, cx - sub_s.get_width() * 0.5, bar_rect.bottom + 12, size=10, color=PALETTE.get("text_secondary", (175, 185, 200)), bold=True, max_width=bar_w + 80)
            return

        # Fallback CPU Surface
        surf.fill((9, 12, 17))
        surf.blit(RenderCache.vignette(sw, sh, darkness=210), (0, 0))
        pygame.draw.circle(surf, (212, 175, 55, int(45 + 45 * pulse)), (cx, emb_y), int(24 + 5 * pulse), 1)
        self._draw_faceted_diamond(surf, cx, emb_y, rx=13, ry=17, fill_main=crimson, fill_dark=(130, 22, 34), border=gold, border_w=1)

        title_s = RenderCache.text(self._header_title, size=14, color=gold, bold=True, max_width=sw - 80)
        surf.blit(title_s, (cx - title_s.get_width() // 2, cy - 16))
        surf.blit(RenderCache.box(bar_w, bar_h, (18, 23, 32, 240), border=PALETTE.get("border_subtle", (52, 62, 78)), border_w=1, radius=2), bar_rect.topleft)
        if fill_w > 0:
            pygame.draw.rect(surf, gold, (bar_rect.x + 1, bar_rect.y + 1, fill_w, bar_h - 2), border_radius=2)

        sub_s = RenderCache.text(sub_txt, size=10, color=PALETTE.get("text_secondary", (175, 185, 200)), bold=True, max_width=bar_w + 80)
        surf.blit(sub_s, (cx - sub_s.get_width() // 2, bar_rect.bottom + 12))

    def _draw_ace_intro(self, surf: pygame.Surface, bounds: Tuple[int, int]):
        sw, sh = bounds
        t = self._intro_elapsed
        dur = self.intro_duration

        fade_out_dur = 0.85
        fade_start = max(0.0, dur - fade_out_dur)
        if t >= fade_start:
            fade_u = min(1.0, (t - fade_start) / fade_out_dur)
            master_alpha = int(round(255 * (1.0 - _ease_in_out_cubic(fade_u))))
        else:
            master_alpha = 255

        if master_alpha <= 2:
            return

        gl = get_gl_renderer()
        if gl is not None:
            self._draw_ace_intro_gl(gl, sw, sh, t, master_alpha / 255.0)
            return

        # Fallback CPU Surface
        canvas = pygame.Surface((sw, sh), pygame.SRCALPHA) if master_alpha < 255 else surf
        canvas.fill((8, 10, 15, 255))
        cx, cy = sw // 2, sh // 2

        glow_intensity = _ease_out_cubic(min(1.0, t / 1.4))
        glow_r = int(min(sw, sh) * (0.28 + 0.14 * glow_intensity))
        if glow_r > 20:
            glow_surf = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
            for step in range(6, 0, -1):
                frac = step / 6.0
                r_cur = int(glow_r * frac)
                a_cur = int(24 * (1.0 - frac * 0.7) * glow_intensity)
                pygame.draw.circle(glow_surf, (212, 175, 55, a_cur), (glow_r, glow_r), r_cur)
            canvas.blit(glow_surf, (cx - glow_r, cy - glow_r - 20))

        for emb in self._embers:
            ex = int((emb["x"] + math.sin(t * 1.4 + emb["phase"]) * emb["drift"]) * sw)
            ey = int(emb["y"] * sh)
            er = max(2, int(emb["size"]))
            e_col = (224, 58, 76, 115) if emb["is_red"] > 0.5 else (235, 198, 92, 115)
            draw_diamond_pip(canvas, ex, ey, radius=er, fill=e_col, border=e_col)

        ast_alpha = int(65 * _ease_out_cubic(min(1.0, t / 1.1)))
        if ast_alpha > 4:
            ast_r1 = int(min(sw, sh) * 0.34)
            ast_r2 = int(min(sw, sh) * 0.25)
            pygame.draw.circle(canvas, (212, 175, 55, ast_alpha), (cx, cy - 26), ast_r1, 1)
            pygame.draw.circle(canvas, (212, 175, 55, ast_alpha // 2), (cx, cy - 26), ast_r2, 1)
            for k in range(12):
                ang = t * 0.25 + (k * math.tau / 12.0)
                tx1 = cx + int(math.cos(ang) * (ast_r1 - 6))
                ty1 = (cy - 26) + int(math.sin(ang) * (ast_r1 - 6))
                tx2 = cx + int(math.cos(ang) * (ast_r1 + 6))
                ty2 = (cy - 26) + int(math.sin(ang) * (ast_r1 + 6))
                pygame.draw.line(canvas, (212, 175, 55, ast_alpha), (tx1, ty1), (tx2, ty2), 1)

        if t < 1.05:
            spark_u = min(1.0, t / 0.85)
            wave_r = int(12 + 130 * _ease_out_cubic(spark_u))
            wave_a = int(180 * (1.0 - spark_u))
            if wave_a > 4:
                pygame.draw.circle(canvas, (238, 198, 86, wave_a), (cx, cy), wave_r, 2)
                pygame.draw.circle(canvas, (224, 52, 68, wave_a), (cx, cy), max(4, int(wave_r * 0.65)), 1)

        if t >= 0.65:
            card_enter_u = _ease_out_back(min(1.0, (t - 0.65) / 1.15))
            flip_u = min(1.0, (t - 0.65) / 0.90)
            flip_cos = abs(math.cos((1.0 - flip_u) * (math.pi * 0.48)))
            scale_x = max(0.06, flip_cos) * min(1.0, 0.35 + 0.65 * card_enter_u)
            scale_y = min(1.05, 0.35 + 0.65 * card_enter_u)

            lift_u = _ease_in_out_cubic(min(1.0, max(0.0, (t - 2.05) / 0.85)))
            target_h = int(min(sh * 0.44, 370))
            target_w = int(round(target_h * 0.68))

            card_surf = self._get_ace_of_diamonds_card(target_w, target_h)
            cur_w = max(4, int(round(target_w * scale_x)))
            cur_h = max(6, int(round(target_h * scale_y)))

            card_cy = cy - int(round(58.0 * lift_u)) + int(round(math.sin(t * 2.2) * 3.0))
            card_cx = cx

            sh_w, sh_h = cur_w + 18, cur_h + 18
            shadow_s = RenderCache.box(sh_w, sh_h, (3, 4, 8, 175), radius=14)
            canvas.blit(shadow_s, (card_cx - sh_w // 2, card_cy - sh_h // 2 + 8))

            scaled_card = (
                card_surf
                if (cur_w == target_w and cur_h == target_h)
                else pygame.transform.smoothscale(card_surf, (cur_w, cur_h))
            )
            draw_x = card_cx - cur_w // 2
            draw_y = card_cy - cur_h // 2
            canvas.blit(scaled_card, (draw_x, draw_y))

            if 1.60 <= t <= 2.65 and cur_w > 24:
                sheen_u = (t - 1.60) / 1.05
                sheen_a = int(95 * math.sin(sheen_u * math.pi))
                if sheen_a > 4:
                    sheen_w = max(12, cur_w // 4)
                    sheen_x = draw_x + int((cur_w - sheen_w) * sheen_u)
                    sheen_s = pygame.Surface((sheen_w, cur_h - 12), pygame.SRCALPHA)
                    sheen_s.fill((255, 232, 165, sheen_a))
                    canvas.blit(sheen_s, (sheen_x, draw_y + 6))

            if t >= 2.25:
                txt_u = _ease_out_cubic(min(1.0, (t - 2.25) / 0.85))
                txt_y_base = card_cy + cur_h // 2 + 26 - int(round((1.0 - txt_u) * 14.0))

                gold = PALETTE.get("accent_gold", (212, 175, 55))
                crimson = PALETTE.get("accent_red", (218, 56, 72))
                white = PALETTE.get("text_primary", (242, 245, 250))

                sub_s = RenderCache.text("ACE OF DIAMONDS", size=13, color=gold, bold=True)
                sub_x = cx - sub_s.get_width() // 2
                canvas.blit(sub_s, (sub_x, txt_y_base))

                pip_cy = txt_y_base + sub_s.get_height() // 2
                draw_diamond_pip(canvas, sub_x - 14, pip_cy, radius=5, fill=crimson, border=gold)
                draw_diamond_pip(canvas, sub_x + sub_s.get_width() + 14, pip_cy, radius=5, fill=crimson, border=gold)

                line_half = int(round(min(260, sw * 0.24) * txt_u))
                line_y = txt_y_base + sub_s.get_height() + 10
                if line_half > 4:
                    pygame.draw.line(canvas, gold, (cx - line_half, line_y), (cx + line_half, line_y), 1)
                    draw_diamond_pip(canvas, cx, line_y, radius=4, fill=gold, border=gold)

                title_u = _ease_out_cubic(min(1.0, max(0.0, (t - 2.48) / 0.85)))
                if title_u > 0.02:
                    title_s = RenderCache.text(
                        "COLLECTIVE CONSCIOUSNESS",
                        size=24,
                        color=white,
                        bold=True,
                        max_width=sw - 64,
                    )
                    title_s.set_alpha(int(255 * title_u))
                    canvas.blit(title_s, (cx - title_s.get_width() // 2, line_y + 12))

        if t >= 0.9:
            hint_a = int(130 * min(1.0, (t - 0.9) / 0.6))
            hint_s = RenderCache.text(
                "CLICK OR PRESS ANY KEY TO SKIP",
                size=9,
                color=PALETTE.get("text_muted", (130, 140, 155)),
                bold=True,
            )
            hint_s.set_alpha(hint_a)
            canvas.blit(hint_s, (cx - hint_s.get_width() // 2, sh - 28))

        canvas.blit(RenderCache.vignette(sw, sh, darkness=165), (0, 0))

        if canvas is not surf:
            canvas.set_alpha(master_alpha)
            surf.blit(canvas, (0, 0))

    def _draw_ace_intro_gl(self, gl, sw: int, sh: int, t: float, am: float):
        """Jalur GPU ModernGL: nol CPU smoothscale dan nol alokasi Surface per frame."""
        RenderCache.gl_box(0, 0, sw, sh, (8, 10, 15, 255), radius=0, alpha_mult=am)
        cx, cy = sw * 0.5, sh * 0.5

        # 1. Soft Radial Glow (via GPU rounded boxes bertingkat)
        glow_intensity = _ease_out_cubic(min(1.0, t / 1.4))
        glow_r = min(sw, sh) * (0.28 + 0.14 * glow_intensity)
        if glow_r > 20.0:
            for step in range(5, 0, -1):
                frac = step / 5.0
                r_cur = glow_r * frac
                a_cur = int(22 * (1.0 - frac * 0.7) * glow_intensity)
                if a_cur > 0:
                    RenderCache.gl_box(
                        cx - r_cur,
                        (cy - 20.0) - r_cur,
                        r_cur * 2.0,
                        r_cur * 2.0,
                        (212, 175, 55, a_cur),
                        radius=r_cur,
                        alpha_mult=am,
                    )

        # 2. Partikel Embers Berlian Melayang
        for emb in self._embers:
            ex = (emb["x"] + math.sin(t * 1.4 + emb["phase"]) * emb["drift"]) * sw
            ey = emb["y"] * sh
            er = max(2.0, emb["size"])
            e_col = (224, 58, 76, 115) if emb["is_red"] > 0.5 else (235, 198, 92, 115)
            gl_draw_diamond_pip(ex, ey, radius=er, fill=e_col, border=e_col, alpha_mult=am)

        # 3. Cincin Astrolabe Latar Belakang
        ast_alpha = int(65 * _ease_out_cubic(min(1.0, t / 1.1)))
        if ast_alpha > 4:
            ast_r1 = min(sw, sh) * 0.34
            ast_r2 = min(sw, sh) * 0.25
            segs = 48
            for s_i in range(segs):
                a0 = (s_i / segs) * math.tau
                a1 = ((s_i + 1) / segs) * math.tau
                gl.draw_line(
                    (cx + math.cos(a0) * ast_r1, (cy - 26.0) + math.sin(a0) * ast_r1),
                    (cx + math.cos(a1) * ast_r1, (cy - 26.0) + math.sin(a1) * ast_r1),
                    (212, 175, 55, ast_alpha),
                    1.0,
                    alpha_mult=am,
                )
                gl.draw_line(
                    (cx + math.cos(a0) * ast_r2, (cy - 26.0) + math.sin(a0) * ast_r2),
                    (cx + math.cos(a1) * ast_r2, (cy - 26.0) + math.sin(a1) * ast_r2),
                    (212, 175, 55, ast_alpha // 2),
                    1.0,
                    alpha_mult=am,
                )
            for k in range(12):
                ang = t * 0.25 + (k * math.tau / 12.0)
                gl.draw_line(
                    (cx + math.cos(ang) * (ast_r1 - 6.0), (cy - 26.0) + math.sin(ang) * (ast_r1 - 6.0)),
                    (cx + math.cos(ang) * (ast_r1 + 6.0), (cy - 26.0) + math.sin(ang) * (ast_r1 + 6.0)),
                    (212, 175, 55, ast_alpha),
                    1.0,
                    alpha_mult=am,
                )

        # 4. Ignition Diamond Spark
        if t < 1.05:
            spark_u = min(1.0, t / 0.85)
            wave_r = 12.0 + 130.0 * _ease_out_cubic(spark_u)
            wave_a = int(180 * (1.0 - spark_u))
            if wave_a > 4:
                gl_draw_diamond_pip(cx, cy, radius=wave_r, fill=(0, 0, 0, 0), border=(238, 198, 86, wave_a), alpha_mult=am)
                gl_draw_diamond_pip(cx, cy, radius=max(4.0, wave_r * 0.65), fill=(0, 0, 0, 0), border=(224, 52, 68, wave_a), alpha_mult=am)

        # 5. Kartu Ace of Diamonds (Hardware Scaled di GPU tanpa CPU smoothscale)
        if t >= 0.65:
            card_enter_u = _ease_out_back(min(1.0, (t - 0.65) / 1.15))
            flip_u = min(1.0, (t - 0.65) / 0.90)
            flip_cos = abs(math.cos((1.0 - flip_u) * (math.pi * 0.48)))
            scale_x = max(0.06, flip_cos) * min(1.0, 0.35 + 0.65 * card_enter_u)
            scale_y = min(1.05, 0.35 + 0.65 * card_enter_u)

            lift_u = _ease_in_out_cubic(min(1.0, max(0.0, (t - 2.05) / 0.85)))
            target_h = int(min(sh * 0.44, 370))
            target_w = int(round(target_h * 0.68))

            card_surf = self._get_ace_of_diamonds_card(target_w, target_h)
            card_tex = gl.surface_to_texture(card_surf, cache_key=("ace_card_tex", target_w, target_h))

            cur_w = max(4.0, target_w * scale_x)
            cur_h = max(6.0, target_h * scale_y)
            card_cy = cy - (58.0 * lift_u) + (math.sin(t * 2.2) * 3.0)
            card_cx = cx

            sh_w, sh_h = cur_w + 18.0, cur_h + 18.0
            RenderCache.gl_box(card_cx - sh_w * 0.5, card_cy - sh_h * 0.5 + 8.0, sh_w, sh_h, (3, 4, 8, 175), radius=14.0, alpha_mult=am)

            draw_x = card_cx - cur_w * 0.5
            draw_y = card_cy - cur_h * 0.5
            gl.draw_texture(card_tex, draw_x, draw_y, cur_w, cur_h, alpha_mult=am)

            if 1.60 <= t <= 2.65 and cur_w > 24.0:
                sheen_u = (t - 1.60) / 1.05
                sheen_a = int(95 * math.sin(sheen_u * math.pi))
                if sheen_a > 4:
                    sheen_w = max(12.0, cur_w * 0.25)
                    sheen_x = draw_x + (cur_w - sheen_w) * sheen_u
                    RenderCache.gl_box(sheen_x, draw_y + 6.0, sheen_w, cur_h - 12.0, (255, 232, 165, sheen_a), radius=4.0, alpha_mult=am)

            if t >= 2.25:
                txt_u = _ease_out_cubic(min(1.0, (t - 2.25) / 0.85))
                txt_y_base = card_cy + cur_h * 0.5 + 26.0 - ((1.0 - txt_u) * 14.0)

                gold = PALETTE.get("accent_gold", (212, 175, 55))
                crimson = PALETTE.get("accent_red", (218, 56, 72))
                white = PALETTE.get("text_primary", (242, 245, 250))

                sub_s = RenderCache.text("ACE OF DIAMONDS", size=13, color=gold, bold=True)
                sub_x = cx - sub_s.get_width() * 0.5
                RenderCache.gl_text("ACE OF DIAMONDS", sub_x, txt_y_base, size=13, color=gold, bold=True, alpha_mult=am * txt_u)

                pip_cy = txt_y_base + sub_s.get_height() * 0.5
                gl_draw_diamond_pip(sub_x - 14.0, pip_cy, radius=5.0, fill=crimson, border=gold, alpha_mult=am * txt_u)
                gl_draw_diamond_pip(sub_x + sub_s.get_width() + 14.0, pip_cy, radius=5.0, fill=crimson, border=gold, alpha_mult=am * txt_u)

                line_half = min(260.0, sw * 0.24) * txt_u
                line_y = txt_y_base + sub_s.get_height() + 10.0
                if line_half > 4.0:
                    gl.draw_line((cx - line_half, line_y), (cx + line_half, line_y), gold, 1.0, alpha_mult=am * txt_u)
                    gl_draw_diamond_pip(cx, line_y, radius=4.0, fill=gold, border=gold, alpha_mult=am * txt_u)

                title_u = _ease_out_cubic(min(1.0, max(0.0, (t - 2.48) / 0.85)))
                if title_u > 0.02:
                    title_s = RenderCache.text("COLLECTIVE CONSCIOUSNESS", size=24, color=white, bold=True, max_width=sw - 64)
                    RenderCache.gl_text(
                        "COLLECTIVE CONSCIOUSNESS",
                        cx - title_s.get_width() * 0.5,
                        line_y + 12.0,
                        size=24,
                        color=white,
                        bold=True,
                        max_width=sw - 64,
                        alpha_mult=am * title_u,
                    )

        if t >= 0.9:
            hint_u = min(1.0, (t - 0.9) / 0.6) * (130.0 / 255.0)
            hint_s = RenderCache.text("CLICK OR PRESS ANY KEY TO SKIP", size=9, color=PALETTE.get("text_muted", (130, 140, 155)), bold=True)
            RenderCache.gl_text(
                "CLICK OR PRESS ANY KEY TO SKIP",
                cx - hint_s.get_width() * 0.5,
                sh - 28.0,
                size=9,
                color=PALETTE.get("text_muted", (130, 140, 155)),
                bold=True,
                alpha_mult=am * hint_u,
            )

        vig_tex = gl.surface_to_texture(RenderCache.vignette(sw, sh, darkness=165), cache_key=("vignette", sw, sh, 165))
        gl.draw_texture(vig_tex, 0, 0, sw, sh, alpha_mult=am)

    # ==========================================================================
    # EVENT HANDLER (SKIP INTRO)
    # ==========================================================================
    def handle_event(self, event: pygame.event.Event, bounds: Tuple[int, int]) -> bool:
        if self.state == "IDLE":
            return False

        if self.state == "INTRO":
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.skip_intro()
                return True
            if event.type == pygame.KEYDOWN and event.key in (
                pygame.K_SPACE,
                pygame.K_RETURN,
                pygame.K_ESCAPE,
            ):
                self.skip_intro()
                return True

        return True


LoadingFactory = LoadingModule
LoadingModules = LoadingModule

__all__ = [
    "MAX_INTRO_DURATION",
    "DEFAULT_INTRO_DURATION",
    "LoadingTask",
    "LoadingModule",
    "LoadingFactory",
    "LoadingModules",
]