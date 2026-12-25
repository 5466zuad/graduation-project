# -*- coding: utf-8 -*-
"""
基于PLC和组态王的花园浇灌控制系统 —— 标准 A3 电气原理图生成引擎
同时输出：
  1. AutoCAD R12 (AC1009, ANSI_936/GBK) 标准 .dxf 文件（1:1 mm，EPLAN 2024 / AutoCAD 2025 直接导入）
  2. 高清矢量 .svg 文件（白底工程图，坐标与 DXF 100% 一致）
  3. 电气原理图总览_可打印PDF.html（A3 横向分页，浏览器 Ctrl+P 一键导出工程 PDF）
  4. EPLAN_Parts_BOM.csv & EPLAN_Terminal_List.csv（EPLAN 部件与端子排辅助导入数据）
仅使用 Python 3.12 标准库。
"""

import os
import math
import csv
import html

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
W, H = 420.0, 297.0  # 标准 A3 横向图幅 (mm)

# 图层颜色定义: (ACI颜色号, SVG颜色, SVG线宽mm, 线型)
LAYERS = {
    '0_FRAME':    (7, '#111111', 0.35, 'CONTINUOUS'),
    '0_GRID':     (8, '#777777', 0.18, 'CONTINUOUS'),
    '1_POWER_AC': (1, '#C62828', 0.45, 'CONTINUOUS'),
    '2_CTRL_24V': (5, '#1565C0', 0.30, 'CONTINUOUS'),
    '3_PLC_BOX':  (7, '#1B2631', 0.35, 'CONTINUOUS'),
    '4_SYMBOLS':  (7, '#111111', 0.30, 'CONTINUOUS'),
    '5_TEXT':     (7, '#111111', 0.22, 'CONTINUOUS'),
    '6_WIRENO':   (4, '#00838F', 0.20, 'CONTINUOUS'),
    '7_PE':       (3, '#2E7D32', 0.30, 'DASHED'),
    '8_DASH':     (8, '#555555', 0.22, 'DASHED'),
}


