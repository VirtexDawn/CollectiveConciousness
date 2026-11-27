from __future__ import annotations

import math
import struct
import pygame
from typing import Any, Dict, Optional, Tuple
from ...Factories.UIFactory import AssetCache
from ...GLRenderer import get_active_gl_renderer
from ..Camera25D import Camera25D
from ..WorldConstruct import WorldConstruct
from .GeometryBatcher import build_light_vp_matrix
from .GPUSelector import GPUDeviceInfo, classify_gpu_renderer, create_dgpu_moderngl_context
from .OpaquePassBuilder import (
    build_dynamic_opaque_vertices,
    build_parallax_vista_vertices,
    build_static_opaque_vertices,
)
from .Shaders import (
    POST_FRAG_SHADER,
    POST_VERT_SHADER,
    SCENE_FRAG_SHADER,
    SCENE_VERT_SHADER,
    SHADOW_FRAG_SHADER,
    SHADOW_MAP_SIZE,
    SHADOW_VERT_SHADER,
    SKYBOX_FRAG_SHADER,
    SKYBOX_VERT_SHADER,
)
from .TransparentPassBuilder import draw_actor_gl, render_transparent_billboards

try:
    import moderngl
except ImportError:
    moderngl = None

_VERTEX_STRIDE_BYTES = 13 * 4
_SHADOW_TEXEL_WORLD = 29.0 / float(SHADOW_MAP_SIZE)


