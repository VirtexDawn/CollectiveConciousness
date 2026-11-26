from __future__ import annotations

from collections import OrderedDict
from typing import List, Tuple
from ..WorldConstruct import StageProp, SubdividedQuad


def _shade_rgb(col: Tuple[float, float, float], factor: float) -> Tuple[float, float, float]:
    return (
        max(0.0, min(1.0, col[0] * factor)),
        max(0.0, min(1.0, col[1] * factor)),
        max(0.0, min(1.0, col[2] * factor)),
    )


def _blend_rgb(
    c1: Tuple[float, float, float],
    c2: Tuple[float, float, float],
    t: float,
) -> Tuple[float, float, float]:
    u = max(0.0, min(1.0, t))
    inv = 1.0 - u
    return (
        c1[0] * inv + c2[0] * u,
        c1[1] * inv + c2[1] * u,
        c1[2] * inv + c2[2] * u,
    )


class PropSubdivider:
    """
    Mesin pre-baking subdivisi geometri 2.5D dengan LRU cache deterministik.
    Menghasilkan sub-quad realistis (lipatan kain banner bertingkat, kolom berulir,
    brazier berlapis, obelisk ber-rune, kaca patri berbingkai, balustrade, dan archway)
    tanpa alokasi memori pada loop render per frame.
    """

    MAX_CACHE_ENTRIES: int = 256
    _CACHE: OrderedDict[Tuple, Tuple[SubdividedQuad, ...]] = OrderedDict()

    @classmethod
    def clear_cache(cls):
        cls._CACHE.clear()

    @classmethod
    def bake_prop(
        cls,
        prop: StageProp,
        subdiv_x: int = 0,
        subdiv_y: int = 0,
    ) -> StageProp:
        ptype = prop.prop_type.lower()
        sx, sy = cls._resolve_default_subdivisions(ptype, subdiv_x, subdiv_y)
        prop.subdiv_x = sx
        prop.subdiv_y = sy

        key = (
            ptype,
            prop.style,
            round(prop.width, 3),
            round(prop.height, 3),
            prop.color_primary,
            prop.color_secondary,
            prop.glow_color,
            sx,
            sy,
        )
        cached = cls._CACHE.get(key)
        if cached is not None:
            cls._CACHE.move_to_end(key)
            prop.sub_quads = cached
            return prop

        quads = cls._build_quads(prop, ptype, sx, sy)
        cls._CACHE[key] = quads
        if len(cls._CACHE) > cls.MAX_CACHE_ENTRIES:
            cls._CACHE.popitem(last=False)

        prop.sub_quads = quads
        return prop

    @staticmethod
    def _resolve_default_subdivisions(ptype: str, sx: int, sy: int) -> Tuple[int, int]:
        if sx > 0 and sy > 0:
            return (min(8, sx), min(14, sy))
        if ptype == "banner":
            return (3, 7)
        if ptype == "pillar":
            return (3, 5)
        if ptype == "brazier":
            return (3, 4)
        if ptype == "obelisk":
            return (2, 5)
        if ptype == "stained_glass":
            return (3, 4)
        if ptype == "balustrade":
            return (6, 3)
        if ptype == "archway":
            return (3, 5)
        if ptype == "chandelier":
            return (3, 3)
        return (1, 1)

    @classmethod
    def _build_quads(
        cls,
        prop: StageProp,
        ptype: str,
        sx: int,
        sy: int,
    ) -> Tuple[SubdividedQuad, ...]:
        if ptype == "banner":
            return tuple(cls._bake_banner(prop, sx, sy))
        if ptype == "pillar":
            return tuple(cls._bake_pillar(prop, sx, sy))
        if ptype == "brazier":
            return tuple(cls._bake_brazier(prop))
        if ptype == "obelisk":
            return tuple(cls._bake_obelisk(prop))
        if ptype == "stained_glass":
            return tuple(cls._bake_stained_glass(prop, sx, sy))
        if ptype == "balustrade":
            return tuple(cls._bake_balustrade(prop, sx))
        if ptype == "archway":
            return tuple(cls._bake_archway(prop))
        if ptype == "chandelier":
            return tuple(cls._bake_chandelier(prop))
        return ()

    # --------------------------------------------------------------------------
    # 1. SUBDIVIDED BANNER (SILK FOLDS + SWALLOWTAIL HEM + WAVE PROPAGATION)
    # --------------------------------------------------------------------------
    @staticmethod
    def _bake_banner(prop: StageProp, sx: int, sy: int) -> List[SubdividedQuad]:
        quads: List[SubdividedQuad] = []
        w = prop.width
        h = prop.height
        hw = w * 0.5
        c_cloth = prop.color_primary
        c_trim = prop.color_secondary

        # A. Top Mounting Bracket & Ornamental Crossbar (Rigid: sway = 0)
        rod_h = max(0.055, h * 0.028)
        rod_hw = hw * 1.18
        quads.append(
            SubdividedQuad(
                x0=-rod_hw, y0=h - rod_h, x1=rod_hw, y1=h,
                z_off=0.02, color=_shade_rgb(c_trim, 0.88), part_tag="banner_rod",
            )
        )
        # Left & Right Gold Finials
        fin_w = max(0.06, w * 0.09)
        fin_h = rod_h * 1.45
        for sign in (-1.0, 1.0):
            fx0 = sign * rod_hw if sign > 0 else (sign * rod_hw - fin_w)
            quads.append(
                SubdividedQuad(
                    x0=fx0, y0=h - fin_h * 0.85, x1=fx0 + fin_w, y1=h + fin_h * 0.15,
                    z_off=0.025, color=_shade_rgb(c_trim, 1.12), part_tag="banner_finial",
                )
            )

        # B. Subdivided Cloth Strips (Top -> Bottom Traveling Wave + 3D Fold Shading)
        cloth_top = h - rod_h
        cloth_h = max(0.2, cloth_top)
        cols = max(3, sx)
        rows = max(5, sy)
        row_h = cloth_h / rows
        fold_shades = (0.84, 1.04, 0.88) if cols == 3 else tuple(
            0.86 + 0.18 * (1.0 - abs((c / max(1, cols - 1)) * 2.0 - 1.0)) for c in range(cols)
        )

        mid_row = rows // 2
        for r in range(rows):
            # v_top = 0 at crossbar, v_bot = 1 at bottom hem
            v_top = r / rows
            v_bot = (r + 1) / rows
            y_hi = cloth_top - r * row_h
            y_lo = cloth_top - (r + 1) * row_h

            # Quadratic sway weight so top is pinned and bottom ripples freely
            sway_t = v_top ** 1.45
            sway_b = v_bot ** 1.45
            phase_t = v_top * 2.45
            phase_b = v_bot * 2.45
            z_rip = 0.028 * sway_b

            # Taper hem slightly on bottom 2 rows for royal pennant silhouette
            taper_top = 1.0 - max(0.0, (v_top - 0.72) * 0.58)
            taper_bot = 1.0 - max(0.0, (v_bot - 0.72) * 0.58)
            eff_hw = hw * ((taper_top + taper_bot) * 0.5)
            col_w = (eff_hw * 2.0) / cols

            # Subtle vertical ambient occlusion near top rod & warm rim near bottom
            vert_shade = 0.88 + 0.14 * v_bot

            for c in range(cols):
                # Swallowtail notch in center column on the very last row
                if r == rows - 1 and cols >= 3 and c == cols // 2:
                    continue

                cx0 = -eff_hw + c * col_w
                cx1 = cx0 + col_w
                col_shade = fold_shades[c % len(fold_shades)] * vert_shade
                seg_color = _shade_rgb(c_cloth, col_shade)

                quads.append(
                    SubdividedQuad(
                        x0=cx0, y0=y_lo, x1=cx1, y1=y_hi,
                        z_off=0.0,
                        color=seg_color,
                        sway_top=sway_t,
                        sway_bot=sway_b,
                        phase_top=phase_t + c * 0.22,
                        phase_bot=phase_b + c * 0.22,
                        z_ripple_amp=z_rip,
                        part_tag="banner_cloth",
                    )
                )

                # Vertical Gold Trim Piping on outer edges
                if c == 0 or c == cols - 1:
                    trim_w = max(0.022, w * 0.055)
                    tx0 = cx0 if c == 0 else (cx1 - trim_w)
                    quads.append(
                        SubdividedQuad(
                            x0=tx0, y0=y_lo, x1=tx0 + trim_w, y1=y_hi,
                            z_off=0.008,
                            color=_shade_rgb(c_trim, 0.96 * vert_shade),
                            sway_top=sway_t,
                            sway_bot=sway_b,
                            phase_top=phase_t + c * 0.22,
                            phase_bot=phase_b + c * 0.22,
                            z_ripple_amp=z_rip,
                            part_tag="banner_trim",
                        )
                    )

            # Central Heraldic Emblem / Medallion at middle row
            if r == mid_row:
                emb_hw = hw * 0.34
                emb_pad = row_h * 0.15
                quads.append(
                    SubdividedQuad(
                        x0=-emb_hw, y0=y_lo + emb_pad, x1=emb_hw, y1=y_hi - emb_pad,
                        z_off=0.014,
                        color=_shade_rgb(c_trim, 1.08),
                        sway_top=sway_t,
                        sway_bot=sway_b,
                        phase_top=phase_t + 0.22,
                        phase_bot=phase_b + 0.22,
                        z_ripple_amp=z_rip,
                        emissive=(prop.style.lower() in ("sovereign", "gold")),
                        part_tag="banner_emblem",
                    )
                )

        return quads

    # --------------------------------------------------------------------------
    # 2. SUBDIVIDED CLASSICAL PILLAR (PLINTH + FLUTED DRUMS + CAPITAL)
    # --------------------------------------------------------------------------
    @staticmethod
    def _bake_pillar(prop: StageProp, sx: int, sy: int) -> List[SubdividedQuad]:
        quads: List[SubdividedQuad] = []
        w = prop.width
        h = prop.height
        hw = w * 0.5
        c_stone = prop.color_primary
        c_shadow = prop.color_secondary
        is_gold_fluted = "gold" in prop.style.lower()

        plinth_h = min(0.36, h * 0.10)
        cap_h = min(0.42, h * 0.12)
        shaft_y0 = plinth_h
        shaft_y1 = max(shaft_y0 + 0.2, h - cap_h)

        # Stepped Plinth Base (2 tiers)
        quads.append(SubdividedQuad(-hw * 1.24, 0.0, hw * 1.24, plinth_h * 0.55, 0.04, _shade_rgb(c_shadow, 0.95), part_tag="pillar_plinth"))
        quads.append(SubdividedQuad(-hw * 1.10, plinth_h * 0.55, hw * 1.10, plinth_h, 0.02, _shade_rgb(c_stone, 0.92), part_tag="pillar_torus"))

        # Fluted Shaft Subdivided into 3 cylindrical shading columns x N drums
        drums = max(3, sy - 2)
        drum_h = (shaft_y1 - shaft_y0) / drums
        cols = max(3, sx)
        col_w = (w * 0.92) / cols
        shades = (0.78, 1.06, 0.82)

        for d in range(drums):
            dy0 = shaft_y0 + d * drum_h
            dy1 = dy0 + drum_h
            for c in range(cols):
                cx0 = -hw * 0.92 + c * col_w
                col_c = _blend_rgb(c_shadow, c_stone, shades[c % 3])
                quads.append(SubdividedQuad(cx0, dy0, cx0 + col_w, dy1, 0.0, col_c, part_tag="pillar_shaft"))
            # Subtle masonry joint seam
            if d < drums - 1:
                quads.append(
                    SubdividedQuad(
                        -hw * 0.94, dy1 - 0.02, hw * 0.94, dy1 + 0.01,
                        0.01, _shade_rgb(c_shadow, 0.72), part_tag="pillar_seam",
                    )
                )

        # Necking Collar + Sculpted Capital
        collar_col = (0.88, 0.70, 0.26) if is_gold_fluted else _shade_rgb(c_stone, 1.12)
        quads.append(SubdividedQuad(-hw * 1.05, shaft_y1, hw * 1.05, shaft_y1 + cap_h * 0.26, 0.02, collar_col, part_tag="pillar_collar"))
        quads.append(SubdividedQuad(-hw * 1.26, shaft_y1 + cap_h * 0.26, hw * 1.26, h, 0.04, _shade_rgb(c_stone, 1.05), part_tag="pillar_capital"))
        return quads

    # --------------------------------------------------------------------------
    # 3. SUBDIVIDED BRAZIER (TRIPOD BASE + RIBBED BOWL + LAYERED FLAMES)
    # --------------------------------------------------------------------------
    @staticmethod
    def _bake_brazier(prop: StageProp) -> List[SubdividedQuad]:
        w = prop.width
        h = prop.height
        hw = w * 0.5
        c_stone = prop.color_primary
        c_gold = prop.color_secondary
        c_fire = prop.glow_color or (1.0, 0.64, 0.20)
        bowl_y0 = h * 0.48
        bowl_y1 = h * 0.72

        return [
            # Stepped Pedestal Base
            SubdividedQuad(-hw * 0.78, 0.0, hw * 0.78, h * 0.16, 0.02, _shade_rgb(c_stone, 0.85), part_tag="brazier_base"),
            SubdividedQuad(-hw * 0.42, h * 0.16, hw * 0.42, bowl_y0, 0.0, _shade_rgb(c_stone, 0.96), part_tag="brazier_stem"),
            # Ribbed Fire Bowl + Gold Rim
            SubdividedQuad(-hw * 0.95, bowl_y0, hw * 0.95, bowl_y1, 0.03, _shade_rgb(c_stone, 0.78), part_tag="brazier_bowl"),
            SubdividedQuad(-hw * 1.02, bowl_y1 - 0.06, hw * 1.02, bowl_y1, 0.04, c_gold, part_tag="brazier_rim"),
            # Glowing Ember Bed + Dual Flickering Flame Tongues
            SubdividedQuad(-hw * 0.78, bowl_y1 - 0.02, hw * 0.78, bowl_y1 + 0.08, 0.02, _shade_rgb(c_fire, 1.15), emissive=True, part_tag="brazier_embers"),
            SubdividedQuad(
                -hw * 0.52, bowl_y1 + 0.04, hw * 0.52, h,
                0.01, c_fire, alpha=0.92,
                sway_top=1.0, sway_bot=0.1, phase_top=0.0, phase_bot=0.4,
                emissive=True, part_tag="brazier_flame_outer",
            ),
            SubdividedQuad(
                -hw * 0.28, bowl_y1 + 0.04, hw * 0.28, h * 0.92,
                0.02, (1.0, 0.92, 0.62), alpha=0.96,
                sway_top=1.25, sway_bot=0.1, phase_top=1.7, phase_bot=0.8,
                emissive=True, part_tag="brazier_flame_core",
            ),
        ]

    # --------------------------------------------------------------------------
    # 4. SUBDIVIDED OBELISK (TIERED BASE + TAPERED RUNE SHAFT + PYRAMIDION)
    # --------------------------------------------------------------------------
    @staticmethod
    def _bake_obelisk(prop: StageProp) -> List[SubdividedQuad]:
        w = prop.width
        h = prop.height
        hw = w * 0.5
        c_stone = prop.color_primary
        c_gold = prop.color_secondary
        c_rune = prop.glow_color or (0.98, 0.80, 0.32)

        base_h = h * 0.14
        apex_y0 = h * 0.84
        return [
            SubdividedQuad(-hw * 1.25, 0.0, hw * 1.25, base_h * 0.55, 0.03, _shade_rgb(c_stone, 0.76), part_tag="obelisk_plinth"),
            SubdividedQuad(-hw * 1.05, base_h * 0.55, hw * 1.05, base_h, 0.02, _shade_rgb(c_stone, 0.90), part_tag="obelisk_subbase"),
            # Lower & Upper Tapered Monolith Shaft
            SubdividedQuad(-hw * 0.88, base_h, hw * 0.88, h * 0.50, 0.0, c_stone, part_tag="obelisk_shaft_low"),
            SubdividedQuad(-hw * 0.74, h * 0.50, hw * 0.74, apex_y0, 0.0, _shade_rgb(c_stone, 1.05), part_tag="obelisk_shaft_high"),
            # Vertical Luminous Astral Rune Channel
            SubdividedQuad(-hw * 0.14, base_h + 0.14, hw * 0.14, apex_y0 - 0.14, 0.015, c_rune, emissive=True, part_tag="obelisk_rune"),
            # Gold Collar + Pyramidion Apex
            SubdividedQuad(-hw * 0.80, apex_y0 - 0.05, hw * 0.80, apex_y0 + 0.03, 0.02, c_gold, part_tag="obelisk_collar"),
            SubdividedQuad(-hw * 0.56, apex_y0 + 0.03, hw * 0.56, h * 0.93, 0.01, _shade_rgb(c_gold, 1.05), emissive=True, part_tag="obelisk_apex_low"),
            SubdividedQuad(-hw * 0.24, h * 0.93, hw * 0.24, h, 0.01, (1.0, 0.94, 0.70), emissive=True, part_tag="obelisk_apex_tip"),
        ]

    # --------------------------------------------------------------------------
    # 5. SUBDIVIDED STAINED GLASS (STONE ARCH + MULLION RIBS + LUMINOUS PANES)
    # --------------------------------------------------------------------------
    @staticmethod
    def _bake_stained_glass(prop: StageProp, sx: int, sy: int) -> List[SubdividedQuad]:
        quads: List[SubdividedQuad] = []
        w = prop.width
        h = prop.height
        hw = w * 0.5
        c1 = prop.color_primary
        c2 = prop.color_secondary
        frame_col = (0.22, 0.22, 0.26)

        # Outer Stone Lancet Frame
        quads.append(SubdividedQuad(-hw, 0.0, hw, h, -0.02, frame_col, part_tag="glass_frame"))

        cols = max(3, sx)
        rows = max(3, sy)
        inner_w = w * 0.84
        inner_h = h * 0.88
        y_start = h * 0.06
        cw = inner_w / cols
        rh = inner_h / rows

        for r in range(rows):
            v = r / max(1, rows - 1)
            py0 = y_start + r * rh + 0.02
            py1 = y_start + (r + 1) * rh - 0.02
            for c in range(cols):
                px0 = -inner_w * 0.5 + c * cw + 0.02
                px1 = px0 + cw - 0.04
                base_col = c1 if ((r + c) % 2 == 0) else c2
                pane_col = _shade_rgb(base_col, 0.82 + 0.28 * v)
                quads.append(
                    SubdividedQuad(
                        px0, py0, px1, py1, 0.0,
                        pane_col, alpha=0.88, emissive=True, part_tag="glass_pane",
                    )
                )

        # Upper Rose Oculus Medallion
        oc_hw = inner_w * 0.28
        oc_y0 = y_start + inner_h * 0.68
        oc_y1 = y_start + inner_h * 0.90
        quads.append(SubdividedQuad(-oc_hw, oc_y0, oc_hw, oc_y1, 0.015, _blend_rgb(c1, (1.0, 0.95, 0.78), 0.45), alpha=0.95, emissive=True, part_tag="glass_rose"))
        return quads

    # --------------------------------------------------------------------------
    # 6. NEW CONSTRUCTION: SUBDIVIDED BALUSTRADE / PARAPET RAILING
    # --------------------------------------------------------------------------
    @staticmethod
    def _bake_balustrade(prop: StageProp, sx: int) -> List[SubdividedQuad]:
        quads: List[SubdividedQuad] = []
        w = prop.width
        h = prop.height
        hw = w * 0.5
        c_stone = prop.color_primary
        c_trim = prop.color_secondary

        rail_h = max(0.08, h * 0.16)
        # Bottom Plinth Rail & Top Coping Rail
        quads.append(SubdividedQuad(-hw, 0.0, hw, rail_h, 0.01, _shade_rgb(c_stone, 0.85), part_tag="balustrade_bot"))
        quads.append(SubdividedQuad(-hw * 1.02, h - rail_h, hw * 1.02, h, 0.02, _shade_rgb(c_trim, 0.95), part_tag="balustrade_top"))

        count = max(3, min(14, int(round(w / 0.55)) if sx <= 3 else sx))
        step = w / count
        bal_hw = min(0.08, step * 0.24)
        for i in range(count):
            bx = -hw + step * (i + 0.5)
            quads.append(
                SubdividedQuad(
                    bx - bal_hw, rail_h, bx + bal_hw, h - rail_h,
                    0.0, _shade_rgb(c_stone, 1.02), part_tag="balustrade_post",
                )
            )
        return quads

    # --------------------------------------------------------------------------
    # 7. NEW CONSTRUCTION: SUBDIVIDED SANCTUM ARCHWAY
    # --------------------------------------------------------------------------
    @staticmethod
    def _bake_archway(prop: StageProp) -> List[SubdividedQuad]:
        w = prop.width
        h = prop.height
        hw = w * 0.5
        c_stone = prop.color_primary
        c_gold = prop.color_secondary
        pier_w = max(0.32, w * 0.22)
        lintel_h = max(0.34, h * 0.14)

        return [
            # Left & Right Stone Piers
            SubdividedQuad(-hw, 0.0, -hw + pier_w, h - lintel_h, 0.0, _shade_rgb(c_stone, 0.92), part_tag="arch_pier_l"),
            SubdividedQuad(hw - pier_w, 0.0, hw, h - lintel_h, 0.0, _shade_rgb(c_stone, 0.92), part_tag="arch_pier_r"),
            # Upper Voussoir Lintel + Gold Keystone
            SubdividedQuad(-hw * 1.06, h - lintel_h, hw * 1.06, h, 0.02, _shade_rgb(c_stone, 1.04), part_tag="arch_lintel"),
            SubdividedQuad(-pier_w * 0.55, h - lintel_h * 1.15, pier_w * 0.55, h + 0.06, 0.03, c_gold, emissive=True, part_tag="arch_keystone"),
        ]

    # --------------------------------------------------------------------------
    # 8. SUBDIVIDED CHANDELIER (CHAIN + GILDED RING + CANDLE EMITTERS)
    # --------------------------------------------------------------------------
    @staticmethod
    def _bake_chandelier(prop: StageProp) -> List[SubdividedQuad]:
        w = prop.width
        h = prop.height
        hw = w * 0.5
        c_gold = prop.color_primary
        c_light = prop.glow_color or prop.color_secondary
        ring_y = h * 0.24

        return [
            SubdividedQuad(-0.025, ring_y, 0.025, h, 0.0, _shade_rgb(c_gold, 0.72), sway_top=0.15, sway_bot=0.85, part_tag="chandelier_chain"),
            SubdividedQuad(-hw, ring_y - 0.07, hw, ring_y + 0.05, 0.02, c_gold, sway_top=0.85, sway_bot=1.0, part_tag="chandelier_ring"),
            SubdividedQuad(-hw * 0.72, ring_y + 0.05, -hw * 0.48, ring_y + 0.20, 0.02, c_light, sway_top=0.85, sway_bot=1.0, emissive=True, part_tag="chandelier_candle_l"),
            SubdividedQuad(-0.07, ring_y + 0.05, 0.07, ring_y + 0.24, 0.02, (1.0, 0.94, 0.72), sway_top=0.85, sway_bot=1.0, emissive=True, part_tag="chandelier_candle_c"),
            SubdividedQuad(hw * 0.48, ring_y + 0.05, hw * 0.72, ring_y + 0.20, 0.02, c_light, sway_top=0.85, sway_bot=1.0, emissive=True, part_tag="chandelier_candle_r"),
        ]