class Canvas:
    """统一矢量画布：左下角(0,0)到右上角(420,297)，同时导出 R12 DXF 与 SVG"""

    def __init__(self, page_no: int, title: str, drawing_no: str):
        self.page_no = page_no
        self.title = title
        self.drawing_no = drawing_no
        self.dxf_entities = []
        self.svg_elems = []
        self._draw_a3_frame_and_title()

    def _linfo(self, layer: str):
        return LAYERS.get(layer, LAYERS['4_SYMBOLS'])

    def line(self, x1, y1, x2, y2, layer='4_SYMBOLS', lw=None, dashed=False):
        aci, col, dlw, ltype = self._linfo(layer)
        if dashed:
            ltype = 'DASHED'
        w = lw if lw is not None else dlw
        # DXF LINE
        self.dxf_entities.append(
            f"0\nLINE\n8\n{layer}\n6\n{ltype}\n62\n{aci}\n"
            f"10\n{x1:.3f}\n20\n{y1:.3f}\n30\n0.0\n"
            f"11\n{x2:.3f}\n21\n{y2:.3f}\n31\n0.0\n"
        )
        # SVG LINE (y 翻转)
        da = ' stroke-dasharray="2.5,1.5"' if ltype == 'DASHED' else ''
        self.svg_elems.append(
            f'<line x1="{x1:.2f}" y1="{H - y1:.2f}" x2="{x2:.2f}" y2="{H - y2:.2f}" '
            f'stroke="{col}" stroke-width="{w:.2f}" stroke-linecap="round"{da}/>'
        )

    def polyline(self, pts, layer='4_SYMBOLS', lw=None, dashed=False, closed=False):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], layer, lw, dashed)
        if closed and len(pts) > 2:
            self.line(pts[-1][0], pts[-1][1], pts[0][0], pts[0][1], layer, lw, dashed)

    def rect(self, x, y, w, h, layer='4_SYMBOLS', lw=None, dashed=False, fill=None):
        if fill:
            self.svg_elems.append(
                f'<rect x="{x:.2f}" y="{H - (y + h):.2f}" width="{w:.2f}" height="{h:.2f}" '
                f'fill="{fill}" stroke="none"/>'
            )
        self.polyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], layer, lw, dashed, closed=True)

    def plc_box(self, x, y, w, h, top_pins=(), bot_pins=(), lw=0.48, fill='#F9FBFD', pr=1.0):
        """PLC 模块外框：在上下边缘所有引脚圆圈 (半径 pr) 处自动断开边线，避免 DXF 线框穿圆心"""
        if fill:
            self.svg_elems.append(
                f'<rect x="{x:.2f}" y="{H - (y + h):.2f}" width="{w:.2f}" height="{h:.2f}" '
                f'fill="{fill}" stroke="none"/>'
            )
        self.line(x, y, x, y + h, '3_PLC_BOX', lw=lw)
        self.line(x + w, y, x + w, y + h, '3_PLC_BOX', lw=lw)
        for yy, pins in ((y + h, top_pins), (y, bot_pins)):
            cur = x
            for px in sorted(pins):
                if px - pr > cur + 0.05:
                    self.line(cur, yy, px - pr, yy, '3_PLC_BOX', lw=lw)
                cur = max(cur, px + pr)
            if x + w > cur + 0.05:
                self.line(cur, yy, x + w, yy, '3_PLC_BOX', lw=lw)

    def circle(self, cx, cy, r, layer='4_SYMBOLS', lw=None, fill=None, dashed=False):
        aci, col, dlw, ltype = self._linfo(layer)
        if dashed:
            ltype = 'DASHED'
        w = lw if lw is not None else dlw
        self.dxf_entities.append(
            f"0\nCIRCLE\n8\n{layer}\n6\n{ltype}\n62\n{aci}\n"
            f"10\n{cx:.3f}\n20\n{cy:.3f}\n30\n0.0\n40\n{r:.3f}\n"
        )
        fstr = fill if fill else 'none'
        da = ' stroke-dasharray="2.5,1.5"' if ltype == 'DASHED' else ''
        self.svg_elems.append(
            f'<circle cx="{cx:.2f}" cy="{H - cy:.2f}" r="{r:.2f}" '
            f'fill="{fstr}" stroke="{col}" stroke-width="{w:.2f}"{da}/>'
        )

    def arc(self, cx, cy, r, a1_deg, a2_deg, layer='4_SYMBOLS', lw=None):
        aci, col, dlw, ltype = self._linfo(layer)
        w = lw if lw is not None else dlw
        self.dxf_entities.append(
            f"0\nARC\n8\n{layer}\n6\n{ltype}\n62\n{aci}\n"
            f"10\n{cx:.3f}\n20\n{cy:.3f}\n30\n0.0\n40\n{r:.3f}\n"
            f"50\n{a1_deg:.2f}\n51\n{a2_deg:.2f}\n"
        )
        # SVG 弧近似折线（稳定兼容任何缩放）
        pts = []
        a1, a2 = a1_deg, a2_deg
        while a2 < a1:
            a2 += 360.0
        steps = max(8, int((a2 - a1) / 10.0))
        for i in range(steps + 1):
            ang = math.radians(a1 + (a2 - a1) * i / steps)
            pts.append(f"{cx + r * math.cos(ang):.2f},{H - (cy + r * math.sin(ang)):.2f}")
        self.svg_elems.append(
            f'<polyline points="{" ".join(pts)}" fill="none" stroke="{col}" stroke-width="{w:.2f}"/>'
        )

    def dot(self, x, y, layer='2_CTRL_24V', r=0.65):
        aci, col, _, _ = self._linfo(layer)
        # DXF 用同心小圆模拟实心焊点，确保 R12 100%兼容
        self.circle(x, y, r, layer, lw=0.30, fill=col)
        self.circle(x, y, r * 0.45, layer, lw=0.30, fill=col)

    @staticmethod
    def _measure_text_w(s: str, h: float) -> float:
        w = 0.0
        for ch in s:
            code = ord(ch)
            if code > 127:
                if ch in '→≈≤≥±×÷°²³~':
                    w += 0.80 * h
                else:
                    w += 1.00 * h
            elif ch in ' 1Il.,:;/|()[]!\'':
                w += 0.40 * h
            elif ('A' <= ch <= 'Z') or ch in '%@MW':
                w += 0.68 * h
            else:
                w += 0.58 * h
        return w

    def text(self, x, y, s, h=2.8, layer='5_TEXT', align='L', valign='B', color=None, bold=False, rot=0.0):
        aci, col, _, _ = self._linfo(layer)
        if color:
            col = color
        s_clean = str(s).replace('\n', ' ')
        # 预计算精确左基线起点，直接输出纯 10/20 标准 R12 TEXT（不含 72/73 非法/易失效对齐码，确保 CAD/EPLAN 100% 零偏移）
        tw = self._measure_text_w(s_clean, h)
        if abs(rot - 90.0) < 1.0:
            x_dxf = x + (h * 0.38 if valign == 'M' else 0.0)
            y_dxf = y + (0.0 if align == 'L' else (-tw / 2.0 if align == 'C' else -tw))
        else:
            dx = 0.0 if align == 'L' else (-tw / 2.0 if align == 'C' else -tw)
            dy = 0.0 if valign == 'B' else (-h * 0.38 if valign == 'M' else -h * 0.86)
            x_dxf = x + dx
            y_dxf = y + dy
        self.dxf_entities.append(
            f"0\nTEXT\n8\n{layer}\n62\n{aci}\n7\nHZ\n"
            f"10\n{x_dxf:.3f}\n20\n{y_dxf:.3f}\n30\n0.0\n40\n{h:.2f}\n50\n{rot:.1f}\n1\n{s_clean}\n"
        )
        anchor = {'L': 'start', 'C': 'middle', 'R': 'end'}.get(align, 'start')
        svg_y = H - y
        if valign == 'M':
            dy_attr = ' dominant-baseline="central"'
        elif valign == 'T':
            dy_attr = ' dominant-baseline="hanging"'
        else:
            dy_attr = ''
        fw = ' font-weight="bold"' if bold else ''
        tr = f' transform="rotate({-rot:.1f} {x:.2f} {svg_y:.2f})"' if abs(rot) > 0.1 else ''
        esc = html.escape(s_clean)
        self.svg_elems.append(
            f'<text x="{x:.2f}" y="{svg_y:.2f}" font-size="{h * 1.18:.2f}" '
            f'fill="{col}" text-anchor="{anchor}"{dy_attr}{fw}{tr} '
            f'font-family="Microsoft YaHei, SimHei, sans-serif">{esc}</text>'
        )

    def _draw_a3_frame_and_title(self):
        # 外图框 420x297，内图框 左25 上5 右5 下5 -> (25,5)到(415,292)
        self.rect(0, 0, W, H, '0_GRID', lw=0.20)
        self.rect(25, 5, 390, 287, '0_FRAME', lw=0.50)
        # 分区格线：外框内缩5mm分区带
        # 水平 8 区 (25..415) -> 390/8 = 48.75mm
        for i in range(1, 8):
            xi = 25 + i * 48.75
            self.line(xi, 292, xi, 295.5, '0_GRID', lw=0.20)
            self.line(xi, 5, xi, 1.5, '0_GRID', lw=0.20)
        for i in range(8):
            xm = 25 + (i + 0.5) * 48.75
            self.text(xm, 293.5, str(i + 1), h=2.2, layer='0_GRID', align='C', valign='M')
            self.text(xm, 3.0, str(i + 1), h=2.2, layer='0_GRID', align='C', valign='M')
        # 垂直 6 区 A..F (5..292) -> 287/6 = 47.83mm
        rows = ['A', 'B', 'C', 'D', 'E', 'F']
        for i in range(1, 6):
            yi = 292 - i * (287.0 / 6.0)
            self.line(21, yi, 25, yi, '0_GRID', lw=0.20)
            self.line(415, yi, 418.5, yi, '0_GRID', lw=0.20)
        for i, lb in enumerate(rows):
            ym = 292 - (i + 0.5) * (287.0 / 6.0)
            self.text(23, ym, lb, h=2.2, layer='0_GRID', align='C', valign='M')
            self.text(417, ym, lb, h=2.2, layer='0_GRID', align='C', valign='M')

        # 国标右下角标题栏：x=[265..415] (宽150), y=[5..41] (高36)
        tx, ty, tw, th = 265, 5, 150, 36
        self.rect(tx, ty, tw, th, '0_FRAME', lw=0.45, fill='#FAFAFA')
        # 横线
        self.line(tx, ty + 9, tx + tw, ty + 9, '0_FRAME', lw=0.25)
        self.line(tx, ty + 18, tx + tw, ty + 18, '0_FRAME', lw=0.25)
        self.line(tx, ty + 27, tx + tw, ty + 27, '0_FRAME', lw=0.25)
        # 竖线
        self.line(tx + 22, ty, tx + 22, ty + 27, '0_FRAME', lw=0.25)
        self.line(tx + 62, ty, tx + 62, ty + 27, '0_FRAME', lw=0.25)
        self.line(tx + 84, ty, tx + 84, ty + 27, '0_FRAME', lw=0.25)
        self.line(tx + 122, ty, tx + 122, ty + 18, '0_FRAME', lw=0.25)

        self.text(tx + 75, ty + 31.5, '基于PLC和组态王的花园浇灌控制系统设计', h=3.4, align='C', valign='M', bold=True)
        self.text(tx + 11, ty + 22.5, '图  名', h=2.5, align='C', valign='M')
        title_h = min(2.5, round(30.5 / self._measure_text_w(self.title, 1.0), 2))
        self.text(tx + 42, ty + 22.5, self.title, h=title_h, align='C', valign='M', bold=True)
        self.text(tx + 73, ty + 22.5, '图  号', h=2.5, align='C', valign='M')
        self.text(tx + 117, ty + 22.5, self.drawing_no, h=2.6, align='C', valign='M')

        self.text(tx + 11, ty + 13.5, '设  计', h=2.5, align='C', valign='M')
        self.text(tx + 42, ty + 13.5, '赵昌焊 (2023b14053)', h=2.4, align='C', valign='M')
        self.text(tx + 73, ty + 13.5, '指  导', h=2.5, align='C', valign='M')
        self.text(tx + 103, ty + 13.5, '杨启尧', h=2.5, align='C', valign='M')
        self.text(tx + 136, ty + 13.5, '标准: GB/T4728', h=2.2, align='C', valign='M')

        self.text(tx + 11, ty + 4.5, '控  制', h=2.5, align='C', valign='M')
        self.text(tx + 42, ty + 4.5, 'S7-1200 / EPLAN P8', h=2.3, align='C', valign='M')
        self.text(tx + 73, ty + 4.5, '日  期', h=2.5, align='C', valign='M')
        self.text(tx + 103, ty + 4.5, '2026-12', h=2.4, align='C', valign='M')
        self.text(tx + 136, ty + 4.5, f'第 {self.page_no} 页 / 共 6 页', h=2.4, align='C', valign='M')

    # ---------------- 标准 GB/T 4728 电气符号库 ----------------
    def terminal(self, x, y, label='', layer='4_SYMBOLS', lx=2.5, ly=0.0, align='L'):
        self.circle(x, y, 0.85, layer, lw=0.30, fill='#FFFFFF')
        if label:
            self.text(x + lx, y + ly, label, h=2.1, layer='6_WIRENO', align=align, valign='M')

    def vline_terms(self, x, y_top, y_bot, term_ys, layer='2_CTRL_24V', lw=None, r=0.85):
        """带端子断开的竖直导线：在每个端子圆上下自动留出半径 r，避免 DXF 线框穿圆心"""
        ys = sorted(term_ys, reverse=True)
        cur = y_top
        for ty in ys:
            if cur > ty + r:
                self.line(x, cur, x, ty + r, layer, lw=lw)
            cur = ty - r
        if cur > y_bot:
            self.line(x, cur, x, y_bot, layer, lw=lw)

    def ground(self, x, y, layer='7_PE'):
        self.line(x, y, x, y - 3.5, layer, lw=0.32, dashed=False)
        self.line(x - 3.2, y - 3.5, x + 3.2, y - 3.5, layer, lw=0.35, dashed=False)
        self.line(x - 2.1, y - 4.7, x + 2.1, y - 4.7, layer, lw=0.35, dashed=False)
        self.line(x - 1.0, y - 5.9, x + 1.0, y - 5.9, layer, lw=0.35, dashed=False)

    def breaker_2p(self, x1, x2, yc, tag='', spec='', rcd=False, layer='1_POWER_AC'):
        """2极断路器(GB/T 4728.7 无断口画法)，竖直连接 y=yc+6 到 y=yc-6"""
        for x in (x1, x2):
            self.line(x, yc + 6, x, yc + 2.8, layer)
            self.line(x - 1.0, yc + 3.8, x + 1.0, yc + 1.8, layer)  # 断路器静触点X标
            self.line(x + 1.0, yc + 3.8, x - 1.0, yc + 1.8, layer)
            self.line(x, yc - 2.8, x - 2.4, yc + 2.8, layer, lw=0.42)  # 动触点摆杆自下枢纽无缝引出
            self.line(x, yc - 2.8, x, yc - 6, layer)
        # 机械联动虚线
        xm = (x1 + x2) / 2.0
        self.line(x1 - 1.2, yc, x2 - 1.2, yc, '8_DASH', dashed=True)
        if rcd:
            # 零序电流互感器扁椭圆环完整包住 L/N 两极主线
            rx = (x2 - x1) / 2.0 + 3.2
            ry = 1.45
            y_rcd = yc - 4.4
            pts = []
            for i in range(25):
                ang = 2.0 * math.pi * i / 24.0
                pts.append((xm + rx * math.cos(ang), y_rcd + ry * math.sin(ang)))
            self.polyline(pts, layer, lw=0.28)
            self.polyline([(xm - rx, y_rcd), (x1 - 4.5, y_rcd), (x1 - 4.5, yc), (x1 - 1.2, yc)], '8_DASH', dashed=True)
        if tag:
            self.text(x1 - 6.2, yc + 1.6, tag, h=2.6, align='R', valign='M', bold=True)
        if spec:
            self.text(x1 - 6.2, yc - 2.0, spec, h=2.0, align='R', valign='M')

    def contactor_2p(self, x1, x2, yc, tag='', spec='', layer='1_POWER_AC'):
        for x in (x1, x2):
            self.line(x, yc + 6, x, yc + 2.8, layer)
            self.line(x, yc - 2.8, x - 2.3, yc + 2.8, layer, lw=0.40)
            self.line(x, yc - 2.8, x, yc - 6, layer)
        self.line(x1 - 1.15, yc, x2 - 1.15, yc, '8_DASH', dashed=True)
        if tag:
            self.text(x1 - 6.2, yc + 1.6, tag, h=2.6, align='R', valign='M', bold=True)
        if spec:
            self.text(x1 - 6.2, yc - 2.0, spec, h=2.0, align='R', valign='M')

    def thermal_2p(self, x1, x2, yc, tag='', spec='', layer='1_POWER_AC'):
        for x in (x1, x2):
            self.line(x, yc + 6, x, yc + 3, layer)
            self.polyline([(x, yc + 3), (x - 1.8, yc + 3), (x - 1.8, yc + 1), (x + 1.8, yc + 1),
                           (x + 1.8, yc - 1), (x - 1.8, yc - 1), (x - 1.8, yc - 3), (x, yc - 3)], layer)
            self.line(x, yc - 3, x, yc - 6, layer)
        self.line(x1, yc, x2, yc, '8_DASH', dashed=True)
        if tag:
            self.text(x1 - 6.0, yc + 1.5, tag, h=2.6, align='R', valign='M', bold=True)
        if spec:
            self.text(x1 - 6.0, yc - 2.0, spec, h=2.0, align='R', valign='M')

    def fuse_v(self, x, yc, tag='', spec='', layer='2_CTRL_24V'):
        self.line(x, yc + 6, x, yc - 6, layer)
        self.rect(x - 1.8, yc - 4.0, 3.6, 8.0, layer, fill=None)
        if tag:
            self.text(x + 2.8, yc + 1.5, tag, h=2.4, align='L', valign='M', bold=True)
        if spec:
            self.text(x + 2.8, yc - 1.8, spec, h=1.9, align='L', valign='M')

    def contact_v(self, x, yc, nc=False, kind='NO', tag='', pin1='', pin2='', layer='2_CTRL_24V'):
        """垂直放置触点：y=yc+6 到 y=yc-6"""
        self.line(x, yc + 6, x, yc + 2.8, layer)
        self.line(x, yc - 2.8, x, yc - 6, layer)
        if nc:
            self.line(x, yc + 2.8, x + 2.0, yc + 2.8, layer)
            self.line(x + 1.4, yc + 3.4, x - 0.6, yc - 2.8, layer, lw=0.38)
        else:
            self.line(x - 2.2, yc + 2.6, x, yc - 2.8, layer, lw=0.38)
        # 操纵机构小标识
        if kind == 'PB_NO':
            self.line(x - 4.5, yc, x - 1.1, yc, '8_DASH', dashed=True)
            self.polyline([(x - 4.5, yc + 1.8), (x - 5.5, yc + 1.8), (x - 5.5, yc - 1.8), (x - 4.5, yc - 1.8)], '4_SYMBOLS')
        elif kind == 'PB_NC':
            self.line(x - 4.5, yc, x + 0.4, yc, '8_DASH', dashed=True)
            self.polyline([(x - 4.5, yc + 1.8), (x - 5.5, yc + 1.8), (x - 5.5, yc - 1.8), (x - 4.5, yc - 1.8)], '4_SYMBOLS')
        elif kind == 'ESTOP':
            self.line(x - 4.5, yc, x + 0.4, yc, '8_DASH', dashed=True)
            self.arc(x - 4.5, yc, 2.2, 90, 270, '1_POWER_AC', lw=0.38)
            self.line(x - 4.5, yc + 2.2, x - 4.5, yc - 2.2, '1_POWER_AC', lw=0.38)
        elif kind == 'SEL':
            self.line(x - 4.5, yc, x - 1.1, yc, '8_DASH', dashed=True)
            self.polyline([(x - 5.5, yc + 1.5), (x - 4.5, yc), (x - 5.5, yc - 1.5)], '4_SYMBOLS')
        elif kind == 'FLOAT':
            self.line(x - 4.2, yc, x - 1.1, yc, '8_DASH', dashed=True)
            self.circle(x - 5.5, yc, 1.3, '4_SYMBOLS')
        if pin1:
            self.text(x + 1.5, yc + 4.3, pin1, h=1.8, layer='6_WIRENO', align='L', valign='M')
        if pin2:
            self.text(x + 1.5, yc - 4.3, pin2, h=1.8, layer='6_WIRENO', align='L', valign='M')
        if tag:
            self.text(x - 6.8 if kind != 'NO' and kind != 'NC' else x - 3.2, yc, tag, h=2.3, align='R', valign='M', bold=True)

    def contact_h(self, xc, y, nc=False, tag='', pin1='', pin2='', layer='2_CTRL_24V'):
        """水平放置触点：x=xc-6 到 x=xc+6"""
        self.line(xc - 6, y, xc - 2.8, y, layer)
        self.line(xc + 2.8, y, xc + 6, y, layer)
        if nc:
            self.line(xc + 2.8, y, xc + 2.8, y + 2.0, layer)
            self.line(xc + 3.4, y + 1.4, xc - 2.8, y - 0.6, layer, lw=0.38)
        else:
            self.line(xc - 2.8, y, xc + 2.6, y + 2.2, layer, lw=0.38)
        if pin1:
            self.text(xc - 4.2, y + 2.0, pin1, h=1.8, layer='6_WIRENO', align='C', valign='B')
        if pin2:
            self.text(xc + 4.2, y + 2.0, pin2, h=1.8, layer='6_WIRENO', align='C', valign='B')
        if tag:
            self.text(xc, y - 2.8, tag, h=2.2, align='C', valign='T', bold=True)

    def coil_v(self, x, yc, tag='', desc='', layer='2_CTRL_24V', text_side='R'):
        """垂直继电器/接触器线圈：y=yc+6 到 y=yc-6"""
        self.line(x, yc + 6, x, yc + 3.0, layer)
        self.line(x, yc - 3.0, x, yc - 6, layer)
        self.rect(x - 4.0, yc - 3.0, 8.0, 6.0, '4_SYMBOLS', fill='#FFFFFF')
        self.text(x + 1.2, yc + 4.5, 'A1', h=1.7, layer='6_WIRENO', align='L', valign='M')
        self.text(x + 1.2, yc - 4.5, 'A2', h=1.7, layer='6_WIRENO', align='L', valign='M')
        if tag:
            self.text(x, yc, tag, h=2.3, align='C', valign='M', bold=True)
        if desc:
            if text_side == 'L':
                self.text(x - 5.2, yc, desc, h=2.0, align='R', valign='M')
            else:
                self.text(x + 5.0, yc, desc, h=2.0, align='L', valign='M')

    def lamp_v(self, x, yc, tag='', desc='', layer='2_CTRL_24V'):
        self.line(x, yc + 6, x, yc + 3.2, layer)
        self.line(x, yc - 3.2, x, yc - 6, layer)
        self.circle(x, yc, 3.2, '4_SYMBOLS', fill='#FFFFFF')
        d = 3.2 * 0.707
        self.line(x - d, yc - d, x + d, yc + d, '4_SYMBOLS')
        self.line(x - d, yc + d, x + d, yc - d, '4_SYMBOLS')
        if tag:
            self.text(x + 4.2, yc + 1.2, tag, h=2.3, align='L', valign='M', bold=True)
        if desc:
            self.text(x + 4.2, yc - 1.5, desc, h=2.0, align='L', valign='M')

    def buzzer_v(self, x, yc, tag='', desc='', layer='2_CTRL_24V'):
        """国标 GB/T 4728.8 蜂鸣器：矩形主体 + 左侧朝外鼓出半圆发音碗"""
        self.line(x, yc + 6, x, yc + 3.0, layer)
        self.line(x, yc - 3.0, x, yc - 6, layer)
        self.rect(x - 2.5, yc - 3.0, 5.0, 6.0, '4_SYMBOLS', fill='#FFFFFF')
        self.arc(x - 2.5, yc, 2.3, 90, 270, '4_SYMBOLS')
        if tag:
            self.text(x + 3.8, yc + 1.2, tag, h=2.3, align='L', valign='M', bold=True)
        if desc:
            self.text(x + 3.8, yc - 1.5, desc, h=2.0, align='L', valign='M')

    def valve_v(self, x, yc, tag='', desc='', layer='2_CTRL_24V', text_side='R'):
        """电磁阀符号：电磁线圈+阀体"""
        self.line(x, yc + 7, x, yc + 3.5, layer)
        self.line(x, yc - 3.5, x, yc - 7, layer)
        self.rect(x - 4.0, yc - 3.5, 8.0, 7.0, '4_SYMBOLS', fill='#FFFFFF')
        self.line(x - 4.0, yc - 3.5, x + 4.0, yc + 3.5, '4_SYMBOLS')
        # 左侧阀体三角形领结
        self.line(x - 4.0, yc, x - 6.5, yc, '8_DASH', dashed=True)
        self.polyline([(x - 9.5, yc + 2.5), (x - 6.5, yc - 2.5), (x - 9.5, yc - 2.5), (x - 6.5, yc + 2.5)], '4_SYMBOLS', closed=True)
        if text_side == 'L':
            if tag:
                self.text(x - 11.0, yc + 1.6, tag, h=2.4, align='R', valign='M', bold=True)
            if desc:
                self.text(x - 11.0, yc - 1.6, desc, h=1.9, align='R', valign='M')
        else:
            if tag:
                self.text(x + 5.0, yc + 1.5, tag, h=2.4, align='L', valign='M', bold=True)
            if desc:
                self.text(x + 5.0, yc - 1.5, desc, h=1.9, align='L', valign='M')

    def freewheel_diode(self, x_coil, y_top, y_bot, tag='', layer='2_CTRL_24V'):
        """在 x_coil 右侧紧凑并联反向续流二极管 (阴极接正 y_top, 阳极接负 y_bot)"""
        xd = x_coil + 10.5
        ym = (y_top + y_bot) / 2.0
        self.line(x_coil, y_top, xd, y_top, layer)
        self.line(x_coil, y_bot, xd, y_bot, layer)
        self.dot(x_coil, y_top, layer)
        self.dot(x_coil, y_bot, layer)
        self.line(xd, y_top, xd, ym + 1.7, layer)
        self.line(xd, ym - 1.7, xd, y_bot, layer)
        # 阴极横杠在上方
        self.line(xd - 1.7, ym + 1.7, xd + 1.7, ym + 1.7, '4_SYMBOLS', lw=0.38)
        # 三角尖向上
        self.polyline([(xd - 1.7, ym - 1.5), (xd + 1.7, ym - 1.5), (xd, ym + 1.7)], '4_SYMBOLS', closed=True)
        if tag:
            self.text(xd + 2.2, ym + 0.9, tag, h=1.9, align='L', valign='M')
            self.text(xd + 2.2, ym - 1.3, '1N4007', h=1.7, align='L', valign='M')

    def shield_ring(self, x1, x2, y, pe_x=None):
        """屏蔽层虚线椭圆环并引出至 PE"""
        xm = (x1 + x2) / 2.0
        rx = (x2 - x1) / 2.0 + 1.5
        # 画上下半椭圆近似
        pts_top = []
        pts_bot = []
        for i in range(17):
            ang = math.pi * i / 16.0
            px = xm + rx * math.cos(ang)
            py1 = y + 2.0 * math.sin(ang)
            py2 = y - 2.0 * math.sin(ang)
            pts_top.append((px, py1))
            pts_bot.append((px, py2))
        self.polyline(pts_top, '7_PE', dashed=True)
        self.polyline(pts_bot, '7_PE', dashed=True)
        if pe_x is not None:
            self.line(x2 + 1.5, y, pe_x, y, '7_PE', dashed=True)
            self.dot(pe_x, y, '7_PE')

    def save(self, basename: str):
        dxf_path = os.path.join(OUT_DIR, f"{basename}.dxf")
        svg_path = os.path.join(OUT_DIR, f"{basename}.svg")

        # 1. 写 AutoCAD R12 DXF (GBK 编码)
        dxf_layers = []
        for lname, (aci, _, _, ltype) in LAYERS.items():
            dxf_layers.append(
                f"0\nLAYER\n2\n{lname}\n70\n0\n62\n{aci}\n6\n{ltype}\n"
            )
        dxf_content = (
            "0\nSECTION\n2\nHEADER\n"
            "9\n$ACADVER\n1\nAC1009\n"
            "9\n$DWGCODEPAGE\n3\nANSI_936\n"
            "9\n$INSUNITS\n70\n4\n"
            "9\n$LIMMIN\n10\n0.0\n20\n0.0\n"
            "9\n$LIMMAX\n10\n420.0\n20\n297.0\n"
            "0\nENDSEC\n"
            "0\nSECTION\n2\nTABLES\n"
            "0\nTABLE\n2\nLTYPE\n70\n2\n"
            "0\nLTYPE\n2\nCONTINUOUS\n70\n0\n3\nSolid line\n72\n65\n73\n0\n40\n0.0\n"
            "0\nLTYPE\n2\nDASHED\n70\n0\n3\nDashed __ __ __\n72\n65\n73\n2\n40\n4.0\n49\n2.5\n49\n-1.5\n"
            "0\nENDTAB\n"
            f"0\nTABLE\n2\nLAYER\n70\n{len(LAYERS)}\n" + "".join(dxf_layers) + "0\nENDTAB\n"
            "0\nTABLE\n2\nSTYLE\n70\n1\n"
            "0\nSTYLE\n2\nHZ\n70\n0\n40\n0.0\n41\n1.0\n50\n0.0\n71\n0\n42\n3.0\n3\ntxt\n4\nhztxt\n"
            "0\nENDTAB\n"
            "0\nENDSEC\n"
            "0\nSECTION\n2\nENTITIES\n" + "".join(self.dxf_entities) + "0\nENDSEC\n0\nEOF\n"
        )
        with open(dxf_path, 'w', encoding='gbk', errors='replace') as f:
            f.write(dxf_content)

        # 2. 写矢量 SVG
        svg_content = (
            f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="420mm" height="297mm">\n'
            f'<rect x="0" y="0" width="{W}" height="{H}" fill="#FFFFFF"/>\n'
            + "\n".join(self.svg_elems) + "\n</svg>\n"
        )
        with open(svg_path, 'w', encoding='utf-8') as f:
            f.write(svg_content)
        return dxf_path, svg_path


