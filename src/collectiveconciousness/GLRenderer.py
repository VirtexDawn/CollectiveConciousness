from __future__ import annotations
import math
import struct
import sys
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple
import moderngl
import numpy as np
import pygame

try:
    from ..Database.Database import read_db, write_db
except Exception:
    try:
        from Database.Database import read_db, write_db
    except Exception:
        def read_db(*_args, **_kwargs):
            return None

        def write_db(*_args, **_kwargs):
            return None

_ACTIVE_GL_RENDERER: Optional["GLRenderer"] = None
_RGBA_MASKS = (0x000000FF, 0x0000FF00, 0x00FF0000, 0xFF000000)
_INSTANCE_STRUCT = struct.Struct("24f")
_INV_255 = 1.0 / 255.0
_UNSET_STATE: object = object()

VALID_SHADER_OVERRIDES: Tuple[str, ...] = ("Low", "Med", "High", "Auto")
_TIER_TO_INT: Dict[str, int] = {"Low": 0, "Med": 1, "High": 2}
_TIER_FX_SCALE: Dict[str, float] = {"Low": 0.35, "Med": 0.70, "High": 1.0}


def get_active_gl_renderer() -> Optional["GLRenderer"]:
    return _ACTIVE_GL_RENDERER


_UI_VERT_SHADER = """
#version 330 core
in vec2 in_pos;
in vec4 in_rect;
in vec4 in_uv;
in vec4 in_fill;
in vec4 in_border;
in vec4 in_params;
in vec4 in_extra;
uniform vec2 u_resolution;
out vec2 v_uv;
out vec2 v_local_px;
out vec2 v_size_px;
out vec4 v_fill;
out vec4 v_border;
out vec4 v_params;
out float v_shape;
void main() {
    vec2 size = in_rect.zw;
    vec2 local = (in_pos - 0.5) * size;
    float rot = in_extra.y;
    vec2 rotated = local;
    if (abs(rot) > 1e-5) {
        float c = cos(rot);
        float s = sin(rot);
        rotated = vec2(local.x * c - local.y * s, local.x * s + local.y * c);
    }
    vec2 center = in_rect.xy + size * 0.5;
    vec2 px = center + rotated;
    vec2 ndc = vec2(
        (px.x / u_resolution.x) * 2.0 - 1.0,
        1.0 - (px.y / u_resolution.y) * 2.0
    );
    gl_Position = vec4(ndc, 0.0, 1.0);
    v_uv = mix(in_uv.xy, in_uv.zw, in_pos);
    v_local_px = local;
    v_size_px = size;
    v_fill = in_fill;
    v_border = in_border;
    v_params = in_params;
    v_shape = in_extra.x;
}
"""

