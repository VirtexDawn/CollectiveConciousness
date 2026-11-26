from __future__ import annotations

import math
import struct
import pygame
from typing import Any, Dict, Optional, Tuple
from ...Factories.UIFactory import AssetCache
from ...GLRenderer import get_active_gl_renderer
from ..Camera25D import Camera25D
from ..WorldConstruct import WorldConstruct
from .GPUSelector import GPUDeviceInfo, classify_gpu_renderer, create_dgpu_moderngl_context
from .OpaquePassBuilder import build_opaque_world_vertices
from .Shaders import (
    POST_FRAG_SHADER,
    POST_VERT_SHADER,
    SCENE_FRAG_SHADER,
    SCENE_VERT_SHADER,
    SKYBOX_FRAG_SHADER,
    SKYBOX_VERT_SHADER,
)
from .TransparentPassBuilder import render_transparent_billboards

try:
    import moderngl  # type: ignore
except ImportError:
    moderngl = None

_VERTEX_STRIDE_BYTES = 13 * 4  # 3f pos + 2f uv + 3f normal + 4f color + 1f mat_type


class GLDioramaPipeline:
    """Pipeline rendering ModernGL 2.5D ringan (Shared Context + Bloom + Zero-Copy GPU Output)."""

    def __init__(self, prefer_dgpu: bool = True, strict_dgpu: bool = False):
        self._prefer_dgpu: bool = prefer_dgpu
        self._strict_dgpu: bool = strict_dgpu
        self._gl_ctx: Any = None
        self._owns_context: bool = False
        self._sky_prog: Any = None
        self._sky_vao: Any = None
        self._white_tex: Any = None
        self._scene_prog: Any = None
        self._post_prog: Any = None
        self._post_vao: Any = None
        self._post_vbo: Any = None
        self._scene_fbo: Any = None
        self._scene_tex: Any = None
        self._post_fbo: Any = None
        self._post_tex: Any = None
        self._gl_size: Tuple[int, int] = (0, 0)
        self._tex_cache: Dict[str, Any] = {}

        self._stream_vbo: Any = None
        self._stream_vbo_capacity: int = 0
        self._scene_stream_vao: Any = None

        self._read_buffer: Optional[bytearray] = None
        self._cached_opaque_key: Optional[Tuple[Any, ...]] = None
        self._cached_opaque_bytes: bytes = b""

        self.gpu_info: Optional[GPUDeviceInfo] = None
        self.is_active: bool = False
        self._init_context()

    @property
    def is_using_dgpu(self) -> bool:
        return bool(self.is_active and self.gpu_info is not None and self.gpu_info.is_dgpu)

    @property
    def gpu_renderer(self) -> str:
        return self.gpu_info.renderer if self.gpu_info is not None else "Software Fallback"

    @staticmethod
    def _set_uniform(prog: Any, name: str, value: Any):
        if prog is not None and name in prog:
            prog[name].value = value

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

            self._allocate_stream_vbo(256 * 1024)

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
        """Memastikan FBO/shader dibangun ulang jika user toggle Fullscreen (recreate_context)."""
        active_gl = get_active_gl_renderer()
        if active_gl is not None and getattr(active_gl, "ctx", None) is not None and not self._owns_context:
            if active_gl.ctx is not self._gl_ctx:
                self._scene_fbo = None
                self._scene_tex = None
                self._post_fbo = None
                self._post_tex = None
                self._gl_size = (0, 0)
                self._tex_cache.clear()
                self._stream_vbo = None
                self._scene_stream_vao = None
                self._init_context()
            return self.is_active
        return False

    def _allocate_stream_vbo(self, byte_size: int):
        for obj in (self._scene_stream_vao, self._stream_vbo):
            if obj is not None:
                try:
                    obj.release()
                except Exception:
                    pass

        cap = max(65536, int(byte_size * 1.5))
        self._stream_vbo = self._gl_ctx.buffer(reserve=cap, dynamic=True)
        self._stream_vbo_capacity = cap
        fmt = [(self._stream_vbo, "3f 2f 3f 4f 1f", "in_pos", "in_uv", "in_normal", "in_color", "in_mat_type")]
        self._scene_stream_vao = self._gl_ctx.vertex_array(self._scene_prog, fmt, skip_errors=True)

    def ensure_fbos(self, bounds: Tuple[int, int]):
        sw, sh = max(1, bounds[0]), max(1, bounds[1])
        if not self.is_active or self._gl_ctx is None:
            return
        if self._scene_fbo is not None and self._gl_size == (sw, sh):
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

        self._post_tex = self._gl_ctx.texture((sw, sh), 4)
        self._post_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self._post_fbo = self._gl_ctx.framebuffer(color_attachments=[self._post_tex])
        self._read_buffer = bytearray(sw * sh * 3)
        self._gl_size = (sw, sh)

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

        active_tex = tex if tex is not None else self._white_tex
        if active_tex is not None:
            active_tex.use(location=0)
            self._set_uniform(active_prog, "u_tex", 0)

        data_len = len(raw_bytes)
        if data_len > self._stream_vbo_capacity:
            self._allocate_stream_vbo(data_len)

        self._stream_vbo.write(raw_bytes)
        vert_count = data_len // _VERTEX_STRIDE_BYTES
        if self._scene_stream_vao is not None and vert_count > 0:
            self._scene_stream_vao.render(moderngl.TRIANGLES, vertices=vert_count)

    def _get_opaque_world_bytes(self, world: WorldConstruct, cam_x: float, elapsed: float) -> bytes:
        anim_bucket = int(elapsed * 20.0)
        key = (id(world), world.mode, len(world.platforms), len(world.props), round(cam_x, 3), anim_bucket)
        if key != self._cached_opaque_key:
            self._cached_opaque_key = key
            self._cached_opaque_bytes = build_opaque_world_vertices(world, cam_x, elapsed)
        return self._cached_opaque_bytes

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

    def render_to_texture(self, bounds: Tuple[int, int], world: WorldConstruct, camera: Camera25D, elapsed: float) -> Optional[Any]:
        """Merender 2.5D world ke GPU texture (_post_tex) tanpa readback CPU."""
        self._sync_shared_context()
        if not self.is_active or self._gl_ctx is None:
            return None

        sw, sh = max(1, bounds[0]), max(1, bounds[1])
        self.ensure_fbos((sw, sh))

        theme = world.theme
        atmo = world.atmosphere if isinstance(world.atmosphere, dict) else {}
        raw_sun = atmo.get("SunDirection", (0.38, 0.82, 0.43))
        sun_dir = (float(raw_sun[0]), float(raw_sun[1]), float(raw_sun[2]))
        raw_sb_col = atmo.get("SunbeamColor", (1.0, 0.89, 0.66))
        sb_col = (float(raw_sb_col[0]), float(raw_sb_col[1]), float(raw_sb_col[2]))

        opaque_bytes = self._get_opaque_world_bytes(world, camera.x, elapsed)

        # PASS 1: Main 2.5D Scene
        self._scene_fbo.use()
        self._gl_ctx.scissor = None
        self._gl_ctx.viewport = (0, 0, sw, sh)
        self._gl_ctx.clear(*theme.fog_color, 1.0, depth=1.0)
        self._render_skybox(world, camera, sw / sh, elapsed)

        self._gl_ctx.enable(moderngl.DEPTH_TEST | moderngl.BLEND)
        self._gl_ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA)
        self._gl_ctx.depth_mask = True

        mvp = camera.build_view_proj_matrix(sw / sh)
        if "u_mvp" in self._scene_prog:
            self._scene_prog["u_mvp"].write(struct.pack("16f", *mvp))

        self._set_uniform(self._scene_prog, "u_fog_color", theme.fog_color)
        self._set_uniform(self._scene_prog, "u_fog_density", theme.fog_density)
        self._set_uniform(self._scene_prog, "u_sun_dir", sun_dir)
        self._set_uniform(self._scene_prog, "u_light_pos", (camera.x * 0.65, theme.ring_center_y + 0.65, -4.5))
        self._set_uniform(self._scene_prog, "u_light_color", theme.ring_color_inner)
        self._set_uniform(self._scene_prog, "u_time", elapsed)

        self.draw_batch(opaque_bytes, tex=None)

        self._gl_ctx.depth_mask = False
        render_transparent_billboards(world, elapsed, self.draw_batch, self.get_sprite_texture, self._scene_prog)
        self._gl_ctx.depth_mask = True

        # PASS 2: Lightweight Bloom + Sunbeam + Vignette
        self._post_fbo.use()
        self._gl_ctx.disable(moderngl.DEPTH_TEST)
        self._scene_tex.use(location=0)
        self._set_uniform(self._post_prog, "u_scene", 0)
        self._set_uniform(self._post_prog, "u_time", elapsed)
        self._set_uniform(self._post_prog, "u_resolution", (float(sw), float(sh)))
        self._set_uniform(self._post_prog, "u_bloom_threshold", theme.bloom_threshold)
        self._set_uniform(self._post_prog, "u_bloom_intensity", theme.bloom_intensity)
        self._set_uniform(self._post_prog, "u_sunbeam_intensity", theme.sunbeam_intensity)
        self._set_uniform(self._post_prog, "u_sunbeam_color", sb_col)
        self._post_vao.render(moderngl.TRIANGLES)

        # Kembalikan framebuffer default agar GLRenderer tetap sinkron
        self._gl_ctx.screen.use()
        return self._post_tex

    def render_frame(self, surf: pygame.Surface, bounds: Tuple[int, int], world: WorldConstruct, camera: Camera25D, elapsed: float):
        sw, sh = max(1, bounds[0]), max(1, bounds[1])
        post_tex = self.render_to_texture((sw, sh), world, camera, elapsed)
        if post_tex is None:
            return

        # Jalur Zero-Copy GPU: langsung gambar ke batch GLRenderer tanpa glReadPixels
        active_gl = get_active_gl_renderer()
        if active_gl is not None and not self._owns_context and (surf.get_flags() & pygame.SRCALPHA):
            active_gl.draw_texture(post_tex, 0, 0, sw, sh)
            return

        # Jalur fallback jika dipakai pada surface CPU / standalone
        if self._read_buffer is not None and hasattr(self._post_fbo, "read_into"):
            self._post_fbo.read_into(self._read_buffer, components=3, alignment=1)
            gl_surf = pygame.image.frombuffer(self._read_buffer, (sw, sh), "RGB")
        else:
            pixels = self._post_fbo.read(components=3, alignment=1)
            gl_surf = pygame.image.frombuffer(pixels, (sw, sh), "RGB")

        surf.blit(gl_surf, (0, 0))