# =====================================================================
# 图纸 1: 系统总体拓扑与网络架构图
# =====================================================================
def draw_page1():
    c = Canvas(1, '系统总体拓扑与网络架构图', 'EPLAN-01')
    # 三层分区框
    c.rect(35, 212, 370, 68, '8_DASH', dashed=True, fill='#F4F8FB')
    c.text(40, 274, '一、上位机监控层 (组态王 KingView 7.5，52点数据监控)', h=3.4, bold=True, color='#1565C0')

    c.rect(35, 118, 370, 82, '8_DASH', dashed=True, fill='#F8FAF4')
    c.text(40, 194, '二、PLC 控制与低压配电层 (核心控制柜)', h=3.4, bold=True, color='#2E7D32')

    c.rect(35, 46, 370, 62, '8_DASH', dashed=True, fill='#FFFBF4')
    c.text(40, 102, '三、现场传感器与执行器层 (3 分区花园灌区)', h=3.4, bold=True, color='#C62828')

    # 监控层方框
    c.rect(145, 224, 150, 40, '3_PLC_BOX', lw=0.45, fill='#FFFFFF')
    c.text(220, 255, '上位监控计算机 (-PC)', h=3.4, align='C', bold=True)
    c.text(220, 246, '运行组态王 KingView (HMI_DB DB1)', h=2.6, align='C')
    c.text(220, 238, 'IP: 192.168.0.10 / PUT-GET S7协议', h=2.5, align='C', color='#1565C0')
    c.text(220, 230, '功能: 流程动画 / 参数 / 报警 / 曲线 / 报表', h=2.3, align='C')

    # PROFINET 连接线
    c.line(220, 224, 220, 186, '2_CTRL_24V', lw=0.55)
    c.text(225, 206, 'PROFINET 以太网 (TCP/IP S7协议, 192.168.0.1)', h=2.6, align='L', color='#1565C0', bold=True)

    # 控制层方框：左侧电源保护，中间CPU，右侧SM1231，最右继电器接触器
    c.rect(45, 130, 78, 56, '1_POWER_AC', lw=0.40, fill='#FFFFFF')
    c.text(84, 178, '配电与直流电源', h=3.0, align='C', bold=True, color='#C62828')
    c.text(84, 168, 'QF0: NXBLE-32 C16 30mA', h=2.3, align='C')
    c.text(84, 160, 'QF1: NXB-63 D10 (水泵)', h=2.3, align='C')
    c.text(84, 152, 'QF2: NXB-63 C6  (电源)', h=2.3, align='C')
    c.text(84, 144, 'U1: NDR-240-24 (24V 10A)', h=2.3, align='C')
    c.text(84, 136, 'FU1(2A)+FU2(3A) 速断分路', h=2.2, align='C')

    c.rect(140, 130, 130, 56, '3_PLC_BOX', lw=0.48, fill='#FFFFFF')
    c.text(205, 178, '西门子 S7-1200 PLC (-K1)', h=3.2, align='C', bold=True)
    c.text(205, 169, 'CPU 1214C DC/DC/DC (6ES7 214-1AG40-0XB0)', h=2.4, align='C')
    c.text(205, 160, '14DI (用9点:%I0.0~%I1.0, 余35.7%)', h=2.3, align='C')
    c.text(205, 152, '10DO (用7点:%Q0.0~%Q0.6, 余30.0%)', h=2.3, align='C')
    c.text(205, 144, '2AI 0-10V (AI0=%IW64 接压力)', h=2.3, align='C')
    c.text(205, 136, '内置 Sim_Mode 仿真 + 滞环轮灌算法', h=2.3, align='C', color='#1565C0')

    c.rect(282, 130, 112, 56, '3_PLC_BOX', lw=0.40, fill='#FFFFFF')
    c.text(338, 178, '模拟量扩展模块 (-K2)', h=3.0, align='C', bold=True)
    c.text(338, 169, 'SM1231 AI4 (6ES7 231-4HD32-0XB0)', h=2.3, align='C')
    c.text(338, 160, 'CH0~CH2 (%IW96~100): 4-20mA 湿度x3', h=2.2, align='C')
    c.text(338, 152, 'CH3 (%IW102): 4-20mA 环境温度', h=2.2, align='C')
    c.text(338, 144, '硬安全链: FR1(95-96)+SB3(2NC)+KA1', h=2.2, align='C', color='#C62828')
    c.text(338, 136, '无模块兼容: Sim_Mode=1 可直接演示', h=2.1, align='C', color='#2E7D32')

    # 控制层横向连线
    c.line(123, 158, 140, 158, '2_CTRL_24V', lw=0.45)
    c.line(270, 158, 282, 158, '3_PLC_BOX', lw=0.60)

    # 现场层 4 个方块
    boxes = [
        (45, 54, 78, '面板按钮与状态指示', 'SB1启动/SB2停/SB3双常闭急停', 'SA1手自动/SB4复位', 'HL1运行/HL2故障/HA1蜂鸣'),
        (132, 54, 86, '水泵动力与总管监测', 'M1 单相增压泵 0.75kW (5.46A)', 'KM1(DC24V)+FR1(5.5A) 驱动', 'BP1 压力(0-10V) + SL1 液位'),
        (227, 54, 82, '3 分区电磁阀执行', 'YV1~YV3 (DC24V 18W DN25)', 'KA2~KA4 继电器隔离驱动', 'VD1~VD3 (1N4007) 续流保护'),
        (318, 54, 76, '环境与土壤湿度传感', 'BM1~BM3: FDR 4-20mA (IP68)', 'BT1: PT100 温度 4-20mA', 'BR1: 雨滴开关 + RVVP屏蔽'),
    ]
    for bx, by, bw, t1, t2, t3, t4 in boxes:
        c.rect(bx, by, bw, 42, '4_SYMBOLS', lw=0.35, fill='#FFFFFF')
        cx = bx + bw / 2.0
        c.text(cx, by + 35, t1, h=2.7, align='C', bold=True)
        c.text(cx, by + 25, t2, h=2.1, align='C')
        c.text(cx, by + 16, t3, h=2.1, align='C')
        c.text(cx, by + 7, t4, h=2.1, align='C')

    # 控制层到现场层连线 (第一框接入点走 x=114 绕开左侧分区标题文字)
    c.line(165, 130, 165, 112, '2_CTRL_24V', lw=0.4)
    c.line(165, 112, 114, 112, '2_CTRL_24V', lw=0.4)
    c.line(114, 112, 114, 96, '2_CTRL_24V', lw=0.4)

    c.line(84, 130, 84, 115, '1_POWER_AC', lw=0.45)
    c.line(84, 115, 175, 115, '1_POWER_AC', lw=0.45)
    c.line(175, 115, 175, 96, '1_POWER_AC', lw=0.45)

    c.line(245, 130, 245, 112, '2_CTRL_24V', lw=0.4)
    c.line(245, 112, 268, 112, '2_CTRL_24V', lw=0.4)
    c.line(268, 112, 268, 96, '2_CTRL_24V', lw=0.4)

    c.line(356, 130, 356, 96, '7_PE', lw=0.4)

    c.text(40, 24, '设计要点：1) 同一时间仅开 1 个分区电磁阀轮灌，水泵功率由 2.2kW 降至 0.75kW；'
                   '2) 全控制与安全联锁采用 DC24V SELV 安全电压，强弱电完全隔离。', h=2.4)
    return c.save('01_System_Topology')