_UI_FRAG_SHADER = """
#version 330 core
in vec2 v_uv;
in vec2 v_local_px;
in vec2 v_size_px;
in vec4 v_fill;
in vec4 v_border;
in vec4 v_params;
in float v_shape;
uniform sampler2D u_tex;
uniform int u_quality_level;
out vec4 f_color;
float sdRoundBox(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + r;
    return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r;
}
void main() {
    float radius = min(v_params.x, min(v_size_px.x, v_size_px.y) * 0.5);
    float border_w = v_params.y;
    bool use_tex = v_params.z > 0.5;
    bool top_hl = (u_quality_level >= 2) && (v_params.w > 0.5);
    vec4 base_col = v_fill;
    if (use_tex) {
        base_col *= texture(u_tex, v_uv);
    }
    if (top_hl && v_size_px.y > 6.0 && v_shape < 0.5) {
        float top_edge = v_local_px.y + v_size_px.y * 0.5;
        if (top_edge >= 1.0 && top_edge <= 2.0) {
            base_col.rgb = mix(base_col.rgb, vec3(0.933, 0.784, 0.345), 0.22);
        }
    }
    float d;
    if (v_shape > 0.5) {
        vec2 half_sz = max(v_size_px * 0.5, vec2(0.001));
        vec2 q = abs(v_local_px) / half_sz;
        d = (q.x + q.y - 1.0) * min(half_sz.x, half_sz.y);
    } else if (u_quality_level <= 0 && radius <= 0.5) {
        vec2 q = abs(v_local_px) - v_size_px * 0.5;
        d = max(q.x, q.y);
    } else {
        d = sdRoundBox(v_local_px, v_size_px * 0.5, radius);
    }
    float outer_alpha;
    vec4 final_col = base_col;
    if (u_quality_level <= 0) {
        outer_alpha = d <= 0.0 ? 1.0 : 0.0;
        if (border_w > 0.0 && v_border.a > 0.0 && d > -border_w) {
            final_col = v_border;
        }
    } else {
        outer_alpha = 1.0 - smoothstep(-0.75, 0.75, d);
        if (border_w > 0.0 && v_border.a > 0.0) {
            float border_mask = smoothstep(-border_w - 0.75, -border_w + 0.75, d);
            final_col = mix(base_col, v_border, border_mask);
        }
    }
    final_col.a *= outer_alpha;
    if (final_col.a <= 0.001) discard;
    f_color = final_col;
}
"""


def _norm_rgba(col: Optional[Tuple[int, ...]], alpha_mult: float = 1.0) -> Tuple[float, float, float, float]:
    if not col:
        return (0.0, 0.0, 0.0, 0.0)
    a = (col[3] * _INV_255) if len(col) >= 4 else 1.0
    am = a * alpha_mult
    if am < 0.0:
        am = 0.0
    elif am > 1.0:
        am = 1.0
    return (col[0] * _INV_255, col[1] * _INV_255, col[2] * _INV_255, am)