class GLDioramaPipeline:
    def __init__(self, prefer_dgpu: bool = True, strict_dgpu: bool = False):
        self._prefer_dgpu: bool = prefer_dgpu
        self._strict_dgpu: bool = strict_dgpu
        self._gl_ctx: Any = None
        self._owns_context: bool = False
        self._sky_prog: Any = None
        self._sky_vao: Any = None
        self._white_tex: Any = None
        self._shadow_prog: Any = None
        self._shadow_fbo: Any = None
        self._shadow_tex: Any = None
        self._scene_prog: Any = None
        self._post_prog: Any = None
        self._post_vao: Any = None
        self._post_vbo: Any = None
        self._scene_fbo: Any = None
        self._scene_tex: Any = None
        self._post_fbo: Any = None
        self._post_tex: Any = None
        self._gl_size: Tuple[int, int] = (0, 0)
        self._post_size: Tuple[int, int] = (0, 0)
        self._tex_cache: Dict[str, Any] = {}
        self._static_vbo: Any = None
        self._static_scene_vao: Any = None
        self._static_shadow_vao: Any = None
        self._static_vert_count: int = 0
        self._cached_geometry_batches: Dict[str, Tuple[bytes, Any, Any]] = {}
        self._stream_vbo: Any = None
        self._stream_vbo_capacity: int = 0
        self._stream_vbo_offset: int = 0
        self._scene_stream_vao: Any = None
        self._shadow_stream_vao: Any = None
        self._read_buffer: Optional[bytearray] = None
        self._read_buffer_size: Tuple[int, int] = (0, 0)
        self._cached_static_key: Optional[Tuple[Any, ...]] = None
        self._cached_vista_key: Optional[Tuple[Any, ...]] = None
        self._cached_vista_bytes: bytes = b""
        self._cached_mvp_key: Optional[Tuple[float, ...]] = None
        self._cached_mvp_bytes: bytes = b""
        self._cached_lvp_key: Optional[Tuple[Any, ...]] = None
        self._cached_lvp_bytes: bytes = b""
        self._cached_shadow_pass_key: Optional[Tuple[Any, ...]] = None

        self._quality_name: str = "High"
        self._quality_preset: Dict[str, Any] = {
            "enable_shadows": True,
            "shadow_hz": 15,
            "post_scale": 1.0,
            "bloom_taps": 8,
            "enable_stone_noise": True,
            "max_particles": 72,
        }
        self._enable_shadows: bool = True
        self._shadow_hz: int = 15
        self._post_scale: float = 1.0
        self._bloom_taps: int = 8
        self._enable_stone_noise: bool = True
        self.max_particles: int = 72

        self.gpu_info: Optional[GPUDeviceInfo] = None
        self.is_active: bool = False
        self._init_context()

    @property
    def is_using_dgpu(self) -> bool:
        return bool(self.is_active and self.gpu_info is not None and self.gpu_info.is_dgpu)

    @property
    def gpu_renderer(self) -> str:
        return self.gpu_info.renderer if self.gpu_info is not None else "Software Fallback"

    @property
    def quality_name(self) -> str:
        return self._quality_name

    @staticmethod
    def _set_uniform(prog: Any, name: str, value: Any):
        if prog is not None and name in prog:
            prog[name].value = value

    def set_quality_preset(self, quality_name: str, preset: Dict[str, Any]):
        self._quality_name = str(quality_name)
        self._quality_preset = dict(preset)
        prev_scale = self._post_scale
        self._enable_shadows = bool(preset.get("enable_shadows", True))
        self._shadow_hz = max(0, int(preset.get("shadow_hz", 15)))
        self._post_scale = max(0.25, min(1.0, float(preset.get("post_scale", 1.0))))
        self._bloom_taps = max(4, int(preset.get("bloom_taps", 8)))
        self._enable_stone_noise = bool(preset.get("enable_stone_noise", True))
        self.max_particles = max(8, int(preset.get("max_particles", 72)))
        self._cached_shadow_pass_key = None
        if abs(prev_scale - self._post_scale) > 1e-4:
            self._gl_size = (0, 0)
            self._post_size = (0, 0)
        self._sync_quality_uniforms()

    def _sync_quality_uniforms(self):
        self._set_uniform(self._scene_prog, "u_enable_shadows", 1.0 if self._enable_shadows else 0.0)
        self._set_uniform(self._scene_prog, "u_enable_stone_noise", 1.0 if self._enable_stone_noise else 0.0)
        self._set_uniform(self._post_prog, "u_bloom_taps", int(self._bloom_taps))

    def _build_shared_gpu_info(self, ctx: Any) -> GPUDeviceInfo:
        info_dict = getattr(ctx, "info", {}) or {}
        renderer = str(info_dict.get("GL_RENDERER", "Shared Window GL"))
        vendor = str(info_dict.get("GL_VENDOR", "Unknown Vendor"))
        version = str(info_dict.get("GL_VERSION", "3.3"))
        is_dgpu, is_igpu, is_sw, score = classify_gpu_renderer(renderer, vendor)
        return GPUDeviceInfo(
            renderer=renderer,
            vendor=vendor,
            version=version,
            backend="shared_window",
            device_index=0,
            is_dgpu=is_dgpu,
            is_igpu=is_igpu,
            is_software=is_sw,
            score=score,
        )

    def _init_shadow_resources(self):
        for res in (self._shadow_fbo, self._shadow_tex):
            if res is not None:
                try:
                    res.release()
                except Exception:
                    pass
        self._shadow_tex = self._gl_ctx.depth_texture((SHADOW_MAP_SIZE, SHADOW_MAP_SIZE))
        self._shadow_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self._shadow_tex.repeat_x = False
        self._shadow_tex.repeat_y = False
        self._shadow_fbo = self._gl_ctx.framebuffer(depth_attachment=self._shadow_tex)
        self._cached_shadow_pass_key = None

    def _release_static_buffers(self):
        for obj in (self._static_scene_vao, self._static_shadow_vao, self._static_vbo):
            if obj is not None:
                try:
                    obj.release()
                except Exception:
                    pass
        self._static_scene_vao = None
        self._static_shadow_vao = None
        self._static_vbo = None
        self._static_vert_count = 0

    def _init_context(self):
        if moderngl is None:
            self.is_active = False
            return
        try:
            active_gl = get_active_gl_renderer()
            if active_gl is not None and getattr(active_gl, "ctx", None) is not None:
                ctx = active_gl.ctx
                dev_info = self._build_shared_gpu_info(ctx)
                self._owns_context = False
            else:
                ctx, dev_info = create_dgpu_moderngl_context(
                    prefer_dgpu=self._prefer_dgpu,
                    strict_no_igpu_if_dgpu_present=self._strict_dgpu,
                )
                self._owns_context = True
            self.gpu_info = dev_info
            if ctx is None:
                self.is_active = False
                return
            self._gl_ctx = ctx
            self._sky_prog = self._gl_ctx.program(vertex_shader=SKYBOX_VERT_SHADER, fragment_shader=SKYBOX_FRAG_SHADER)
            self._shadow_prog = self._gl_ctx.program(vertex_shader=SHADOW_VERT_SHADER, fragment_shader=SHADOW_FRAG_SHADER)
            self._scene_prog = self._gl_ctx.program(vertex_shader=SCENE_VERT_SHADER, fragment_shader=SCENE_FRAG_SHADER)
            self._post_prog = self._gl_ctx.program(vertex_shader=POST_VERT_SHADER, fragment_shader=POST_FRAG_SHADER)
            quad = struct.pack(
                "24f",
                -1.0, -1.0, 0.0, 0.0,
                 1.0, -1.0, 1.0, 0.0,
                 1.0,  1.0, 1.0, 1.0,
                -1.0, -1.0, 0.0, 0.0,
                 1.0,  1.0, 1.0, 1.0,
                -1.0,  1.0, 0.0, 1.0,
            )
            self._post_vbo = self._gl_ctx.buffer(quad)
            self._sky_vao = self._gl_ctx.simple_vertex_array(self._sky_prog, self._post_vbo, "in_pos", "in_uv")
            self._post_vao = self._gl_ctx.simple_vertex_array(self._post_prog, self._post_vbo, "in_pos", "in_uv")
            self._white_tex = self._gl_ctx.texture((1, 1), 4, b"\xff\xff\xff\xff")
            self._init_shadow_resources()
            self._allocate_stream_vbo(512 * 1024)
            self._sync_quality_uniforms()
            self.is_active = True
            if dev_info is not None:
                mode_tag = "dGPU" if dev_info.is_dgpu else ("iGPU" if dev_info.is_igpu else "GPU")
                print(
                    f"[GLPipeline] ModernGL aktif ({mode_tag} | backend={dev_info.backend}): {dev_info.renderer}"
                )
        except Exception as exc:
            print(f"[GLPipeline] ModernGL fallback ke 2.5D Software ({exc})")
            self._gl_ctx = None
            self.is_active = False

    def _sync_shared_context(self) -> bool:
        active_gl = get_active_gl_renderer()
        if active_gl is not None and getattr(active_gl, "ctx", None) is not None and not self._owns_context:
            if active_gl.ctx is not self._gl_ctx:
                self._scene_fbo = None
                self._scene_tex = None
                self._post_fbo = None
                self._post_tex = None
                self._shadow_fbo = None
                self._shadow_tex = None
                self._gl_size = (0, 0)
                self._post_size = (0, 0)
                self._tex_cache.clear()
                self._release_static_buffers()
                self._cached_geometry_batches.clear()
                self._stream_vbo = None
                self._scene_stream_vao = None
                self._shadow_stream_vao = None
                self._cached_static_key = None
                self._cached_vista_key = None
                self._cached_mvp_key = None
                self._cached_lvp_key = None
                self._cached_shadow_pass_key = None
                self._init_context()
            return self.is_active
        return False

    def _allocate_stream_vbo(self, byte_size: int):
        for obj in (self._scene_stream_vao, self._shadow_stream_vao, self._stream_vbo):
            if obj is not None:
                try:
                    obj.release()
                except Exception:
                    pass
        raw_cap = max(512 * 1024, int(byte_size * 2.0))
        cap = ((raw_cap + _VERTEX_STRIDE_BYTES - 1) // _VERTEX_STRIDE_BYTES) * _VERTEX_STRIDE_BYTES
        self._stream_vbo = self._gl_ctx.buffer(reserve=cap, dynamic=True)
        self._stream_vbo_capacity = cap
        self._stream_vbo_offset = 0
        fmt = [(self._stream_vbo, "3f 2f 3f 4f 1f", "in_pos", "in_uv", "in_normal", "in_color", "in_mat_type")]
        self._scene_stream_vao = self._gl_ctx.vertex_array(self._scene_prog, fmt, skip_errors=True)
        if self._shadow_prog is not None:
            self._shadow_stream_vao = self._gl_ctx.vertex_array(self._shadow_prog, fmt, skip_errors=True)

    def _ensure_static_world_vbo(self, world: WorldConstruct):
        sub_count = sum(len(p.sub_quads) for p in world.props)
        static_key = (id(world), world.mode, len(world.platforms), len(world.props), sub_count)
        if static_key == self._cached_static_key:
            return
        self._cached_static_key = static_key
        self._cached_shadow_pass_key = None
        self._release_static_buffers()
        raw_bytes = build_static_opaque_vertices(world)
        vert_count = len(raw_bytes) // _VERTEX_STRIDE_BYTES
        if vert_count <= 0 or self._gl_ctx is None:
            return
        self._static_vbo = self._gl_ctx.buffer(raw_bytes)
        self._static_vert_count = vert_count
        fmt = [(self._static_vbo, "3f 2f 3f 4f 1f", "in_pos", "in_uv", "in_normal", "in_color", "in_mat_type")]
        self._static_scene_vao = self._gl_ctx.vertex_array(self._scene_prog, fmt, skip_errors=True)
        if self._shadow_prog is not None:
            self._static_shadow_vao = self._gl_ctx.vertex_array(self._shadow_prog, fmt, skip_errors=True)

    def _get_dynamic_opaque_bytes(self, world: WorldConstruct, cam_x: float, elapsed: float) -> bytes:
        vista_key = (id(world), world.mode, round(cam_x, 3), len(world.parallax_layers))
        if vista_key != self._cached_vista_key:
            self._cached_vista_key = vista_key
            self._cached_vista_bytes = build_parallax_vista_vertices(world, cam_x)
        anim_bytes = build_dynamic_opaque_vertices(world, cam_x, elapsed)
        if not self._cached_vista_bytes:
            return anim_bytes
        if not anim_bytes:
            return self._cached_vista_bytes
        return self._cached_vista_bytes + anim_bytes

    def ensure_fbos(self, bounds: Tuple[int, int]):
        sw, sh = max(1, bounds[0]), max(1, bounds[1])
        post_w = max(1, int(round(sw * self._post_scale)))
        post_h = max(1, int(round(sh * self._post_scale)))
        if not self.is_active or self._gl_ctx is None:
            return
        if (
            self._scene_fbo is not None
            and self._post_fbo is not None
            and self._gl_size == (sw, sh)
            and self._post_size == (post_w, post_h)
        ):
            return
        for res in (self._scene_fbo, self._scene_tex, self._post_fbo, self._post_tex):
            if res is not None:
                try:
                    res.release()
                except Exception:
                    pass
        self._scene_tex = self._gl_ctx.texture((sw, sh), 4)
        self._scene_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        scene_depth = self._gl_ctx.depth_renderbuffer((sw, sh))
        self._scene_fbo = self._gl_ctx.framebuffer(color_attachments=[self._scene_tex], depth_attachment=scene_depth)
        self._post_tex = self._gl_ctx.texture((post_w, post_h), 4)
        self._post_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self._post_fbo = self._gl_ctx.framebuffer(color_attachments=[self._post_tex])
        self._gl_size = (sw, sh)
        self._post_size = (post_w, post_h)

    def get_sprite_texture(self, portrait_path: Optional[str]) -> Optional[Any]:
        if not portrait_path or not self.is_active or self._gl_ctx is None:
            return None
        if portrait_path in self._tex_cache:
            return self._tex_cache[portrait_path]
        surf = AssetCache.get_fitted(portrait_path, 256, 320)
        if surf is None:
            self._tex_cache[portrait_path] = None
            return None
        rgba_surf = surf.convert_alpha()
        w, h = rgba_surf.get_size()
        raw = pygame.image.tobytes(rgba_surf, "RGBA", True)
        tex = self._gl_ctx.texture((w, h), 4, raw)
        tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        tex.repeat_x = False
        tex.repeat_y = False
        self._tex_cache[portrait_path] = tex
        return tex

    def draw_batch(self, raw_bytes: bytes, tex: Optional[Any] = None, prog: Optional[Any] = None):
        if not raw_bytes or self._gl_ctx is None:
            return
        active_prog = prog or self._scene_prog
        if active_prog is None:
            return
        vert_count = len(raw_bytes) // _VERTEX_STRIDE_BYTES
        if vert_count <= 0:
            return
        aligned_bytes = vert_count * _VERTEX_STRIDE_BYTES
        active_tex = tex if tex is not None else self._white_tex
        if active_tex is not None:
            active_tex.use(location=0)
            self._set_uniform(active_prog, "u_tex", 0)
        if aligned_bytes > self._stream_vbo_capacity:
            self._allocate_stream_vbo(aligned_bytes)
        elif self._stream_vbo_offset + aligned_bytes > self._stream_vbo_capacity:
            if hasattr(self._stream_vbo, "orphan"):
                self._stream_vbo.orphan(self._stream_vbo_capacity)
            self._stream_vbo_offset = 0
        write_offset = self._stream_vbo_offset
        payload = raw_bytes if aligned_bytes == len(raw_bytes) else raw_bytes[:aligned_bytes]
        self._stream_vbo.write(payload, offset=write_offset)
        self._stream_vbo_offset = write_offset + aligned_bytes
        first_vert = write_offset // _VERTEX_STRIDE_BYTES
        target_vao = (
            self._shadow_stream_vao
            if (active_prog is self._shadow_prog and self._shadow_stream_vao is not None)
            else self._scene_stream_vao
        )
        if target_vao is not None:
            target_vao.render(moderngl.TRIANGLES, vertices=vert_count, first=first_vert)

    def _draw_static_world(self, is_shadow: bool = False):
        if self._static_vert_count <= 0:
            return
        if self._white_tex is not None:
            self._white_tex.use(location=0)
            active_prog = self._shadow_prog if is_shadow else self._scene_prog
            self._set_uniform(active_prog, "u_tex", 0)
        vao = self._static_shadow_vao if is_shadow else self._static_scene_vao
        if vao is not None:
            vao.render(moderngl.TRIANGLES, vertices=self._static_vert_count)

    def _draw_cached_geometry(self, cache_key: str, raw_bytes: bytes):
        if not raw_bytes or self._gl_ctx is None:
            return
        cached = self._cached_geometry_batches.get(cache_key)
        if cached is None or raw_bytes is not cached[0]:
            if cached is not None:
                for resource in (cached[2], cached[1]):
                    if resource is not None:
                        try:
                            resource.release()
                        except Exception:
                            pass
            vbo = self._gl_ctx.buffer(raw_bytes)
            fmt = [
                (
                    vbo,
                    "3f 2f 3f 4f 1f",
                    "in_pos",
                    "in_uv",
                    "in_normal",
                    "in_color",
                    "in_mat_type",
                )
            ]
            vao = self._gl_ctx.vertex_array(self._scene_prog, fmt, skip_errors=True)
            self._cached_geometry_batches[cache_key] = (raw_bytes, vbo, vao)
            cached = self._cached_geometry_batches[cache_key]
        if self._white_tex is not None:
            self._white_tex.use(location=0)
            self._set_uniform(self._scene_prog, "u_tex", 0)
        if cached[2] is not None:
            vertices = len(raw_bytes) // _VERTEX_STRIDE_BYTES
            cached[2].render(moderngl.TRIANGLES, vertices=vertices)

    def _get_packed_mvp(self, camera: Camera25D, aspect: float) -> bytes:
        if hasattr(camera, "_get_view_proj_tuple"):
            vp_tuple = camera._get_view_proj_tuple(aspect)
            if vp_tuple is not self._cached_mvp_key:
                self._cached_mvp_key = vp_tuple
                self._cached_mvp_bytes = struct.pack("16f", *vp_tuple)
            return self._cached_mvp_bytes
        mvp = camera.build_view_proj_matrix(aspect)
        return struct.pack("16f", *mvp)

    def _get_packed_light_vp(self, cam_x: float, sun_dir: Tuple[float, float, float]) -> bytes:
        snapped_idx = round(cam_x / _SHADOW_TEXEL_WORLD)
        lvp_key = (snapped_idx, sun_dir)
        if lvp_key != self._cached_lvp_key:
            self._cached_lvp_key = lvp_key
            lvp = build_light_vp_matrix(cam_x, sun_dir)
            self._cached_lvp_bytes = struct.pack("16f", *lvp)
        return self._cached_lvp_bytes

    def _render_skybox(self, world: WorldConstruct, camera: Camera25D, aspect: float, elapsed: float):
        if self._sky_prog is None or self._sky_vao is None:
            return
        theme = world.theme
        self._gl_ctx.disable(moderngl.DEPTH_TEST)
        self._gl_ctx.depth_mask = False
        self._set_uniform(self._sky_prog, "u_sky_top", theme.sky_top_color)
        self._set_uniform(self._sky_prog, "u_sky_horizon", theme.sky_horizon_color)
        self._set_uniform(self._sky_prog, "u_fog_color", theme.fog_color)
        self._set_uniform(self._sky_prog, "u_pitch_rad", math.radians(camera.pitch_deg))
        self._set_uniform(self._sky_prog, "u_tan_half_fov", math.tan(math.radians(camera.fov_deg) * 0.5))
        self._set_uniform(self._sky_prog, "u_aspect", max(0.1, float(aspect)))
        self._set_uniform(self._sky_prog, "u_cam_x", float(camera.x))
        self._set_uniform(self._sky_prog, "u_time", float(elapsed))
        self._sky_vao.render(moderngl.TRIANGLES)

    def _render_shadow_pass(
        self,
        world: WorldConstruct,
        cam_x: float,
        sun_dir: Tuple[float, float, float],
        elapsed: float,
        light_vp_bytes: bytes,
    ):
        if (
            not self._enable_shadows
            or self._shadow_hz <= 0
            or self._shadow_fbo is None
            or self._shadow_prog is None
        ):
            return
        snapped_idx = round(cam_x / _SHADOW_TEXEL_WORLD)
        actor_state = tuple(
            (a.actor_id, round(a.x, 3), round(a.y, 3), round(a.z, 3), a.facing)
            for a in world.actors
        )
        shadow_key = (
            self._cached_static_key,
            snapped_idx,
            sun_dir,
            actor_state,
            int(elapsed * float(self._shadow_hz)),
        )
        if shadow_key == self._cached_shadow_pass_key:
            return
        self._cached_shadow_pass_key = shadow_key
        self._shadow_fbo.use()
        self._gl_ctx.scissor = None
        self._gl_ctx.viewport = (0, 0, SHADOW_MAP_SIZE, SHADOW_MAP_SIZE)
        self._gl_ctx.clear(depth=1.0)
        self._gl_ctx.enable(moderngl.DEPTH_TEST)
        self._gl_ctx.disable(moderngl.BLEND)
        self._gl_ctx.depth_mask = True
        if "u_light_vp" in self._shadow_prog:
            self._shadow_prog["u_light_vp"].write(light_vp_bytes)
        self._draw_static_world(is_shadow=True)
        for actor in world.actors:
            draw_actor_gl(
                world,
                actor,
                elapsed,
                self.draw_batch,
                self.get_sprite_texture,
                self._shadow_prog,
                shadow_pass=True,
            )

    def render_to_texture(self, bounds: Tuple[int, int], world: WorldConstruct, camera: Camera25D, elapsed: float) -> Optional[Any]:
        self._sync_shared_context()
        if not self.is_active or self._gl_ctx is None:
            return None
        sw, sh = max(1, bounds[0]), max(1, bounds[1])
        self.ensure_fbos((sw, sh))
        self._ensure_static_world_vbo(world)
        theme = world.theme
        atmo = world.atmosphere if isinstance(world.atmosphere, dict) else {}
        raw_sun = atmo.get("SunDirection", (0.38, 0.82, 0.43))
        sun_dir = (float(raw_sun[0]), float(raw_sun[1]), float(raw_sun[2]))
        raw_sb_col = atmo.get("SunbeamColor", (1.0, 0.89, 0.66))
        sb_col = (float(raw_sb_col[0]), float(raw_sb_col[1]), float(raw_sb_col[2]))
        dynamic_opaque = self._get_dynamic_opaque_bytes(world, camera.x, elapsed)
        mvp_bytes = self._get_packed_mvp(camera, sw / sh)
        if self._enable_shadows:
            light_vp_bytes = self._get_packed_light_vp(camera.x, sun_dir)
            self._render_shadow_pass(world, camera.x, sun_dir, elapsed, light_vp_bytes)
        else:
            light_vp_bytes = b""

        self._scene_fbo.use()
        self._gl_ctx.scissor = None
        self._gl_ctx.viewport = (0, 0, sw, sh)
        self._gl_ctx.clear(*theme.fog_color, 1.0, depth=1.0)
        self._render_skybox(world, camera, sw / sh, elapsed)
        self._gl_ctx.enable(moderngl.DEPTH_TEST | moderngl.BLEND)
        self._gl_ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA)
        self._gl_ctx.depth_mask = True
        if "u_mvp" in self._scene_prog:
            self._scene_prog["u_mvp"].write(mvp_bytes)
        if self._enable_shadows and "u_light_vp" in self._scene_prog and light_vp_bytes:
            self._scene_prog["u_light_vp"].write(light_vp_bytes)
        if self._enable_shadows and self._shadow_tex is not None:
            self._shadow_tex.use(location=1)
            self._set_uniform(self._scene_prog, "u_shadow_map", 1)
        wind = world.wind_profile
        w_dir = 1.0 if wind.direction >= 0.0 else -1.0
        w_str = abs(wind.strength)
        self._set_uniform(self._scene_prog, "u_enable_shadows", 1.0 if self._enable_shadows else 0.0)
        self._set_uniform(self._scene_prog, "u_enable_stone_noise", 1.0 if self._enable_stone_noise else 0.0)
        self._set_uniform(self._scene_prog, "u_fog_color", theme.fog_color)
        self._set_uniform(self._scene_prog, "u_fog_density", theme.fog_density)
        self._set_uniform(self._scene_prog, "u_sun_dir", sun_dir)
        self._set_uniform(self._scene_prog, "u_light_pos", (camera.x * 0.65, theme.ring_center_y + 0.65, -4.5))
        self._set_uniform(self._scene_prog, "u_light_color", theme.ring_color_inner)
        self._set_uniform(self._scene_prog, "u_time", elapsed)
        self._set_uniform(self._scene_prog, "u_wind_params", (w_dir * wind.current_gust, w_str, wind.current_gust, 0.0))
        self._draw_static_world(is_shadow=False)
        self.draw_batch(dynamic_opaque, tex=None)
        self._gl_ctx.depth_mask = False
        render_transparent_billboards(
            world,
            elapsed,
            self.draw_batch,
            self.get_sprite_texture,
            self._scene_prog,
            draw_cached_geometry=self._draw_cached_geometry,
        )
        self._gl_ctx.depth_mask = True

        post_w, post_h = self._post_size
        self._post_fbo.use()
        self._gl_ctx.viewport = (0, 0, post_w, post_h)
        self._gl_ctx.disable(moderngl.DEPTH_TEST)
        self._scene_tex.use(location=0)
        self._set_uniform(self._post_prog, "u_scene", 0)
        self._set_uniform(self._post_prog, "u_time", elapsed)
        self._set_uniform(self._post_prog, "u_resolution", (float(sw), float(sh)))
        self._set_uniform(self._post_prog, "u_bloom_taps", int(self._bloom_taps))
        self._set_uniform(self._post_prog, "u_bloom_threshold", theme.bloom_threshold)
        self._set_uniform(self._post_prog, "u_bloom_intensity", theme.bloom_intensity)
        self._set_uniform(self._post_prog, "u_sunbeam_intensity", theme.sunbeam_intensity)
        self._set_uniform(self._post_prog, "u_sunbeam_color", sb_col)
        self._post_vao.render(moderngl.TRIANGLES)
        self._gl_ctx.screen.use()
        return self._post_tex

    def render_frame(self, surf: pygame.Surface, bounds: Tuple[int, int], world: WorldConstruct, camera: Camera25D, elapsed: float):
        sw, sh = max(1, bounds[0]), max(1, bounds[1])
        post_tex = self.render_to_texture((sw, sh), world, camera, elapsed)
        if post_tex is None:
            return
        active_gl = get_active_gl_renderer()
        if active_gl is not None and not self._owns_context and (surf.get_flags() & pygame.SRCALPHA):
            active_gl.draw_texture(post_tex, 0, 0, sw, sh)
            return
        post_w, post_h = self._post_size if self._post_size != (0, 0) else (sw, sh)
        if hasattr(self._post_fbo, "read_into"):
            if self._read_buffer is None or self._read_buffer_size != (post_w, post_h):
                self._read_buffer = bytearray(post_w * post_h * 3)
                self._read_buffer_size = (post_w, post_h)
            self._post_fbo.read_into(self._read_buffer, components=3, alignment=1)
            gl_surf = pygame.image.frombuffer(self._read_buffer, (post_w, post_h), "RGB")
        else:
            pixels = self._post_fbo.read(components=3, alignment=1)
            gl_surf = pygame.image.frombuffer(pixels, (post_w, post_h), "RGB")
        if (post_w, post_h) != (sw, sh):
            gl_surf = pygame.transform.smoothscale(gl_surf, (sw, sh))
        surf.blit(gl_surf, (0, 0))