# =====================================================================
# 图纸 2: 主电路与控制电源配电原理图
# =====================================================================
def draw_page2():
    c = Canvas(2, '主电路与控制电源配电原理图', 'EPLAN-02')

    # 顶部交流电源进线 L / N / PE
    c.text(38, 272, 'AC220V / 50Hz', h=3.0, color='#C62828', bold=True)
    c.text(38, 265, 'L', h=2.8, color='#C62828', bold=True)
    c.text(38, 255, 'N', h=2.8, color='#1565C0', bold=True)
    c.text(38, 245, 'PE', h=2.8, color='#2E7D32', bold=True)

    c.line(48, 265, 63.15, 265, '1_POWER_AC', lw=0.50)
    c.line(64.85, 265, 390, 265, '1_POWER_AC', lw=0.50)
    c.line(48, 255, 63.15, 255, '2_CTRL_24V', lw=0.50)
    c.line(64.85, 255, 390, 255, '2_CTRL_24V', lw=0.50)
    c.line(48, 245, 63.15, 245, '7_PE', lw=0.45, dashed=True)
    c.line(64.85, 245, 390, 245, '7_PE', lw=0.45, dashed=True)

    # X0 进线端子
    c.terminal(64, 265, 'X0:L', ly=3.0, lx=0, align='C')
    c.terminal(64, 255, 'X0:N', ly=3.0, lx=0, align='C')
    c.terminal(64, 245, 'X0:PE', ly=3.0, lx=0, align='C')

    # 总漏电保护 QF0
    qx1, qx2 = 112, 134
    c.dot(qx1, 265, '1_POWER_AC')
    c.dot(qx2, 255, '2_CTRL_24V')
    c.line(qx1, 265, qx1, 232, '1_POWER_AC')
    c.line(qx2, 255, qx2, 232, '2_CTRL_24V')
    c.breaker_2p(qx1, qx2, 226, 'QF0', 'NXBLE-32 2P C16 30mA', rcd=True, layer='1_POWER_AC')
    # QF0 出线总母线
    c.line(qx1, 220, qx1, 206, '1_POWER_AC')
    c.line(qx2, 220, qx2, 198, '2_CTRL_24V')
    c.line(qx1, 206, 280, 206, '1_POWER_AC', lw=0.45)
    c.line(qx2, 198, 302, 198, '2_CTRL_24V', lw=0.45)
    c.text(184, 208.5, 'L1 (经QF0漏保, BVR 2.5mm²)', h=2.1, layer='6_WIRENO')
    c.text(184, 200.5, 'N1 (经QF0漏保, BVR 2.5mm²)', h=2.1, layer='6_WIRENO')

    # -------- 左侧支路 1: 水泵主回路 --------
    mx1, mx2 = 150, 176
    c.dot(mx1, 206, '1_POWER_AC')
    c.dot(mx2, 198, '2_CTRL_24V')
    c.line(mx1, 206, mx1, 186, '1_POWER_AC')
    c.line(mx2, 198, mx2, 186, '2_CTRL_24V')

    c.breaker_2p(mx1, mx2, 180, 'QF1', 'NXB-63 2P D10 (动力曲线)', layer='1_POWER_AC')
    c.line(mx1, 174, mx1, 158, '1_POWER_AC')
    c.line(mx2, 174, mx2, 158, '2_CTRL_24V')
    c.text(mx1 - 2, 166, 'L11', h=2.0, layer='6_WIRENO', align='R')
    c.text(mx2 + 2, 166, 'N11', h=2.0, layer='6_WIRENO', align='L')

    c.contactor_2p(mx1, mx2, 152, 'KM1', 'NC1-1210Z (DC24V线圈)', layer='1_POWER_AC')
    c.line(mx1, 146, mx1, 130, '1_POWER_AC')
    c.line(mx2, 146, mx2, 130, '2_CTRL_24V')
    c.text(mx1 - 2, 138, 'L12', h=2.0, layer='6_WIRENO', align='R')
    c.text(mx2 + 2, 138, 'N12', h=2.0, layer='6_WIRENO', align='L')

    c.thermal_2p(mx1, mx2, 124, 'FR1', 'NR2-25 (4-6A,整定5.5A)', layer='1_POWER_AC')
    c.vline_terms(mx1, 118, 95, [102], '1_POWER_AC')
    c.vline_terms(mx2, 118, 95, [102], '2_CTRL_24V')
    c.terminal(mx1, 102, 'X0:1', lx=-2.5, align='R')
    c.terminal(mx2, 102, 'X0:2', lx=2.5, align='L')
    c.text(mx1 - 2, 96, 'U11', h=2.1, layer='6_WIRENO', align='R')
    c.text(mx2 + 2, 96, 'V11', h=2.1, layer='6_WIRENO', align='L')

    # 单相水泵电机 M1 (引线精确停在圆周 y=78+sqrt(121-36)=87.22，不戳入圆内)
    mcx, mcy = 163.0, 78
    m_top_y = mcy + math.sqrt(11.0 * 11.0 - 6.0 * 6.0)
    c.line(mx1, 95, mcx - 6, m_top_y, '1_POWER_AC')
    c.line(mx2, 95, mcx + 6, m_top_y, '2_CTRL_24V')
    c.circle(mcx, mcy, 11.0, '4_SYMBOLS', lw=0.45, fill='#FFFFFF')
    c.text(mcx, mcy + 2.5, 'M1', h=3.6, align='C', bold=True)
    c.text(mcx, mcy - 3.5, '1~ AC220V', h=2.4, align='C')
    c.text(mcx + 14, mcy + 3, '单相增压水泵', h=2.6, align='L', bold=True)
    c.text(mcx + 14, mcy - 2, '0.75kW, In≈5.46A', h=2.3, align='L')
    c.text(mcx + 14, mcy - 7, 'H=28m, Q=2.5m³/h', h=2.2, align='L')
    # 电机 PE 接地 (不穿端子圆心)
    c.line(mcx, mcy - 11, mcx, 62.85, '7_PE', dashed=True)
    c.line(mcx, 61.15, mcx, 56, '7_PE', dashed=True)
    c.terminal(mcx, 62, 'X0:PE', lx=2.5, align='L')
    c.ground(mcx, 56)

    # -------- 右侧支路 2: DC24V 控制电源 --------
    px1, px2 = 280, 302
    c.dot(px1, 206, '1_POWER_AC')
    c.dot(px2, 198, '2_CTRL_24V')
    c.line(px1, 206, px1, 186, '1_POWER_AC')
    c.line(px2, 198, px2, 186, '1_POWER_AC')
    c.breaker_2p(px1, px2, 180, 'QF2', 'NXB-63 2P C6 (控制)', layer='1_POWER_AC')
    c.line(px1, 174, px1, 152, '1_POWER_AC')
    c.line(px2, 174, px2, 152, '1_POWER_AC')

    # 开关电源 U1 (NDR-240-24)
    c.rect(262, 118, 76, 34, '3_PLC_BOX', lw=0.45, fill='#F8FBFF')
    c.text(300, 145, 'U1: 明纬 NDR-240-24', h=2.8, align='C', bold=True)
    c.text(300, 137, 'AC 220V → DC 24V / 10A (240W)', h=2.2, align='C')
    c.text(300, 129, '短路限流>11A > 4×In(FU2) 速断配合', h=2.0, align='C', color='#2E7D32')
    c.text(px1, 149, 'L', h=2.0, align='C')
    c.text(px2, 149, 'N', h=2.0, align='C')
    c.text(324, 149, 'PE', h=2.0, align='C')
    c.line(324, 152, 324, 245, '7_PE', dashed=True)
    c.dot(324, 245, '7_PE')

    c.text(276, 121, '+V', h=2.1, align='C', color='#C62828', bold=True)
    c.text(324, 121, '-V', h=2.1, align='C', color='#1565C0', bold=True)

    # 输出快熔熔断器 FU1 (2A 逻辑控制) & FU2 (3A 执行功率)
    c.line(276, 118, 276, 106, '2_CTRL_24V')
    c.line(276, 106, 250, 106, '2_CTRL_24V')
    c.line(276, 106, 298, 106, '2_CTRL_24V')
    c.dot(276, 106, '2_CTRL_24V')

    c.fuse_v(250, 92, 'FU1', 'RT28N 2A (逻辑<1A)')
    c.line(250, 106, 250, 98, '2_CTRL_24V')
    c.line(250, 86, 250, 76, '2_CTRL_24V')
    c.line(250, 76, 396, 76, '2_CTRL_24V', lw=0.45)
    c.text(394, 78.5, '+24V_C (去 EPLAN-03/04/05 PLC/传感/联锁)', h=2.2, align='R', color='#1565C0', bold=True)

    c.fuse_v(298, 92, 'FU2', 'RT28N 3A (阀回路)')
    c.line(298, 106, 298, 98, '2_CTRL_24V')
    c.line(298, 86, 298, 66, '2_CTRL_24V')
    c.line(298, 66, 396, 66, '2_CTRL_24V', lw=0.45)
    c.text(394, 68.5, '+24V_P (去 EPLAN-04 DO与户外电磁阀)', h=2.2, align='R', color='#1565C0', bold=True)

    c.line(324, 118, 324, 56, '2_CTRL_24V')
    c.line(324, 56, 396, 56, '2_CTRL_24V', lw=0.45)
    c.text(394, 58.5, '0V (直流公共负极, 去 EPLAN-03/04/05)', h=2.2, align='R', color='#1565C0', bold=True)

    c.text(38, 16, '说明：1) 总进线 BVR 2.5mm²，水泵及电源分支 BVR 1.5mm²，PE 线 BVR 2.5mm²；2) FU1(2A)+FU2(3A)≤0.5In(U1)，确保短路毫秒级选择性速断。', h=2.3)
    return c.save('02_Main_Power_Circuit')