class GLRenderer:
    MAX_BATCH = 4096
    INSTANCE_FLOATS = 24
    INSTANCE_BYTES = INSTANCE_FLOATS * 4
    MAX_CACHED_TEXTURES = 1024

    def __init__(self, width: int, height: int):
        global _ACTIVE_GL_RENDERER
        self.width = max(1, int(width))
        self.height = max(1, int(height))
        self._drawable_size: Tuple[int, int] = (self.width, self.height)
        self._tex_cache: OrderedDict[object, moderngl.Texture] = OrderedDict()
        self._dynamic_textures: Dict[object, moderngl.Texture] = {}
        self._batches: List[Tuple[moderngl.Texture, Optional[Tuple[int, int, int, int]], memoryview, int]] = []
        self._buf_pool: List[bytearray] = [bytearray(self.MAX_BATCH * self.INSTANCE_BYTES)]
        self._pool_idx: int = 0
        self._current_tex: Optional[moderngl.Texture] = None
        self._current_buf: bytearray = self._buf_pool[0]
        self._current_count: int = 0
        self._clip_stack: List[Tuple[int, int, int, int]] = []
        self._has_vbo_orphan: bool = False

        self._auto_detected_tier: str = "High"
        self.shader_override: str = self._normalize_shader_override(
            read_db("settings", sub_domain="Game", key="ShaderQuality")
        )
        self.active_shader_tier: str = "High"
        self._quality_level_int: int = 2

        self._init_gl()
        _ACTIVE_GL_RENDERER = self

    @staticmethod
    def _normalize_shader_override(raw_val: Any) -> str:
        if isinstance(raw_val, str):
            cleaned = raw_val.strip().lower()
            for opt in VALID_SHADER_OVERRIDES:
                if opt.lower() == cleaned:
                    return opt
            if cleaned == "medium":
                return "Med"
        return "Auto"

    def _detect_hardware_tier(self) -> str:
        renderer_str = ""
        try:
            if hasattr(self, "ctx") and self.ctx is not None and hasattr(self.ctx, "info"):
                renderer_str = str(self.ctx.info.get("GL_RENDERER", "")).lower()
        except Exception:
            return "High"

        if not renderer_str:
            return "High"

        low_tokens = (
            "swiftshader",
            "llvmpipe",
            "software",
            "microsoft basic",
            "gdi generic",
            "hd graphics 2000",
            "hd graphics 3000",
            "hd graphics 4000",
        )
        if any(tok in renderer_str for tok in low_tokens):
            return "Low"

        med_tokens = (
            "intel",
            "uhd graphics",
            "iris",
            "hd graphics",
            "vega",
            "radeon(tm) graphics",
            "mali",
            "adreno",
        )
        if any(tok in renderer_str for tok in med_tokens):
            return "Med"

        return "High"

    def _resolve_effective_tier(self, override: str) -> str:
        if override == "Auto":
            return self._auto_detected_tier
        return override if override in _TIER_TO_INT else "High"

    @property
    def fx_intensity_scale(self) -> float:
        return _TIER_FX_SCALE.get(self.active_shader_tier, 1.0)

    def _get_texture_filter(self) -> Tuple[int, int]:
        if self.active_shader_tier == "Low":
            return (moderngl.NEAREST, moderngl.NEAREST)
        return (moderngl.LINEAR, moderngl.LINEAR)

    def _apply_shader_quality(self, update_existing_textures: bool = True) -> None:
        self.active_shader_tier = self._resolve_effective_tier(self.shader_override)
        self._quality_level_int = _TIER_TO_INT.get(self.active_shader_tier, 2)

        prog = getattr(self, "prog", None)
        if prog is not None and "u_quality_level" in prog:
            prog["u_quality_level"].value = self._quality_level_int

        if update_existing_textures:
            tex_filter = self._get_texture_filter()
            for tex in self._tex_cache.values():
                try:
                    tex.filter = tex_filter
                except Exception:
                    pass
            for tex in self._dynamic_textures.values():
                try:
                    tex.filter = tex_filter
                except Exception:
                    pass

    def set_shader_quality(self, quality: str, persist: bool = False) -> str:
        normalized = self._normalize_shader_override(quality)
        prev_tier = self.active_shader_tier
        self.shader_override = normalized
        if persist:
            write_db("settings", sub_domain="Game", key="ShaderQuality", value=self.shader_override)
        new_tier = self._resolve_effective_tier(normalized)
        self._apply_shader_quality(update_existing_textures=(new_tier != prev_tier))
        return self.active_shader_tier

    def sync_shader_quality_from_db(self) -> str:
        db_val = self._normalize_shader_override(
            read_db("settings", sub_domain="Game", key="ShaderQuality")
        )
        if db_val != self.shader_override:
            return self.set_shader_quality(db_val, persist=False)
        return self.active_shader_tier

    def _acquire_batch_buf(self) -> bytearray:
        idx = self._pool_idx
        self._pool_idx += 1
        if idx >= len(self._buf_pool):
            self._buf_pool.append(bytearray(self.MAX_BATCH * self.INSTANCE_BYTES))
        return self._buf_pool[idx]

    def _query_drawable_size(self) -> Tuple[int, int]:
        if sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes
                hwnd = pygame.display.get_wm_info().get("window")
                if hwnd:
                    rect = wintypes.RECT()
                    if ctypes.windll.user32.GetClientRect(hwnd, ctypes.byref(rect)):
                        cw = int(rect.right - rect.left)
                        ch = int(rect.bottom - rect.top)
                        if cw > 0 and ch > 0:
                            return (cw, ch)
            except Exception:
                pass
        try:
            if hasattr(pygame.display, "get_window_size"):
                ww, wh = pygame.display.get_window_size()
                if ww > 0 and wh > 0:
                    return (int(ww), int(wh))
        except Exception:
            pass
        try:
            surf = pygame.display.get_surface()
            if surf is not None:
                sw, sh = surf.get_size()
                if sw > 0 and sh > 0:
                    return (int(sw), int(sh))
        except Exception:
            pass
        return (self.width, self.height)

    def _get_drawable_size(self) -> Tuple[int, int]:
        return self._drawable_size

    def refresh_drawable_size(self) -> Tuple[int, int]:
        self._drawable_size = self._query_drawable_size()
        return self._drawable_size

    def _init_gl(self):
        self.ctx = moderngl.create_context()
        self.ctx.screen.use()
        fb_w, fb_h = self.refresh_drawable_size()
        self._auto_detected_tier = self._detect_hardware_tier()
        self.ctx.disable(moderngl.DEPTH_TEST)
        self.ctx.disable(moderngl.CULL_FACE)
        self.ctx.enable(moderngl.BLEND)
        self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA)
        self.ctx.viewport = (0, 0, fb_w, fb_h)
        self.prog = self.ctx.program(
            vertex_shader=_UI_VERT_SHADER,
            fragment_shader=_UI_FRAG_SHADER,
        )
        self.prog["u_resolution"].value = (float(self.width), float(self.height))
        self.prog["u_tex"].value = 0
        self._apply_shader_quality(update_existing_textures=False)
        quad_verts = np.array(
            [0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0, 1.0],
            dtype="f4",
        )
        self.vbo_quad = self.ctx.buffer(quad_verts.tobytes())
        self.vbo_inst = self.ctx.buffer(reserve=self.MAX_BATCH * self.INSTANCE_BYTES, dynamic=True)
        self._has_vbo_orphan = hasattr(self.vbo_inst, "orphan")
        self.vao = self.ctx.vertex_array(
            self.prog,
            [
                (self.vbo_quad, "2f", "in_pos"),
                (
                    self.vbo_inst,
                    "4f 4f 4f 4f 4f 4f /i",
                    "in_rect",
                    "in_uv",
                    "in_fill",
                    "in_border",
                    "in_params",
                    "in_extra",
                ),
            ],
        )
        self.white_tex = self.ctx.texture((1, 1), 4, b"\xff\xff\xff\xff")

    def recreate_context(self, width: int, height: int):
        self.release(clear_active=False)
        self.width = max(1, int(width))
        self.height = max(1, int(height))
        self._init_gl()

    def resize(self, width: int, height: int):
        self.width = max(1, int(width))
        self.height = max(1, int(height))
        self.ctx.screen.use()
        fb_w, fb_h = self.refresh_drawable_size()
        self.ctx.viewport = (0, 0, fb_w, fb_h)
        self.prog["u_resolution"].value = (float(self.width), float(self.height))

    def begin_frame(self, bg_color: Tuple[int, int, int] = (10, 14, 18)):
        self.ctx.screen.use()
        self.ctx.scissor = None
        fb_w, fb_h = self._drawable_size
        self.ctx.viewport = (0, 0, fb_w, fb_h)
        self.ctx.clear(bg_color[0] * _INV_255, bg_color[1] * _INV_255, bg_color[2] * _INV_255, 1.0)
        for _, _, buf_view, _ in self._batches:
            buf_view.release()
        self._batches.clear()
        self._pool_idx = 0
        self._current_tex = None
        self._current_buf = self._acquire_batch_buf()
        self._current_count = 0
        self._clip_stack.clear()

    def _current_scissor(self) -> Optional[Tuple[int, int, int, int]]:
        if not self._clip_stack:
            return None
        fb_w, fb_h = self._drawable_size
        sx = fb_w / max(1.0, float(self.width))
        sy = fb_h / max(1.0, float(self.height))
        rx, ry, rw, rh = self._clip_stack[-1]
        x0 = max(0, min(fb_w, int(round(rx * sx))))
        y0 = max(0, min(fb_h, int(round(ry * sy))))
        x1 = max(x0, min(fb_w, int(round((rx + rw) * sx))))
        y1 = max(y0, min(fb_h, int(round((ry + rh) * sy))))
        return (x0, max(0, fb_h - y1), max(0, x1 - x0), max(0, y1 - y0))

    def _flush_current_batch(self):
        if self._current_count > 0 and self._current_tex is not None:
            byte_len = self._current_count * self.INSTANCE_BYTES
            self._batches.append(
                (self._current_tex, self._current_scissor(), memoryview(self._current_buf)[:byte_len], self._current_count)
            )
            self._current_buf = self._acquire_batch_buf()
            self._current_count = 0

    def push_clip(self, rect: pygame.Rect):
        self._flush_current_batch()
        if self._clip_stack:
            prev = pygame.Rect(self._clip_stack[-1])
            clipped = prev.clip(rect)
            self._clip_stack.append((clipped.x, clipped.y, clipped.w, clipped.h))
        else:
            self._clip_stack.append((rect.x, rect.y, rect.w, rect.h))

    def pop_clip(self):
        self._flush_current_batch()
        if self._clip_stack:
            self._clip_stack.pop()

    def get_cached_texture(self, key: object) -> Optional[moderngl.Texture]:
        tex = self._tex_cache.get(key)
        if tex is not None:
            self._tex_cache.move_to_end(key)
        return tex

    def get_dynamic_texture(self, key: object) -> Optional[moderngl.Texture]:
        return self._dynamic_textures.get(key)

    def has_valid_dynamic_texture(self, key: object, size: Tuple[int, int]) -> Optional[moderngl.Texture]:
        tex = self._dynamic_textures.get(key)
        if tex is not None and tex.size == size:
            return tex
        return None

    def release_dynamic_texture(self, key: object):
        tex = self._dynamic_textures.pop(key, None)
        if tex is not None:
            try:
                tex.release()
            except Exception:
                pass

    @staticmethod
    def _extract_rgba_buffer(surf: pygame.Surface, w: int, h: int):
        if surf.get_bitsize() == 32 and surf.get_pitch() == w * 4 and surf.get_masks() == _RGBA_MASKS:
            return surf.get_view("1")
        return pygame.image.tobytes(surf, "RGBA", False)

    def surface_to_texture(
        self,
        surf: pygame.Surface,
        cache_key: Optional[object] = None,
        dynamic: bool = False,
        dirty_rect: Optional[pygame.Rect] = None,
    ) -> moderngl.Texture:
        w, h = max(1, surf.get_width()), max(1, surf.get_height())
        if cache_key is not None and not dynamic:
            cached = self._tex_cache.get(cache_key)
            if cached is not None:
                self._tex_cache.move_to_end(cache_key)
                return cached
        if dynamic and cache_key is not None:
            dyn_tex = self._dynamic_textures.get(cache_key)
            if dyn_tex is not None:
                if dyn_tex.size == (w, h):
                    if dirty_rect is not None:
                        clipped = dirty_rect.clip(pygame.Rect(0, 0, w, h))
                        if clipped.w > 0 and clipped.h > 0 and (clipped.w < w or clipped.h < h):
                            sub_surf = surf.subsurface(clipped)
                            sub_bytes = pygame.image.tobytes(sub_surf, "RGBA", False)
                            dyn_tex.write(sub_bytes, viewport=(clipped.x, clipped.y, clipped.w, clipped.h))
                            return dyn_tex
                    raw_data = self._extract_rgba_buffer(surf, w, h)
                    dyn_tex.write(raw_data)
                    return dyn_tex
                dyn_tex.release()
            raw_data = self._extract_rgba_buffer(surf, w, h)
            tex = self.ctx.texture((w, h), 4, raw_data)
            tex.filter = self._get_texture_filter()
            self._dynamic_textures[cache_key] = tex
            return tex
        raw_data = self._extract_rgba_buffer(surf, w, h)
        tex = self.ctx.texture((w, h), 4, raw_data)
        tex.filter = self._get_texture_filter()
        if cache_key is not None:
            self._tex_cache[cache_key] = tex
            self._tex_cache.move_to_end(cache_key)
            while len(self._tex_cache) > self.MAX_CACHED_TEXTURES:
                _, old_tex = self._tex_cache.popitem(last=False)
                old_tex.release()
        return tex

    def _pack_instance(
        self,
        tex: moderngl.Texture,
        x: float, y: float, w: float, h: float,
        u0: float, v0: float, u1: float, v1: float,
        fr: float, fg: float, fb: float, fa: float,
        br: float, bg: float, bb: float, ba: float,
        p0: float, p1: float, p2: float, p3: float,
        e0: float = 0.0, e1: float = 0.0, e2: float = 0.0, e3: float = 0.0,
    ):
        if self._current_tex is not tex or self._current_count >= self.MAX_BATCH:
            self._flush_current_batch()
            self._current_tex = tex
        offset = self._current_count * self.INSTANCE_BYTES
        _INSTANCE_STRUCT.pack_into(
            self._current_buf, offset,
            x, y, w, h,
            u0, v0, u1, v1,
            fr, fg, fb, fa,
            br, bg, bb, ba,
            p0, p1, p2, p3,
            e0, e1, e2, e3,
        )
        self._current_count += 1

    def _push_instance(
        self,
        tex: moderngl.Texture,
        rect: Tuple[float, float, float, float],
        uv: Tuple[float, float, float, float],
        fill: Tuple[float, float, float, float],
        border: Tuple[float, float, float, float],
        params: Tuple[float, float, float, float],
        extra: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
    ):
        self._pack_instance(
            tex,
            rect[0], rect[1], rect[2], rect[3],
            uv[0], uv[1], uv[2], uv[3],
            fill[0], fill[1], fill[2], fill[3],
            border[0], border[1], border[2], border[3],
            params[0], params[1], params[2], params[3],
            extra[0], extra[1], extra[2], extra[3],
        )

    def draw_box(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: Tuple[int, ...],
        border: Optional[Tuple[int, ...]] = None,
        border_w: float = 1.0,
        radius: float = 3.0,
        top_highlight: bool = False,
        alpha_mult: float = 1.0,
    ):
        if w <= 0.0 or h <= 0.0 or alpha_mult <= 0.001:
            return
        fr, fg, fb, fa = _norm_rgba(fill, alpha_mult)
        br, bg, bb, ba = _norm_rgba(border, alpha_mult)
        self._pack_instance(
            self.white_tex,
            float(x), float(y), float(w), float(h),
            0.0, 0.0, 1.0, 1.0,
            fr, fg, fb, fa,
            br, bg, bb, ba,
            float(radius), float(border_w if border else 0.0), 0.0, 1.0 if top_highlight else 0.0,
        )

    def draw_diamond(
        self,
        cx: float,
        cy: float,
        radius: float,
        fill: Tuple[int, ...],
        border: Optional[Tuple[int, ...]] = None,
        border_w: float = 1.0,
        alpha_mult: float = 1.0,
    ):
        if radius <= 0.0 or alpha_mult <= 0.001:
            return
        r = float(radius)
        d = r * 2.0
        fr, fg, fb, fa = _norm_rgba(fill, alpha_mult)
        br, bg, bb, ba = _norm_rgba(border, alpha_mult)
        self._pack_instance(
            self.white_tex,
            float(cx) - r, float(cy) - r, d, d,
            0.0, 0.0, 1.0, 1.0,
            fr, fg, fb, fa,
            br, bg, bb, ba,
            0.0, float(border_w if border else 0.0), 0.0, 0.0,
            1.0, 0.0, 0.0, 0.0,
        )

    def draw_line(
        self,
        p1: Tuple[float, float],
        p2: Tuple[float, float],
        color: Tuple[int, ...],
        thickness: float = 1.0,
        alpha_mult: float = 1.0,
    ):
        dx = float(p2[0] - p1[0])
        dy = float(p2[1] - p1[1])
        length = math.hypot(dx, dy)
        if length <= 1e-4 or alpha_mult <= 0.001:
            return
        cx = (p1[0] + p2[0]) * 0.5
        cy = (p1[1] + p2[1]) * 0.5
        angle = math.atan2(dy, dx)
        t = max(1.0, float(thickness))
        fr, fg, fb, fa = _norm_rgba(color, alpha_mult)
        self._pack_instance(
            self.white_tex,
            cx - length * 0.5, cy - t * 0.5, length, t,
            0.0, 0.0, 1.0, 1.0,
            fr, fg, fb, fa,
            0.0, 0.0, 0.0, 0.0,
            0.0, 0.0, 0.0, 0.0,
            0.0, angle, 0.0, 0.0,
        )

    def draw_texture(
        self,
        tex: moderngl.Texture,
        x: float,
        y: float,
        w: float,
        h: float,
        uv: Tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
        tint: Tuple[int, ...] = (255, 255, 255, 255),
        radius: float = 0.0,
        alpha_mult: float = 1.0,
    ):
        if w <= 0.0 or h <= 0.0 or alpha_mult <= 0.001:
            return
        fr, fg, fb, fa = _norm_rgba(tint, alpha_mult)
        self._pack_instance(
            tex,
            float(x), float(y), float(w), float(h),
            uv[0], uv[1], uv[2], uv[3],
            fr, fg, fb, fa,
            0.0, 0.0, 0.0, 0.0,
            float(radius), 0.0, 1.0, 0.0,
        )

    def end_frame(self):
        self._flush_current_batch()
        if not self._batches:
            self.ctx.scissor = None
            return
        self.ctx.screen.use()
        fb_w, fb_h = self._drawable_size
        self.ctx.viewport = (0, 0, fb_w, fb_h)
        self.ctx.disable(moderngl.DEPTH_TEST)
        self.ctx.disable(moderngl.CULL_FACE)
        self.ctx.enable(moderngl.BLEND)
        self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA)

        vbo_cap = self.MAX_BATCH * self.INSTANCE_BYTES
        first_batch = True
        last_scissor: object = _UNSET_STATE
        last_tex: Optional[moderngl.Texture] = None

        for tex, scissor, buf_view, count in self._batches:
            if count <= 0:
                buf_view.release()
                continue
            if scissor != last_scissor:
                self.ctx.scissor = scissor
                last_scissor = scissor
            if tex is not last_tex:
                tex.use(location=0)
                last_tex = tex
            if not first_batch and self._has_vbo_orphan:
                self.vbo_inst.orphan(vbo_cap)
            self.vbo_inst.write(buf_view)
            buf_view.release()
            self.vao.render(moderngl.TRIANGLES, instances=count)
            first_batch = False
        self._batches.clear()
        self.ctx.scissor = None

    def release(self, clear_active: bool = True):
        global _ACTIVE_GL_RENDERER
        if clear_active and _ACTIVE_GL_RENDERER is self:
            _ACTIVE_GL_RENDERER = None
        for _, _, buf_view, _ in self._batches:
            buf_view.release()
        self._batches.clear()
        self._buf_pool.clear()
        for tex in self._tex_cache.values():
            try:
                tex.release()
            except Exception:
                pass
        self._tex_cache.clear()
        for tex in self._dynamic_textures.values():
            try:
                tex.release()
            except Exception:
                pass
        self._dynamic_textures.clear()
        for obj in (
            getattr(self, "white_tex", None),
            getattr(self, "vao", None),
            getattr(self, "vbo_quad", None),
            getattr(self, "vbo_inst", None),
            getattr(self, "prog", None),
        ):
            if obj is not None:
                try:
                    obj.release()
                except Exception:
                    pass