# =====================================================================
# 图纸 3: PLC 数字量输入 (DI) 接线原理图
# =====================================================================
def draw_page3():
    c = Canvas(3, 'PLC 数字量输入 (DI) 接线原理图', 'EPLAN-03')

    # 顶部母线 +24V_C (y=270) 与 底部对称母线 0V (y=60)
    c.line(35, 270, 398, 270, '2_CTRL_24V', lw=0.50)
    c.text(37, 273, '+24V_C (来自 EPLAN-02 FU1 2A)', h=2.5, color='#1565C0', bold=True)
    c.line(35, 60, 398, 60, '2_CTRL_24V', lw=0.50)
    c.text(82, 62.5, '0V (直流公共负极)', h=2.5, color='#1565C0', bold=True)

    # PLC CPU 方框 (-K1) 收紧高度消除空洞 y=[86..140]，左侧独立划分电源区 (x=35..86)
    px0, py0, pw, ph = 35, 86, 363, 54
    c.plc_box(px0, py0, pw, ph,
              top_pins=[46, 104, 136, 168, 200, 232, 264, 296, 328, 360, 385],
              bot_pins=[46, 60, 74], lw=0.48, fill='#F9FBFD')
    c.line(86, py0, 86, py0 + ph, '8_DASH', dashed=True)
    c.text(60.5, py0 + 27, 'CPU供电', h=2.1, align='C', bold=True, color='#555555')
    c.text(60.5, py0 + 19, 'DC 24V', h=1.9, align='C', color='#1565C0')
    c.text(242, py0 + 23, '-K1 : 西门子 S7-1200 CPU 1214C DC/DC/DC (6ES7 214-1AG40-0XB0)', h=3.0, align='C', bold=True)
    c.text(242, py0 + 14.5, '数字量输入单元 (24VDC 源型输入：1M 接 0V，高电平有效；共14点，已用9点，余5点)', h=2.25, align='C')
    c.text(242, py0 + 6.5, '以太网口 PROFINET X1 (192.168.0.1) —— 允许 PUT/GET 远程通信', h=2.15, align='C', color='#1565C0')

    # CPU 电源引脚集中在左侧电源区 (x=46, 60, 74)，不与右侧 DI 信号列交错
    pwr_pins = [(46, 'L+', True), (46, 'M', False), (60, 'PE', 'PE'), (74, '1M', False)]
    for x, lbl, kind in pwr_pins:
        if kind is True:
            c.circle(x, py0 + ph, 1.0, '3_PLC_BOX', fill='#FFFFFF')
            c.text(x, py0 + ph - 4.0, lbl, h=2.2, align='C', bold=True)
            c.line(x, py0 + ph + 1, x, 270, '2_CTRL_24V')
            c.dot(x, 270, '2_CTRL_24V')
        elif kind is False:
            c.circle(x, py0, 1.0, '3_PLC_BOX', fill='#FFFFFF')
            c.text(x, py0 + 3.2, lbl, h=2.0, align='C', bold=True)
            c.line(x, py0 - 1, x, 60, '2_CTRL_24V')
            c.dot(x, 60, '2_CTRL_24V')
        else:
            c.circle(x, py0, 1.0, '3_PLC_BOX', fill='#FFFFFF')
            c.text(x, py0 + 3.2, 'PE', h=2.0, align='C', bold=True)
            c.line(x, py0 - 1, x, 49, '7_PE', dashed=True)
            c.ground(x, 49)

    # 9 路 DI 输入列均衡排布 (x 从 104 起，步距 32)
    di_items = [
        (104, '.0', '%I0.0', 'SB_Start',  'SB1',        'PB_NO', False, '启动按钮',   'DI00', '13', '14', False),
        (136, '.1', '%I0.1', 'SB_Stop',   'SB2',        'PB_NC', True,  '停止(常闭)', 'DI01', '11', '12', False),
        (168, '.2', '%I0.2', 'SB_EStop',  'SB3(1/2)',   'ESTOP', True,  '急停第1组',  'DI02', '11', '12', False),
        (200, '.3', '%I0.3', 'SA_Auto',   'SA1',        'SEL',   False, '手/自动开关','DI03', '13', '14', False),
        (232, '.4', '%I0.4', 'FR_Pump',   'FR1',        'NC',    True,  '泵过载常闭', 'DI04', '95', '96', False),
        (264, '.5', '%I0.5', 'LS_TankOK', 'SL1',        'FLOAT', False, '液位(有水闭)','DI05', '1',  '2',  'X1:1-2'),
        (296, '.6', '%I0.6', 'RS_Rain',   'BR1',        'ACTIVE_RAIN', False, '有源雨滴', 'DI06', '3', '4', 'X1:3-4'),
        (328, '.7', '%I0.7', 'KM1_FB',    'KM1',        'NO',    False, '接触器反馈', 'DI07', '13', '14', False),
        (360, '1.0','%I1.0', 'SB_Reset',  'SB4',        'PB_NO', False, '故障复位',   'DI10', '13', '14', False),
    ]

    for x, pin_lbl, addr, sym, tag, kind, nc, desc, wno, p1, p2, term in di_items:
        c.dot(x, 270, '2_CTRL_24V')
        if kind == 'ACTIVE_RAIN':
            # 有源防凝露雨滴传感器模块框 (含 24V/0V 供电 X1:3, X1:5 及常开触点输出 X1:4)
            c.vline_terms(x, 270, 223, [245], '2_CTRL_24V')
            c.terminal(x, 245, 'X1:3', lx=-2.0, align='R')
            c.rect(x - 11, 197, 24, 26, '4_SYMBOLS', lw=0.36, fill='#FFFFFF')
            c.text(x + 1, 217.5, 'BR1(24V)', h=2.0, align='C', valign='M', bold=True)
            c.line(x, 213, x, 210, '2_CTRL_24V')
            c.line(x - 1.8, 210, x, 205, '2_CTRL_24V', lw=0.35)
            c.line(x, 205, x, 197, '2_CTRL_24V')
            c.text(x - 8.5, 220, 'V+', h=1.6, color='#C62828')
            c.text(x + 5.5, 220, '0V', h=1.6, color='#1565C0')
            c.text(x - 8.5, 200, 'NO', h=1.6, color='#1565C0')
            # 右上角 0V 供电端子 X1:5 接 0V 电位连接点
            x0v = x + 9.0
            c.vline_terms(x0v, 256, 223, [245], '2_CTRL_24V')
            c.terminal(x0v, 245, 'X1:5', lx=1.8, align='L')
            c.line(x0v - 2.2, 256, x0v + 2.2, 256, '2_CTRL_24V', lw=0.45)
            c.text(x0v, 259.0, '0V', h=1.8, color='#1565C0', align='C', bold=True)
            # 输出经 X1:4 进 %I0.6
            c.vline_terms(x, 197, py0 + ph + 1, [182], '2_CTRL_24V')
            c.terminal(x, 182, 'X1:4', lx=2.0, align='L')
        elif term:
            t1 = term.split(':')[0] + ':' + term.split(':')[1].split('-')[0]
            t2 = term.split(':')[0] + ':' + term.split(':')[1].split('-')[1]
            c.vline_terms(x, 270, 216, [245], '2_CTRL_24V')
            c.terminal(x, 245, t1, lx=2.0)
            c.contact_v(x, 210, nc=nc, kind=kind, tag=tag, pin1=p1, pin2=p2)
            c.vline_terms(x, 204, py0 + ph + 1, [182], '2_CTRL_24V')
            c.terminal(x, 182, t2, lx=2.0)
        else:
            c.line(x, 270, x, 216, '2_CTRL_24V')
            c.contact_v(x, 210, nc=nc, kind=kind, tag=tag, pin1=p1, pin2=p2)
            c.line(x, 204, x, py0 + ph + 1, '2_CTRL_24V')

        c.text(x + 1.5, 165, wno, h=2.0, layer='6_WIRENO', align='L')

        # 特殊标注：DI04 采用紧凑中断点旗标引去 EPLAN-04
        if wno == 'DI04':
            c.dot(x, 184, '2_CTRL_24V')
            c.line(x, 184, x - 5.5, 184, '1_POWER_AC', lw=0.4)
            c.polyline([(x - 5.5, 185.3), (x - 8.0, 184.0), (x - 5.5, 182.7)], '1_POWER_AC', lw=0.35, closed=True)
            c.text(x - 8.8, 185.6, '/EPLAN-04', h=1.75, color='#C62828', align='R', valign='M', bold=True)
            c.text(x - 8.8, 182.2, '硬联锁链', h=1.65, color='#C62828', align='R', valign='M')

        # PLC 引脚圆圈及内部注释
        c.circle(x, py0 + ph, 1.0, '3_PLC_BOX', fill='#FFFFFF')
        c.text(x, py0 + ph - 4.0, pin_lbl, h=2.1, align='C', bold=True)
        c.text(x, py0 + ph - 9.0, addr, h=2.0, align='C', color='#1565C0')
        c.text(x, py0 + ph - 14.5, sym, h=1.8, align='C')
        c.text(x, py0 + ph - 20.5, desc, h=1.8, align='C', color='#444444')

    # 预留输入点示意
    c.circle(385, py0 + ph, 1.0, '3_PLC_BOX', fill='#FFFFFF')
    c.text(385, py0 + ph - 4.0, '.1~.5', h=2.0, align='C')
    c.text(385, py0 + ph - 10.0, '备用(5点)', h=1.9, align='C', color='#666666')

    c.text(38, 20, '关键安全说明：1) SB2、SB3、FR1、SL1 均采用失效安全逻辑(断线=0=停止/故障)；'
                   '2) 急停 SB3 与过载 FR1 独立进 PLC 点，报警字互不混淆。', h=2.4)
    return c.save('03_PLC_DI_Wiring')


# =====================================================================
# 图纸 4: PLC 数字量输出 (DO) 及硬件联锁驱动原理图
# =====================================================================
def draw_page4():
    c = Canvas(4, 'PLC 数字量输出 (DO) 及联锁驱动图', 'EPLAN-04')

    # 上半部分：PLC DO 驱动继电器线圈与指示灯 (y=158..272)
    c.line(35, 274, 395, 274, '2_CTRL_24V', lw=0.45)
    c.text(37, 277, '+24V_P (来自 EPLAN-02 FU2 3A)', h=2.4, color='#1565C0', bold=True)

    c.plc_box(35, 224, 360, 42,
              top_pins=[55],
              bot_pins=[75, 100, 145, 190, 235, 280, 325, 368], lw=0.45, fill='#F9FBFD')
    c.text(215, 256, '-K1 : CPU 1214C 数字量输出单元 (24VDC 晶体管输出，单点最大 0.5A；已用 7 点，余 3 点)', h=2.8, align='C', bold=True)

    # 3L+ / 3M 引脚
    c.circle(55, 266, 1.0, '3_PLC_BOX', fill='#FFFFFF')
    c.text(55, 261, '3L+', h=2.2, align='C', bold=True)
    c.line(55, 267, 55, 274, '2_CTRL_24V')
    c.dot(55, 274, '2_CTRL_24V')

    c.circle(75, 224, 1.0, '3_PLC_BOX', fill='#FFFFFF')
    c.text(75, 228, '3M', h=2.2, align='C', bold=True)
    c.line(75, 223, 75, 162, '2_CTRL_24V')
    c.line(75, 162, 395, 162, '2_CTRL_24V', lw=0.45)
    c.text(38, 164.5, '0V (控制负极)', h=2.3, color='#1565C0', bold=True)

    do_items = [
        (100, '.0', '%Q0.0', 'KM_Pump',  'COIL',   'KA1', '水泵继电器',   'DO00'),
        (145, '.1', '%Q0.1', 'YV_Zone1', 'COIL',   'KA2', '1区阀继电器',  'DO01'),
        (190, '.2', '%Q0.2', 'YV_Zone2', 'COIL',   'KA3', '2区阀继电器',  'DO02'),
        (235, '.3', '%Q0.3', 'YV_Zone3', 'COIL',   'KA4', '3区阀继电器',  'DO03'),
        (280, '.4', '%Q0.4', 'HL_Run',   'LAMP',   'HL1', '运行绿灯',     'DO04'),
        (325, '.5', '%Q0.5', 'HL_Fault', 'LAMP',   'HL2', '故障红灯',     'DO05'),
        (368, '.6', '%Q0.6', 'HA_Alarm', 'BUZZER', 'HA1', '报警蜂鸣器',   'DO06'),
    ]
    for x, pin, addr, sym, kind, tag, desc, wno in do_items:
        c.circle(x, 224, 1.0, '3_PLC_BOX', fill='#FFFFFF')
        c.text(x, 230, pin, h=2.1, align='C', bold=True)
        c.text(x, 237, addr, h=2.0, align='C', color='#1565C0')
        c.text(x, 244, sym, h=1.9, align='C')

        c.line(x, 223, x, 198, '2_CTRL_24V')
        c.text(x + 1.5, 212, wno, h=1.9, layer='6_WIRENO')
        if kind == 'COIL':
            c.coil_v(x, 192, tag=tag, desc=desc)
        elif kind == 'LAMP':
            c.lamp_v(x, 192, tag=tag, desc=desc)
        else:
            c.buzzer_v(x, 192, tag=tag, desc=desc)
        c.line(x, 186, x, 162, '2_CTRL_24V')
        c.dot(x, 162, '2_CTRL_24V')

    # -------- 下半部分：受控功率驱动回路 + 硬联锁链 (y=50..150) --------
    c.text(37, 148, '二、继电器触点驱动与硬件安全联锁回路 (左：+24V_C 柜内硬联锁；右：+24V_P 户外电磁阀功率分路)', h=2.8, bold=True, color='#C62828')

    # 右侧电磁阀功率母线 +24V_P (仅覆盖右侧电磁阀区 x=162..395，消除左半段悬空光杆) 与公共 0V
    c.line(152, 142, 152, 58, '8_DASH', dashed=True)
    c.line(164, 138, 395, 138, '2_CTRL_24V', lw=0.45)
    c.text(166, 140.5, '+24V_P (来自 FU2 3A 阀功率支路)', h=2.3, color='#1565C0', bold=True)
    c.line(35, 56, 395, 56, '2_CTRL_24V', lw=0.45)
    c.text(37, 58.5, '0V (直流公共负极)', h=2.3, color='#1565C0', bold=True)

    # 支路 1: 水泵硬件安全联锁链 DI04(来自EPLAN-03 FR1常闭) -> SB3(21-22 NC) -> KA1(13-14 NO) -> KM1线圈 + VD0
    c.rect(40, 127, 44, 14, '8_DASH', dashed=True, fill='#FFF5F5')
    c.text(62, 135.5, 'DI04 (/EPLAN-03)', h=1.9, align='C', color='#C62828', bold=True)
    c.text(62, 129.5, '+24V_C 经 FR1(95-96)', h=1.75, align='C')

    c.line(84, 134, 112, 134, '1_POWER_AC', lw=0.42)
    c.line(112, 134, 112, 124, '1_POWER_AC')
    c.contact_v(112, 118, nc=True, kind='ESTOP', tag='SB3(2/2)', pin1='21', pin2='22', layer='1_POWER_AC')
    c.line(112, 112, 112, 105, '1_POWER_AC')
    c.contact_v(112, 99, nc=False, kind='NO', tag='KA1', pin1='13', pin2='14', layer='2_CTRL_24V')
    c.line(112, 93, 112, 82, '2_CTRL_24V')
    c.coil_v(112, 76, tag='KM1', desc='', text_side='L')
    c.text(106.2, 77.5, '水泵接触器', h=2.0, align='R', valign='M')
    c.text(106.2, 74.5, '(DC24V 5.5W)', h=1.8, align='R', valign='M')
    c.line(112, 70, 112, 56, '2_CTRL_24V')
    c.dot(112, 56, '2_CTRL_24V')
    c.freewheel_diode(112, 82, 70, tag='VD0')

    # 支路 2~4: 1~3区电磁阀 YV1~YV3 (文字左置，右侧紧凑并联续流二极管，端子不穿圆心)
    valves = [
        (206, 'KA2', 'YV1', '1区电磁阀(18W)', 'X2:1', 'X2:2', 'VD1'),
        (282, 'KA3', 'YV2', '2区电磁阀(18W)', 'X2:3', 'X2:4', 'VD2'),
        (358, 'KA4', 'YV3', '3区电磁阀(18W)', 'X2:5', 'X2:6', 'VD3'),
    ]
    for xv, ka, yv, desc, t1, t2, vd in valves:
        c.dot(xv, 138, '2_CTRL_24V')
        c.line(xv, 138, xv, 124, '2_CTRL_24V')
        c.contact_v(xv, 118, nc=False, kind='NO', tag=ka, pin1='13', pin2='14')
        c.vline_terms(xv, 112, 87, [104], '2_CTRL_24V')
        c.terminal(xv, 104, t1, lx=-2.2, align='R')
        c.valve_v(xv, 80, tag=yv, desc=desc, text_side='L')
        c.vline_terms(xv, 73, 56, [64], '2_CTRL_24V')
        c.terminal(xv, 64, t2, lx=-2.2, align='R')
        c.dot(xv, 56, '2_CTRL_24V')
        c.freewheel_diode(xv, 87, 73, tag=vd)

    c.text(38, 22, '设计亮点：1) 水泵支路在 PLC 死机时仍受 FR1(95-96) 与 SB3(21-22) 双重硬件直断；'
                   '2) 全部电磁阀(0.75A)经中间继电器隔离并在阀端并联 1N4007 续流二极管。', h=2.4)
    return c.save('04_PLC_DO_Wiring')


# =====================================================================
# 图纸 5: 模拟量输入 (AI) 接线原理图
# =====================================================================
def draw_page5():
    c = Canvas(5, '模拟量输入 (AI) 接线原理图', 'EPLAN-05')

    # 顶部 +24V_C 母线 (y=272) 与 模块上方 0V 公共负母线 (y=148，彻底消除右侧4根通天回线交叉)
    c.line(35, 272, 395, 272, '2_CTRL_24V', lw=0.45)
    c.text(37, 275, '+24V_C (来自 EPLAN-02 FU1 2A)', h=2.4, color='#1565C0', bold=True)
    c.line(35, 148, 395, 148, '2_CTRL_24V', lw=0.45)
    c.text(37, 150.5, '0V (直流公共负极)', h=2.3, color='#1565C0', bold=True)

    # -------- 左侧：CPU 板载 AI0 (0-10V 压力变送器 BP1) --------
    c.plc_box(38, 86, 108, 48, top_pins=[62, 92, 122], bot_pins=[], lw=0.45, fill='#F9FBFD')
    c.text(92, 121, '-K1 板载模拟量输入', h=2.9, align='C', bold=True)
    c.text(92, 112, 'CPU 1214C 内置 2AI (0-10V, 10bit)', h=2.2, align='C')
    c.text(92, 103, 'AI0 = %IW64 (AI_Pressure)', h=2.3, align='C', color='#1565C0', bold=True)
    c.text(92, 94, 'AI1 闲置短接 2M 防悬空干扰', h=2.1, align='C', color='#666666')

    # 引脚 AI0(x=62), 2M(x=92), AI1(x=122)
    for x, lb in [(62, 'AI0'), (92, '2M'), (122, 'AI1')]:
        c.circle(x, 134, 1.0, '3_PLC_BOX', fill='#FFFFFF')
        c.text(x, 129, lb, h=2.1, align='C', bold=True)

    # AI1 在 y=141 短接至 2M (位于 0V 母线 y=148 下方，层次清晰)
    c.line(122, 135, 122, 141, '2_CTRL_24V')
    c.line(122, 141, 92, 141, '2_CTRL_24V')
    c.dot(92, 141, '2_CTRL_24V')

    # 端子 X3:2, X3:3 (2M 在 y=148 直接汇接 0V 母线，往上经 X3:3 接 BP1 GND)
    c.vline_terms(62, 198, 135, [172], '2_CTRL_24V')
    c.vline_terms(92, 198, 135, [172], '2_CTRL_24V')
    c.dot(92, 148, '2_CTRL_24V')
    c.terminal(62, 172, 'X3:2', lx=-2.2, align='R')
    c.terminal(92, 172, 'X3:3', lx=2.2, align='L')

    # 三线制压力变送器 BP1 框 (y=198..234)
    c.rect(46, 198, 72, 36, '4_SYMBOLS', lw=0.40, fill='#FFFFFF')
    c.text(82, 220, 'BP1 压力变送器', h=2.6, align='C', bold=True)
    c.text(82, 211.5, '0~1.0 MPa / 0-10V 三线制', h=2.0, align='C')
    c.text(77, 228.5, 'V+', h=1.9, align='C', color='#C62828', bold=True)
    c.text(62, 201.5, 'Vo', h=1.9, align='C', color='#1565C0', bold=True)
    c.text(92, 201.5, 'GND', h=1.9, align='C', color='#1565C0', bold=True)

    # V+ 顶边接 +24V_C (x=77，经 X3:1)
    c.vline_terms(77, 272, 234, [252], '2_CTRL_24V')
    c.terminal(77, 252, 'X3:1', lx=-2.2, align='R')
    c.dot(77, 272, '2_CTRL_24V')

    # 屏蔽环单端接地：走左右两个 PLC 盒子中间走廊 x=156，绝不穿框
    c.shield_ring(56, 98, 185, pe_x=156)
    c.line(156, 185, 156, 70, '7_PE', dashed=True)

    # -------- 右侧：SM1231 AI4 (-K2) --------
    c.plc_box(168, 86, 224, 48,
              top_pins=[180, 196, 223, 237, 269, 283, 315, 329, 361, 375],
              bot_pins=[206], lw=0.48, fill='#F9FBFD')
    c.text(280, 124, '-K2 : 西门子 SM1231 AI 4×13bit (6ES7 231-4HD32-0XB0)', h=3.0, align='C', bold=True)
    c.text(280, 115, '2号槽扩展模块；TIA 组态：电流 4-20mA，启用断路诊断', h=2.2, align='C')
    c.text(280, 106, '默认输入地址 %IW96 ~ %IW102 (0~27648；<3.6mA 或 >32511 判故障)', h=2.2, align='C', color='#1565C0')
    c.text(280, 96, '【实验室无此模块预案】勾选允许硬件不匹配启动，Sim_Mode=TRUE 直接仿真演示', h=2.1, align='C', color='#2E7D32', bold=True)

    # SM1231 供电 L+ (接顶部 +24V_C), M (就近接 y=148 0V 母线), PE (底边接 PE)
    for x, lb, mode in [(180, 'L+', '24V'), (196, 'M', '0V'), (206, 'PE', 'PE')]:
        if mode == '24V':
            c.circle(x, 134, 1.0, '3_PLC_BOX', fill='#FFFFFF')
            c.text(x, 129, lb, h=2.0, align='C', bold=True)
            c.line(x, 135, x, 272, '2_CTRL_24V')
            c.dot(x, 272, '2_CTRL_24V')
        elif mode == '0V':
            c.circle(x, 134, 1.0, '3_PLC_BOX', fill='#FFFFFF')
            c.text(x, 129, lb, h=2.0, align='C', bold=True)
            c.line(x, 135, x, 148, '2_CTRL_24V')
            c.dot(x, 148, '2_CTRL_24V')
        else:
            c.circle(x, 86, 1.0, '3_PLC_BOX', fill='#FFFFFF')
            c.text(x, 89.5, lb, h=2.0, align='C', bold=True)
            c.line(x, 85, x, 70, '7_PE', dashed=True)
            c.dot(x, 70, '7_PE')

    # 4 路两线制 4-20mA 变送器 (0-..3- 就近接入 y=148 0V 母线，无长线交叉)
    chans = [
        (230, '0+', '0-', '%IW96',  'BM1', '1区湿度', '0~100%RH', 'X3:4',  'X3:5'),
        (276, '1+', '1-', '%IW98',  'BM2', '2区湿度', '0~100%RH', 'X3:6',  'X3:7'),
        (322, '2+', '2-', '%IW100', 'BM3', '3区湿度', '0~100%RH', 'X3:8',  'X3:9'),
        (368, '3+', '3-', '%IW102', 'BT1', '环境温度','-20~80℃', 'X3:10', 'X3:11'),
    ]
    for xc, pp, pn, addr, tag, name, rng, t1, t2 in chans:
        xp, xn = xc - 7, xc + 7
        c.circle(xp, 134, 1.0, '3_PLC_BOX', fill='#FFFFFF')
        c.circle(xn, 134, 1.0, '3_PLC_BOX', fill='#FFFFFF')
        c.text(xp, 129, pp, h=1.9, align='C', bold=True)
        c.text(xn, 129, pn, h=1.9, align='C', bold=True)
        c.text(xc, 138, addr, h=1.85, align='C', color='#1565C0')

        # 两线制环路: +24V_C -> X3:even -> 传感器(+) -> 传感器(-) -> X3:odd -> CH+ -> 内部采样 -> CH- -> 0V(y=148)
        c.vline_terms(xp, 272, 234, [252], '2_CTRL_24V')
        c.dot(xp, 272, '2_CTRL_24V')
        c.vline_terms(xp, 198, 135, [172], '2_CTRL_24V')
        c.line(xn, 135, xn, 148, '2_CTRL_24V')
        c.dot(xn, 148, '2_CTRL_24V')

        # 端子
        c.terminal(xp, 252, t1, lx=-1.8, align='R')
        c.terminal(xp, 172, t2, lx=-1.8, align='R')

        # 变送器小方框 (极性 +/- 标在框内上下引脚旁，干净醒目)
        c.rect(xc - 15, 198, 30, 36, '4_SYMBOLS', lw=0.38, fill='#FFFFFF')
        c.text(xc + 2, 222, tag, h=2.5, align='C', bold=True)
        c.text(xc + 2, 214, name, h=1.95, align='C')
        c.text(xc + 2, 206, rng, h=1.75, align='C')
        c.text(xp, 229, '+', h=2.1, align='C', color='#C62828', bold=True)
        c.text(xp, 201, '-', h=2.1, align='C', color='#1565C0', bold=True)

        # 屏蔽环引下至 y=160 屏蔽汇流虚线（与 0-..3- 零交叉！）
        c.shield_ring(xp - 3, xp + 3, 185, pe_x=None)
        sx = xp + 4.5
        c.line(sx, 185, sx, 160, '7_PE', dashed=True)
        c.dot(sx, 160, '7_PE')

    # y=160 屏蔽汇流虚线经模块右侧 x=396 汇入底部柜内 PE 铜排
    c.line(227.5, 160, 396, 160, '7_PE', dashed=True)
    c.line(396, 160, 396, 70, '7_PE', dashed=True)
    c.dot(396, 70, '7_PE')
    c.dot(156, 70, '7_PE')
    c.line(156, 70, 396, 70, '7_PE', lw=0.50, dashed=True)
    c.ground(260, 70)
    c.text(266, 65, 'RVVP 屏蔽电缆屏蔽层仅在控制柜内 PE 铜排单端接地（严禁两端接地形成地环路）', h=2.3, color='#2E7D32', bold=True)

    return c.save('05_PLC_AI_Wiring')


# =====================================================================
# 图纸 6: 控制柜盘面与柜内元件布置图
# =====================================================================
def draw_page6():
    c = Canvas(6, '控制柜盘面与柜内元件布置图', 'EPLAN-06')

    # -------- 左侧：立式标准控制柜盘面图 (高600 × 宽500 × 深200mm，比例 s=0.31 -> 宽155 × 高186) --------
    s = 0.31
    dx, dy = 48, 68
    dw, dh = 500 * s, 600 * s  # 155 x 186，顶边 y=254，满幅美观无顶部大留白
    c.text(dx + dw / 2, dy + dh + 14, '一、控制柜柜门面板布置图 (IP54 立式柜 高600×宽500×深200mm)', h=2.9, align='C', bold=True)
    c.rect(dx, dy, dw, dh, '3_PLC_BOX', lw=0.55, fill='#F5F7F9')
    c.rect(dx + 4.5, dy + 4.5, dw - 9, dh - 9, '0_GRID', lw=0.25)

    # 门锁与左铰链示意
    c.rect(dx + dw - 10, dy + dh / 2 - 7, 4, 14, '4_SYMBOLS', fill='#CFD8DC')
    for hy in (dy + 28, dy + dh - 36):
        c.rect(dx - 1.5, hy, 3, 10, '4_SYMBOLS', fill='#B0BEC5')
    # 铭牌框
    c.rect(dx + dw / 2 - 42, dy + dh - 26, 84, 12, '4_SYMBOLS', lw=0.35, fill='#FFFFFF')
    c.text(dx + dw / 2, dy + dh - 20, '花园自动浇灌控制柜', h=3.0, align='C', valign='M', bold=True)

    # 第一排指示与蜂鸣 (y_rel = 440mm)
    panel_row1 = [
        (125, 435, 'HL1', '运行指示(绿)', '#2E7D32'),
        (250, 435, 'HL2', '故障指示(红)', '#C62828'),
        (375, 435, 'HA1', '报警蜂鸣器',   '#F57C00'),
    ]
    for rx, ry, tag, desc, col in panel_row1:
        cx, cy = dx + rx * s, dy + ry * s
        c.circle(cx, cy, 5.0, '4_SYMBOLS', fill=col)
        c.text(cx, cy - 9, f'{tag} {desc}', h=2.1, align='C', bold=True)

    # 第二排操作按钮 (y_rel = 285mm)
    panel_row2 = [
        (95,  285, 'SB1', '启动(绿)',     '#43A047'),
        (198, 285, 'SB2', '停止(红)',     '#E53935'),
        (302, 285, 'SA1', '手/自动旋钮',  '#37474F'),
        (405, 285, 'SB4', '故障复位(蓝)', '#1E88E5'),
    ]
    for rx, ry, tag, desc, col in panel_row2:
        cx, cy = dx + rx * s, dy + ry * s
        c.circle(cx, cy, 5.0, '4_SYMBOLS', fill=col)
        if tag == 'SA1':
            c.line(cx - 2.8, cy - 2.8, cx + 2.8, cy + 2.8, '0_FRAME', lw=0.65)
        c.text(cx, cy - 9, f'{tag} {desc}', h=2.1, align='C', bold=True)

    # 第三排急停蘑菇头 (y_rel = 125mm，底部居中避开误触)
    ex, ey = dx + 250 * s, dy + 125 * s
    c.circle(ex, ey, 8.8, '4_SYMBOLS', fill='#FDD835')
    c.circle(ex, ey, 5.6, '1_POWER_AC', fill='#D32F2F')
    c.text(ex, ey - 12.5, 'SB3 急停开关 (双常闭 2NC, 拍下自锁)', h=2.2, align='C', bold=True, color='#C62828')

    # 标准工程制图尺寸标注（带尺寸界线与双端箭头）
    # 底部宽度 W = 500 mm
    c.line(dx, dy - 1.5, dx, dy - 11, '0_GRID', lw=0.22)
    c.line(dx + dw, dy - 1.5, dx + dw, dy - 11, '0_GRID', lw=0.22)
    c.line(dx, dy - 8.5, dx + dw, dy - 8.5, '0_GRID', lw=0.28)
    c.polyline([(dx, dy - 8.5), (dx + 2.8, dy - 7.6), (dx + 2.8, dy - 9.4)], '0_GRID', closed=True)
    c.polyline([(dx + dw, dy - 8.5), (dx + dw - 2.8, dy - 7.6), (dx + dw - 2.8, dy - 9.4)], '0_GRID', closed=True)
    c.text(dx + dw / 2, dy - 13.5, '宽 W = 500 mm', h=2.4, align='C')
    # 左侧高度 H = 600 mm
    c.line(dx - 1.5, dy, dx - 11, dy, '0_GRID', lw=0.22)
    c.line(dx - 1.5, dy + dh, dx - 11, dy + dh, '0_GRID', lw=0.22)
    c.line(dx - 8.5, dy, dx - 8.5, dy + dh, '0_GRID', lw=0.28)
    c.polyline([(dx - 8.5, dy), (dx - 7.6, dy + 2.8), (dx - 9.4, dy + 2.8)], '0_GRID', closed=True)
    c.polyline([(dx - 8.5, dy + dh), (dx - 7.6, dy + dh - 2.8), (dx - 9.4, dy + dh - 2.8)], '0_GRID', closed=True)
    c.text(dx - 12, dy + dh / 2, '高 H = 600 mm', h=2.4, align='C', rot=90)

    # -------- 右侧：柜内安装底板元件布置图 (同比例满幅 155 × 186) --------
    ix, iy = 236, 68
    iw, ih = 155, 186
    c.text(ix + iw / 2, iy + ih + 14, '二、柜内安装底板布局图 (三层导轨 + 走线槽 + PE铜排)', h=2.9, align='C', bold=True)
    c.rect(ix, iy, iw, ih, '3_PLC_BOX', lw=0.55, fill='#FAFAFA')

    # 水平走线槽 (4 条 PVC 行线槽 30x30mm) + 左右纵向走线槽
    c.rect(ix + 4, iy + 20, 6.5, ih - 26, '0_GRID', dashed=True, fill='#ECEFF1')
    c.rect(ix + iw - 10.5, iy + 20, 6.5, ih - 26, '0_GRID', dashed=True, fill='#ECEFF1')
    for yd in (iy + ih - 13, iy + ih - 66, iy + ih - 118, iy + 20):
        c.rect(ix + 4, yd, iw - 8, 7.5, '0_GRID', dashed=True, fill='#ECEFF1')

    def draw_rail_segs(y_rail, x_left, x_right, spans):
        """仅绘制元件外侧与元件缝隙间的导轨露头线段，避免在 DXF 线框中横穿元件内部文字"""
        cur = x_left
        for sx, sw in sorted(spans):
            if sx > cur + 0.1:
                c.line(cur, y_rail, sx, y_rail, '0_GRID', lw=0.7)
            cur = max(cur, sx + sw)
        if x_right > cur + 0.1:
            c.line(cur, y_rail, x_right, y_rail, '0_GRID', lw=0.7)

    # 第 1 排导轨: PLC + SM1231 + 终端夹 + U1电源 (紧凑无空豁口，DXF 不穿字)
    r1y = iy + ih - 54
    comps_r1 = [
        (ix + 16, 46, 32, '-K1 CPU 1214C', 'DC/DC/DC',   '#E3F2FD'),
        (ix + 64, 25, 32, '-K2 SM1231',    'AI4(2号槽)', '#E8F5E9'),
        (ix + 91,  5, 26, '',              '',           '#CFD8DC'),
        (ix + 99, 40, 32, 'U1 开关电源',   'NDR-240-24', '#FFF3E0'),
    ]
    draw_rail_segs(r1y + 16, ix + 12, ix + iw - 12, [(a[0], a[1]) for a in comps_r1])
    for cx, cw, ch, t1, t2, fl in comps_r1:
        yo = r1y + (32 - ch) / 2.0
        c.rect(cx, yo, cw, ch, '3_PLC_BOX', lw=0.38, fill=fl)
        if t1:
            c.text(cx + cw / 2, yo + 20, t1, h=2.05, align='C', valign='M', bold=True)
            c.text(cx + cw / 2, yo + 10, t2, h=1.75, align='C', valign='M')

    # 第 2 排导轨: 断路器组 + 快熔熔断器 + 中间继电器
    r2y = iy + ih - 106
    comps_r2 = [
        (ix + 15, 18, 30, 'QF0',   '漏保C16', '#FFEBEE'),
        (ix + 35, 15, 30, 'QF1',   '动力D10', '#FFEBEE'),
        (ix + 52, 15, 30, 'QF2',   '控制C6',  '#FFEBEE'),
        (ix + 69, 17, 30, 'FU1/2', '2A/3A',   '#FFFDE7'),
        (ix + 89, 12, 30, 'KA1',   '泵',      '#E3F2FD'),
        (ix + 103,12, 30, 'KA2',   '阀1',     '#E3F2FD'),
        (ix + 117,12, 30, 'KA3',   '阀2',     '#E3F2FD'),
        (ix + 131,12, 30, 'KA4',   '阀3',     '#E3F2FD'),
    ]
    draw_rail_segs(r2y + 15, ix + 12, ix + iw - 12, [(a[0], a[1]) for a in comps_r2])
    for cx, cw, ch, t1, t2, fl in comps_r2:
        c.rect(cx, r2y, cw, ch, '4_SYMBOLS', lw=0.32, fill=fl)
        c.text(cx + cw / 2, r2y + 19, t1, h=1.95, align='C', valign='M', bold=True)
        c.text(cx + cw / 2, r2y + 9,  t2, h=1.6,  align='C', valign='M')

    # 第 3 排导轨: 接触器热继 + 端子排 X0~X3
    r3y = iy + 34
    terms = [
        (ix + 51,  20, 'X0 (强电)'),
        (ix + 73,  20, 'X1 (DI)'),
        (ix + 95,  21, 'X2 (阀DO)'),
        (ix + 118, 25, 'X3 (模拟量)'),
    ]
    draw_rail_segs(r3y + 15, ix + 12, ix + iw - 12, [(ix + 15, 33)] + [(t[0], t[1]) for t in terms])
    c.rect(ix + 15, r3y, 33, 30, '1_POWER_AC', lw=0.38, fill='#FFEBEE')
    c.text(ix + 31.5, r3y + 19, 'KM1 + FR1', h=2.1, align='C', valign='M', bold=True)
    c.text(ix + 31.5, r3y + 9,  '接触器+热继5.5A', h=1.55, align='C', valign='M')

    for tx, tw, lb in terms:
        c.rect(tx, r3y + 3, tw, 24, '4_SYMBOLS', lw=0.32, fill='#FFFFFF')
        c.text(tx + tw / 2, r3y + 15, lb, h=1.75, align='C', valign='M', bold=True)

    # 底部 PE 接地铜排 (加高至 9.5mm 且文字垂直居中，绝不压边框线)
    c.rect(ix + 12, iy + 6, iw - 24, 9.5, '7_PE', lw=0.45, fill='#E8F5E9')
    c.text(ix + iw / 2, iy + 10.75, 'PE 保护接地铜排 (门板跨接 + 模拟量屏蔽层单端接地)', h=1.85, align='C', valign='M', color='#2E7D32', bold=True)

    c.text(38, 24, '布线隔离原则：上弱电控制(PLC/SM1231/开关电源)、中保护转换、下动力与进出线端子，强弱电分槽敷设，柜底设 PG 防水葛兰头。', h=2.35)
    return c.save('06_Cabinet_Layout')


# =====================================================================
# 生成总览 HTML + EPLAN BOM/端子排 CSV
# =====================================================================
def generate_html_and_csvs(svgs):
    # 1. HTML (横向 A3 打印即可输出高清 PDF)
    html_parts = [
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">',
        '<title>基于PLC和组态王的花园浇灌控制系统 - 电气原理图全集 (A3)</title>',
        '<style>'
        '@page { size: A3 landscape; margin: 0; }'
        'body { margin: 0; padding: 16px; background: #e8ecef; font-family: "Microsoft YaHei", sans-serif; }'
        '.bar { max-width: 1200px; margin: 0 auto 14px; background: #fff; padding: 12px 18px; border-radius: 6px; box-shadow: 0 2px 6px rgba(0,0,0,.1); display:flex; justify-content:space-between; align-items:center; }'
        '.btn { background:#1565c0; color:#fff; border:none; padding:8px 16px; border-radius:4px; cursor:pointer; font-size:14px; }'
        '.sheet { background:#fff; margin: 0 auto 18px; box-shadow: 0 4px 12px rgba(0,0,0,.15); width: 420mm; height: 297mm; page-break-after: always; }'
        '.sheet svg { width: 100%; height: 100%; display: block; }'
        '@media print { body { padding:0; background:#fff; } .bar { display:none; } .sheet { margin:0; box-shadow:none; } }'
        '</style></head><body>',
        '<div class="bar"><div><b>花园浇灌控制系统 — 全套 A3 电气原理图 (6张)</b> &nbsp;|&nbsp; '
        '点右侧按钮在打印窗口选“另存为 PDF”，纸张选 <b>A3 横向</b>、边距选 <b>无</b></div>'
        '<button class="btn" onclick="window.print()">打印 / 导出 A3 PDF</button></div>'
    ]
    for sp in svgs:
        with open(sp, 'r', encoding='utf-8') as f:
            txt = f.read()
        idx = txt.find('<svg')
        html_parts.append(f'<div class="sheet">{txt[idx:]}</div>')
    html_parts.append('</body></html>')
    html_path = os.path.join(OUT_DIR, '电气原理图总览_可打印PDF.html')
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(html_parts))

    # 2. EPLAN_Parts_BOM.csv (UTF-8 BOM 方便 Excel 和 EPLAN 部件导入)
    bom_rows = [
        ['设备代号', '名称', '制造商', '型号/订货号', '技术参数', '数量', '单位', '所在图纸'],
        ['-K1', 'PLC CPU本体', 'SIEMENS', '6ES7 214-1AG40-0XB0', 'CPU 1214C DC/DC/DC, 14DI/10DO/2AI', '1', '台', 'EPLAN-03/04/05'],
        ['-K2', '模拟量输入模块', 'SIEMENS', '6ES7 231-4HD32-0XB0', 'SM1231 AI 4x13bit', '1', '块', 'EPLAN-05'],
        ['U1', '工业导轨开关电源', 'MEAN WELL', 'NDR-240-24', 'AC220V转DC24V 10A 240W', '1', '台', 'EPLAN-02'],
        ['QF0', '漏电保护断路器', 'CHINT正泰', 'NXBLE-32 2P C16 30mA', 'AC230V 16A 30mA', '1', '台', 'EPLAN-02'],
        ['QF1', '动力微型断路器', 'CHINT正泰', 'NXB-63 2P D10', 'D型脱扣 10A 保护水泵', '1', '台', 'EPLAN-02'],
        ['QF2', '控制微型断路器', 'CHINT正泰', 'NXB-63 2P C6', 'C型 6A 保护开关电源', '1', '台', 'EPLAN-02'],
        ['FU1', '直流逻辑快熔熔断器', 'CHINT正泰', 'RT28N-32X 2A', 'DC24V 2A (+24V_C 逻辑<1A)', '1', '套', 'EPLAN-02'],
        ['FU2', '直流功率快熔熔断器', 'CHINT正泰', 'RT28N-32X 3A', 'DC24V 3A (+24V_P 阀回路)', '1', '套', 'EPLAN-02'],
        ['KM1', '直流线圈交流接触器', 'CHINT正泰', 'NC1-1210Z DC24V', 'AC-3 12A 线圈DC24V 1NO', '1', '台', 'EPLAN-02/04'],
        ['FR1', '热过载继电器', 'CHINT正泰', 'NR2-25 4-6A', '整定5.5A 1NO+1NC', '1', '台', 'EPLAN-02/03'],
        ['KA1~KA4', '中间继电器', 'CHINT正泰', 'JZX-22F(D)/2Z DC24V', '2组转换触点 含底座', '4', '套', 'EPLAN-04'],
        ['VD0~VD3', '续流二极管', '通用', '1N4007', '1000V 1A 线圈反峰吸收', '4', '只', 'EPLAN-04'],
        ['SB1,SB4', '常开按钮', 'CHINT正泰', 'NP2-EA31', '1NO 启动(绿)/复位(蓝)', '2', '只', 'EPLAN-03/06'],
        ['SB2', '常闭停止按钮', 'CHINT正泰', 'NP2-EA42', '1NC 红', '1', '只', 'EPLAN-03/06'],
        ['SB3', '急停按钮(双常闭)', 'CHINT正泰', 'NP2-BS542+2NC', '蘑菇头自锁 2NC', '1', '只', 'EPLAN-03/04/06'],
        ['SA1', '选择开关', 'CHINT正泰', 'NP2-ED21', '两档自锁 1NO', '1', '只', 'EPLAN-03/06'],
        ['HL1~2,HA1', '指示灯与蜂鸣器', 'CHINT正泰', 'AD16-22DS/SM DC24V', '绿灯/红灯/蜂鸣器', '3', '只', 'EPLAN-04/06'],
        ['BM1~BM3', '土壤湿度变送器', '通用FDR', 'RS-WS-I20-TR', '0-100%RH 4-20mA IP68', '3', '支', 'EPLAN-05'],
        ['BT1', '环境温度变送器', '通用PT100', 'SBWZ-PT100', '-20~80℃ 4-20mA', '1', '支', 'EPLAN-05'],
        ['BP1', '管道压力变送器', '通用', '0-1.0MPa 0-10V', '三线制 24VDC供电', '1', '支', 'EPLAN-05'],
        ['BR1', '雨滴传感器', '通用', '防凝露有源开关量', 'DC24V供电 常开触点输出', '1', '套', 'EPLAN-03'],
        ['SL1', '浮球液位开关', '通用', '不锈钢浮球', '低液位断开(高=1)', '1', '套', 'EPLAN-03'],
        ['M1', '单相增压水泵', '通用', 'AC220V 0.75kW', '扬程28m 流量2.5m³/h', '1', '台', 'EPLAN-02'],
        ['YV1~YV3', '水用电磁阀', '通用', '2W-250-25 DC24V', 'DN25 常闭 18W', '3', '台', 'EPLAN-04'],
    ]
    with open(os.path.join(OUT_DIR, 'EPLAN_Parts_BOM.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        csv.writer(f).writerows(bom_rows)

    # 3. EPLAN_Terminal_List.csv
    term_rows = [
        ['端子排', '端子号', '柜内连接目标', '柜外连接目标', '线号/信号', '线缆规格'],
        ['X0', 'L', 'QF0(1)', 'AC220V火线进线', 'L', 'BVR 2.5mm²'],
        ['X0', 'N', 'QF0(3)', 'AC220V零线进线', 'N', 'BVR 2.5mm²'],
        ['X0', 'PE', 'PE铜排', '进线PE与水泵外壳', 'PE', 'BVR 2.5mm²'],
        ['X0', '1', 'FR1(2)', '水泵 M1(U11)', 'U11', 'BVR 1.5mm²'],
        ['X0', '2', 'FR1(4)', '水泵 M1(V11)', 'V11', 'BVR 1.5mm²'],
        ['X1', '1', '+24V_C', '水箱液位 SL1(1)', '+24V_C', 'RV 0.75mm²'],
        ['X1', '2', 'CPU %I0.5', '水箱液位 SL1(2)', 'DI05', 'RV 0.75mm²'],
        ['X1', '3', '+24V_C', '雨滴传感器 BR1(V+/COM)', '+24V_C', 'RV 0.75mm²'],
        ['X1', '4', 'CPU %I0.6', '雨滴传感器 BR1(NO)', 'DI06', 'RV 0.75mm²'],
        ['X1', '5', '0V', '雨滴传感器 BR1(0V)', '0V', 'RV 0.75mm²'],
        ['X2', '1', 'KA2(14)', '1区电磁阀 YV1(+)', 'YV1+', 'RV 0.75mm²'],
        ['X2', '2', '0V', '1区电磁阀 YV1(-)', '0V', 'RV 0.75mm²'],
        ['X2', '3', 'KA3(14)', '2区电磁阀 YV2(+)', 'YV2+', 'RV 0.75mm²'],
        ['X2', '4', '0V', '2区电磁阀 YV2(-)', '0V', 'RV 0.75mm²'],
        ['X2', '5', 'KA4(14)', '3区电磁阀 YV3(+)', 'YV3+', 'RV 0.75mm²'],
        ['X2', '6', '0V', '3区电磁阀 YV3(-)', '0V', 'RV 0.75mm²'],
        ['X3', '1', '+24V_C', '压力变送器 BP1(V+)', '+24V_C', 'RVVP 3x0.75'],
        ['X3', '2', 'CPU AI0 (%IW64)', '压力变送器 BP1(Vo)', 'AI_P', 'RVVP 3x0.75'],
        ['X3', '3', 'CPU 2M / 0V', '压力变送器 BP1(GND)', '0V', 'RVVP 3x0.75'],
        ['X3', '4', '+24V_C', '1区湿度 BM1(+)', '+24V_C', 'RVVP 2x0.75'],
        ['X3', '5', 'SM1231 0+(%IW96)', '1区湿度 BM1(-)', 'AI_M1', 'RVVP 2x0.75'],
        ['X3', '6', '+24V_C', '2区湿度 BM2(+)', '+24V_C', 'RVVP 2x0.75'],
        ['X3', '7', 'SM1231 1+(%IW98)', '2区湿度 BM2(-)', 'AI_M2', 'RVVP 2x0.75'],
        ['X3', '8', '+24V_C', '3区湿度 BM3(+)', '+24V_C', 'RVVP 2x0.75'],
        ['X3', '9', 'SM1231 2+(%IW100)', '3区湿度 BM3(-)', 'AI_M3', 'RVVP 2x0.75'],
        ['X3', '10', '+24V_C', '温度变送器 BT1(+)', '+24V_C', 'RVVP 2x0.75'],
        ['X3', '11', 'SM1231 3+(%IW102)', '温度变送器 BT1(-)', 'AI_T', 'RVVP 2x0.75'],
    ]
    with open(os.path.join(OUT_DIR, 'EPLAN_Terminal_List.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        csv.writer(f).writerows(term_rows)
    return html_path


def main():
    results = [draw_page1(), draw_page2(), draw_page3(), draw_page4(), draw_page5(), draw_page6()]
    dxfs = [r[0] for r in results]
    svgs = [r[1] for r in results]
    html_path = generate_html_and_csvs(svgs)
    print(f"生成完成：{len(dxfs)} 个 DXF，{len(svgs)} 个 SVG，以及 {os.path.basename(html_path)}")


if __name__ == '__main__':
    main()
