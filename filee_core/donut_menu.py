# -*- coding: utf-8 -*-
"""
Modern Fluent / Material-You Hierarchical Donut Menu (KnifeLemon/Filee Aesthetic)
- Level 1 (Bab): Clean category slices with pill accents
- Level 2 (Sub-Bab): Smooth transition into grouped actions
- Dynamic QFontMetrics auto-fit: ZERO clipped or overlapping text on any slice or hub
- 80 FPS (12ms) ease-out quintic pop-in, transition & per-slice hover lift
- 100% Windows 7 Aero (WA_TranslucentBackground) & Classic Theme (QRegion) safe
Strictly Python 3.8 compatible.
"""

import os
import math
import time

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, QPoint, QPointF, QRectF, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QPainter, QPainterPath, QColor, QPen, QBrush, QFont, QFontMetrics,
    QPixmap, QRegion, QRadialGradient
)

from .win7_compat import is_dwm_aero_enabled, get_resource_path, readable_color
from .profiles import classify_files_chapters
from .icons import get_svg_pixmap


def _lerp(a, b, t):
    return a + (b - a) * t


def _lerp_color(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return QColor(
        int(_lerp(c1.red(), c2.red(), t)),
        int(_lerp(c1.green(), c2.green(), t)),
        int(_lerp(c1.blue(), c2.blue(), t)),
        int(_lerp(c1.alpha(), c2.alpha(), t)),
    )


def _ease_out_quint(t):
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 5


def _fit_font(text, family, start_pt, min_pt, bold, max_width_px):
    for pt in range(start_pt, min_pt - 1, -1):
        f = QFont(family, pt, QFont.Bold if bold else QFont.Normal)
        if QFontMetrics(f).horizontalAdvance(text) <= max_width_px:
            return f
    return QFont(family, min_pt, QFont.Bold if bold else QFont.Normal)


def _slice_gap_degrees(count):
    return 3.2 if count <= 5 else (2.4 if count <= 9 else 1.8)


class DonutMenuWidget(QtWidgets.QWidget):
    action_selected = pyqtSignal(list, str)  # files, action_id
    menu_closed = pyqtSignal()

    def __init__(self, palette):
        super(DonutMenuWidget, self).__init__(None)
        self.palette = palette
        self.files = []
        self.category_label = ""
        self.chapters = []
        self.disabled_actions = []
        self._popup_disabled_actions = []
        self.active_chapter_idx = -1  # -1 = Bab level, >=0 = Sub-Bab index
        self.hovered_index = -1
        self.aero_enabled = is_dwm_aero_enabled()

        self.outer_radius = 190
        self.inner_radius = 68
        self.slice_opacity = 0.95
        self.show_captions = True
        self.reduce_animations = False
        self.flip_with_wheel = True
        self._lang = "id"
        self.shadow_pad = 24
        self.win_size = (self.outer_radius + self.shadow_pad) * 2

        # Smooth animation state (~80 FPS)
        self._open_progress = 1.0
        self._trans_progress = 1.0
        self._hover_weights = []
        self._hub_hover = False
        self._dwell_idx = -1
        self._dwell_start = 0.0

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(12)
        self._anim_timer.timeout.connect(self._tick_animation)

        icon_file = get_resource_path(os.path.join("assets", "filee.png"))
        self.logo_pix = QPixmap(icon_file) if os.path.exists(icon_file) else QPixmap()

        self.setFixedSize(self.win_size, self.win_size)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Menu Donut Filee")
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
        )
        self._apply_window_transparency_mode()

    @property
    def in_sub_bab(self):
        return 0 <= self.active_chapter_idx < len(self.chapters)

    @property
    def showing_back(self):
        return self.in_sub_bab

    @property
    def actions(self):
        if self.in_sub_bab:
            return self.chapters[self.active_chapter_idx].get("children", [])
        return self.chapters

    def _apply_window_transparency_mode(self):
        self.aero_enabled = is_dwm_aero_enabled()
        if self.aero_enabled:
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.clearMask()
        else:
            self.setAttribute(Qt.WA_TranslucentBackground, False)
            cx = self.win_size // 2
            cy = self.win_size // 2
            r = self.outer_radius + 4
            self.setMask(QRegion(cx - r, cy - r, r * 2, r * 2, QRegion.Ellipse))

    def _ensure_hover_weights(self):
        n = len(self.actions)
        if len(self._hover_weights) != n:
            self._hover_weights = [0.0] * n

    def _start_anim(self):
        if not self._anim_timer.isActive():
            self._anim_timer.start()

    def _tick_animation(self):
        still_running = False
        if self._open_progress < 1.0:
            self._open_progress = min(1.0, self._open_progress + 0.11)
            still_running = True
        if self._trans_progress < 1.0:
            self._trans_progress = min(1.0, self._trans_progress + 0.13)
            still_running = True

        self._ensure_hover_weights()
        for i in range(len(self._hover_weights)):
            target = 1.0 if i == self.hovered_index else 0.0
            cur = self._hover_weights[i]
            if not self.reduce_animations and abs(cur - target) > 0.008:
                self._hover_weights[i] = _lerp(cur, target, 0.25)
                still_running = True
            else:
                self._hover_weights[i] = target

        self.update()
        if not still_running:
            self._anim_timer.stop()

    def update_palette(self, palette):
        self.palette = palette
        self.update()

    def apply_look(self, cfg):
        r_out = max(130, min(240, int(cfg.get("donut_outer_radius", 190))))
        hole_pct = max(25, min(60, int(cfg.get("donut_hole_ratio", 36))))
        op_pct = max(40, min(100, int(cfg.get("donut_slice_opacity", 95))))
        self.outer_radius = r_out
        self.inner_radius = int(round(r_out * (hole_pct / 100.0)))
        self.slice_opacity = op_pct / 100.0
        self.show_captions = bool(cfg.get("donut_show_captions", True))
        self.reduce_animations = bool(cfg.get("reduce_animations", False))
        self.flip_with_wheel = bool(cfg.get("flip_with_wheel", True))
        self._lang = str(cfg.get("language", "id") or "id")
        self.win_size = (self.outer_radius + self.shadow_pad) * 2
        self.setFixedSize(self.win_size, self.win_size)
        self._apply_window_transparency_mode()
        self.update()

    def enter_chapter(self, idx):
        if 0 <= idx < len(self.chapters):
            self.active_chapter_idx = idx
            self.hovered_index = -1
            self._dwell_idx = -1
            self._hover_weights = [0.0] * len(self.actions)
            self._trans_progress = 1.0 if self.reduce_animations else 0.0
            self._start_anim()

    def go_back_to_chapters(self):
        if self.in_sub_bab:
            self.active_chapter_idx = -1
            self.hovered_index = -1
            self._dwell_idx = -1
            self._hover_weights = [0.0] * len(self.actions)
            self._trans_progress = 1.0 if self.reduce_animations else 0.0
            self._start_anim()

    def flip_side(self):
        """Tab / Mouse wheel: cycles between Bab and Sub-Bab cleanly."""
        if not self.chapters:
            return
        if not self.in_sub_bab:
            target_idx = self.hovered_index if 0 <= self.hovered_index < len(self.chapters) else 0
            self.enter_chapter(target_idx)
        else:
            nxt = self.active_chapter_idx + 1
            if nxt < len(self.chapters):
                self.enter_chapter(nxt)
            else:
                self.go_back_to_chapters()

    def popup_at(self, files, global_x, global_y, disabled_actions=None, open_face="front"):
        self.files = list(files)
        self._popup_disabled_actions = list(self.disabled_actions if disabled_actions is None else disabled_actions)
        self.category_label, self.chapters = classify_files_chapters(
            self.files, disabled_actions=self._popup_disabled_actions, language=self._lang)
        if not self.chapters:
            self.active_chapter_idx = -1
            self._anim_timer.stop()
            self.hide()
            return
        if str(open_face or "front").lower() == "back":
            self.active_chapter_idx = 1 if len(self.chapters) > 1 else 0
        else:
            self.active_chapter_idx = -1
        self.hovered_index = -1
        self._hub_hover = False
        self._dwell_idx = -1
        self._hover_weights = [0.0] * len(self.actions)
        self._open_progress = 1.0 if (self.reduce_animations or not self.aero_enabled) else 0.0
        self._trans_progress = 1.0
        self._apply_window_transparency_mode()

        screen = QtWidgets.QApplication.desktop().availableGeometry(QPoint(global_x, global_y))
        x = max(screen.left() + 6, min(global_x - self.win_size // 2, screen.right() - self.win_size - 6))
        y = max(screen.top() + 6, min(global_y - self.win_size // 2, screen.bottom() - self.win_size - 6))
        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.PopupFocusReason)
        self._start_anim()

    def _hit_test_slice(self, pos):
        cx = self.win_size / 2.0
        cy = self.win_size / 2.0
        dx = pos.x() - cx
        dy = pos.y() - cy
        dist = math.hypot(dx, dy)
        if dist < self.inner_radius or dist > self.outer_radius + 10:
            return -1
        acts = self.actions
        n = len(acts)
        if n == 0:
            return -1
        angle = (math.degrees(math.atan2(dy, dx)) + 90.0) % 360.0
        span = 360.0 / n
        offset = angle % span
        half_gap = _slice_gap_degrees(n) / 2.0
        if offset < half_gap or offset > span - half_gap:
            return -1
        return int(angle // span) % n

    def _activate_slice(self, idx):
        acts = self.actions
        if not (0 <= idx < len(acts)):
            return
        item = acts[idx]
        if item.get("is_chapter") and not self.in_sub_bab:
            self.enter_chapter(idx)
            return
        action_id = item["id"]
        files_copy = list(self.files)
        self._anim_timer.stop()
        self.hide()
        self.action_selected.emit(files_copy, action_id)

    def update_external_hover(self, global_x, global_y):
        if not self.isVisible():
            return
        local_pos = self.mapFromGlobal(QPoint(global_x, global_y))
        idx = self._hit_test_slice(local_pos)
        if idx != self.hovered_index:
            self.hovered_index = idx
            self._dwell_idx = idx
            self._dwell_start = time.time()
            self._start_anim()
        elif not self.in_sub_bab and 0 <= idx < len(self.chapters):
            if self._dwell_idx == idx and (time.time() - self._dwell_start) >= 0.36:
                self.enter_chapter(idx)

    def handle_external_release(self, global_x, global_y):
        if not self.isVisible():
            return
        local_pos = self.mapFromGlobal(QPoint(global_x, global_y))
        idx = self._hit_test_slice(local_pos)
        acts = self.actions
        if 0 <= idx < len(acts):
            item = acts[idx]
            if item.get("is_chapter") and not self.in_sub_bab:
                self.enter_chapter(idx)
                return
            self._activate_slice(idx)
        else:
            cx = self.win_size / 2.0
            cy = self.win_size / 2.0
            if math.hypot(local_pos.x() - cx, local_pos.y() - cy) < self.inner_radius:
                self._anim_timer.stop()
                self.hide()
                self.menu_closed.emit()
            else:
                self.update()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        idx = self._hit_test_slice(event.pos())
        if idx != self.hovered_index:
            self.hovered_index = idx
            self._dwell_idx = idx
            self._dwell_start = time.time()
            self._start_anim()
        elif not self.in_sub_bab and 0 <= idx < len(self.chapters):
            if self._dwell_idx == idx and (time.time() - self._dwell_start) >= 0.36:
                self.enter_chapter(idx)
        event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        dropped = [u.toLocalFile() for u in urls if u.isLocalFile()]
        if not dropped:
            event.ignore()
            return
        if dropped != self.files:
            # The pointer targeted an action for the previous selection.
            # Show the new categories before letting the user choose an action.
            position = self.mapToGlobal(event.pos())
            self.popup_at(dropped, position.x(), position.y(), self._popup_disabled_actions)
            event.acceptProposedAction()
            return
        idx = self._hit_test_slice(event.pos())
        if 0 <= idx < len(self.actions):
            self._activate_slice(idx)
        event.acceptProposedAction()

    def wheelEvent(self, event):
        if self.flip_with_wheel:
            self.flip_side()
        event.accept()

    def _display_label(self, item):
        if self._lang != "en":
            names = {"Convert": "Konversi", "Tools": "Alat", "PDF Tools": "Alat PDF",
                     "Kompres & Clean": "Kompres PDF", "Combine PDF": "Gabung PDF"}
            return names.get(item["label"], item["label"])
        return item["label"]

    def event(self, event):
        if event.type() == QtCore.QEvent.ToolTip:
            idx = self._hit_test_slice(event.pos())
            if 0 <= idx < len(self.actions):
                item = self.actions[idx]
                label = self._display_label(item)
                if item.get("sub"):
                    label += " · " + item["sub"]
                QtWidgets.QToolTip.showText(event.globalPos(), label, self)
            else:
                QtWidgets.QToolTip.hideText()
            return True
        return super(DonutMenuWidget, self).event(event)

    def mouseMoveEvent(self, event):
        cx = self.win_size / 2.0
        cy = self.win_size / 2.0
        dist = math.hypot(event.pos().x() - cx, event.pos().y() - cy)
        hub_h = dist < self.inner_radius
        idx = self._hit_test_slice(event.pos())
        if idx != self.hovered_index or hub_h != self._hub_hover:
            self.hovered_index = idx
            self._hub_hover = hub_h
            self._start_anim()

    def leaveEvent(self, event):
        if self.hovered_index != -1 or self._hub_hover:
            self.hovered_index = -1
            self._hub_hover = False
            self._start_anim()

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            if self.in_sub_bab:
                self.go_back_to_chapters()
            else:
                self._anim_timer.stop()
                self.hide()
                self.menu_closed.emit()
            return
        if event.button() == Qt.MiddleButton:
            self.flip_side()
            return
        if event.button() == Qt.LeftButton:
            cx = self.win_size / 2.0
            cy = self.win_size / 2.0
            dist = math.hypot(event.pos().x() - cx, event.pos().y() - cy)
            if dist < self.inner_radius:
                if self.in_sub_bab:
                    self.go_back_to_chapters()
                else:
                    self._anim_timer.stop()
                    self.hide()
                    self.menu_closed.emit()
                return
            idx = self._hit_test_slice(event.pos())
            if 0 <= idx < len(self.actions):
                self._activate_slice(idx)

    def changeEvent(self, event):
        if event.type() == QtCore.QEvent.WindowDeactivate and self.isVisible():
            self._anim_timer.stop()
            self.hide()
            self.menu_closed.emit()
        super(DonutMenuWidget, self).changeEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self._anim_timer.stop()
            self.hide()
            self.menu_closed.emit()
        elif event.key() == Qt.Key_Backspace:
            if self.in_sub_bab:
                self.go_back_to_chapters()
        elif event.key() in (Qt.Key_Left, Qt.Key_Up, Qt.Key_Right, Qt.Key_Down):
            count = len(self.actions)
            if count:
                forward = event.key() in (Qt.Key_Right, Qt.Key_Down)
                if self.hovered_index < 0:
                    self.hovered_index = 0 if forward else count - 1
                else:
                    self.hovered_index = (self.hovered_index + (1 if forward else -1)) % count
                self._hub_hover = False
                self._start_anim()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if self.hovered_index >= 0 and not event.isAutoRepeat():
                self._activate_slice(self.hovered_index)
        elif event.key() in (Qt.Key_Tab, Qt.Key_Space):
            self.flip_side()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        cx = self.win_size / 2.0
        cy = self.win_size / 2.0

        e_open = _ease_out_quint(self._open_progress)
        e_trans = _ease_out_quint(self._trans_progress)
        scale = _lerp(0.82, 1.0, e_open) * _lerp(0.92, 1.0, e_trans)

        if self.aero_enabled:
            painter.setOpacity(_lerp(0.0, 1.0, e_open))

        painter.translate(cx, cy)
        painter.scale(scale, scale)
        painter.translate(-cx, -cy)

        bg_col = QColor(self.palette["page"])
        surf_col = QColor(self.palette["surface"])
        alt_col = QColor(self.palette["surfaceAlt"])
        border_col = QColor(self.palette["border"])
        text_col = QColor(self.palette["text"])
        sub_col = QColor(self.palette["textSecondary"])
        accent_col = QColor(self.palette["accent"])

        # Soft Fluent ambient drop shadow when Aero DWM is ON
        if self.aero_enabled:
            grad = QRadialGradient(cx, cy + 6, self.outer_radius + 20)
            grad.setColorAt(0.70, QColor(0, 0, 0, 120))
            grad.setColorAt(0.88, QColor(0, 0, 0, 44))
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(grad))
            sh_r = self.outer_radius + 20
            painter.drawEllipse(QRectF(cx - sh_r, cy - sh_r + 6, sh_r * 2, sh_r * 2))

        # Outer donut backdrop
        bg_ring = QColor(bg_col)
        bg_ring.setAlpha(244 if self.aero_enabled else 255)
        outer_rect = QRectF(cx - self.outer_radius, cy - self.outer_radius, self.outer_radius * 2, self.outer_radius * 2)
        ring_pen = QPen(accent_col if self.in_sub_bab else border_col, 2.0)
        painter.setPen(ring_pen)
        painter.setBrush(QBrush(bg_ring))
        painter.drawEllipse(outer_rect)

        acts = self.actions
        n = len(acts)
        self._ensure_hover_weights()
        if n > 0:
            span_deg = 360.0 / n
            gap_deg = _slice_gap_degrees(n)
            mid_r_base = (self.outer_radius + self.inner_radius) / 2.0
            # Safe chord width so text NEVER clips or overlaps neighboring slices
            chord_w = 2.0 * mid_r_base * math.sin(math.radians((span_deg - gap_deg) / 2.0))
            box_w = max(58.0, min(116.0, chord_w * 0.92))

            for i, act in enumerate(acts):
                hw = self._hover_weights[i] if i < len(self._hover_weights) else 0.0
                r_out = self.outer_radius - 6.0
                r_in = self.inner_radius + 5.0

                start_clock = i * span_deg + gap_deg / 2.0
                sweep_clock = span_deg - gap_deg
                mid_rad = math.radians(start_clock + sweep_clock / 2.0 - 90.0)
                pop_x = hw * 7.0 * math.cos(mid_rad)
                pop_y = hw * 7.0 * math.sin(mid_rad)
                scx = cx + pop_x
                scy = cy + pop_y

                path = QPainterPath()
                rect_o = QRectF(scx - r_out, scy - r_out, r_out * 2, r_out * 2)
                rect_i = QRectF(scx - r_in, scy - r_in, r_in * 2, r_in * 2)

                start_rad = math.radians(start_clock - 90.0)
                end_rad = math.radians(start_clock + sweep_clock - 90.0)

                path.moveTo(scx + r_in * math.cos(start_rad), scy + r_in * math.sin(start_rad))
                path.lineTo(scx + r_out * math.cos(start_rad), scy + r_out * math.sin(start_rad))
                path.arcTo(rect_o, 90.0 - start_clock, -sweep_clock)
                path.lineTo(scx + r_in * math.cos(end_rad), scy + r_in * math.sin(end_rad))
                path.arcTo(rect_i, 90.0 - (start_clock + sweep_clock), sweep_clock)
                path.closeSubpath()

                slice_accent = QColor(self.palette["accent"])
                dot_accent = QColor(act.get("color", self.palette["accent"]))
                fill_c = _lerp_color(surf_col, slice_accent, hw * 0.88)
                if self.aero_enabled:
                    base_a = int(round(255 * max(0.35, min(1.0, self.slice_opacity))))
                    fill_c.setAlpha(int(_lerp(base_a, min(255, base_a + 12), hw)))
                edge_c = _lerp_color(border_col, slice_accent, hw)

                painter.setPen(QPen(edge_c, _lerp(1.0, 1.8, hw)))
                painter.setBrush(QBrush(fill_c))
                painter.drawPath(path)

                mid_r = (r_out + r_in) / 2.0
                tx = scx + mid_r * math.cos(mid_rad)
                ty = scy + mid_r * math.sin(mid_rad)

                # Vector SVG icon for Bab / colored dot for Sub-Bab (DonutMenu.cs on-accent contrast)
                on_accent = QColor(self.palette.get("onAccent", "#FFFFFF"))
                icon_col = _lerp_color(dot_accent, on_accent, hw)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(icon_col))
                if act.get("is_chapter"):
                    icon = "refresh" if act.get("id") == "chap_convert" else act.get("icon", "file")
                    ic_pm = get_svg_pixmap(icon, icon_col.name(), 16)
                    painter.drawPixmap(int(tx - 8), int(ty - 27), ic_pm)
                else:
                    dot_r = _lerp(3.2, 4.2, hw)
                    painter.drawEllipse(QPointF(tx, ty - 16), dot_r, dot_r)

                # Auto-fit label & sub font so text NEVER clips!
                lbl_col = QColor(readable_color(_lerp_color(text_col, on_accent, hw).name(), fill_c.name()))
                start_pt = 10 if act.get("is_chapter") else (8 if n > 9 else 9)
                label = self._display_label(act)
                lbl_font = _fit_font(label, "Segoe UI", start_pt, 6, True, box_w - 4.0)
                painter.setFont(lbl_font)
                painter.setPen(lbl_col)
                label = QFontMetrics(lbl_font).elidedText(label, Qt.ElideRight, int(box_w - 4))
                painter.drawText(QRectF(tx - box_w / 2.0, ty - 11, box_w, 20), Qt.AlignCenter, label)

                if self.show_captions:
                    sub_txt = act["sub"] + (" ›" if act.get("is_chapter") else "")
                    sub_font = _fit_font(sub_txt, "Segoe UI", 7, 5, False, box_w - 4.0)
                    painter.setFont(sub_font)
                    painter.setPen(QColor(readable_color(_lerp_color(sub_col, on_accent, hw * 0.9).name(), fill_c.name())))
                    caption = QFontMetrics(sub_font).elidedText(sub_txt, Qt.ElideRight, int(box_w - 4))
                    painter.drawText(QRectF(tx - box_w / 2.0, ty + 8, box_w, 15), Qt.AlignCenter, caption)

        # Center Hub (DonutMenu.cs: clean SurfaceBrush + SubtleBorderBrush, danger tint when hovered)
        hub_r = self.inner_radius - 3.0
        hub_rect = QRectF(cx - hub_r, cy - hub_r, hub_r * 2, hub_r * 2)
        danger_col = QColor(self.palette.get("danger", "#C73A39"))
        if self._hub_hover and not self.in_sub_bab:
            hub_bg = _lerp_color(surf_col, danger_col, 0.16)
            hub_border = danger_col
        else:
            hub_bg = QColor(alt_col if self._hub_hover else surf_col)
            hub_border = accent_col if self.in_sub_bab else border_col
        if self.aero_enabled:
            hub_bg.setAlpha(248)
        painter.setPen(QPen(hub_border, 1.8 if not self._hub_hover else 2.2))
        painter.setBrush(QBrush(hub_bg))
        painter.drawEllipse(hub_rect)

        cnt = len(self.files)
        main_ext = ""
        if self.files:
            ext0 = os.path.splitext(self.files[0])[1].lstrip(".").upper()
            main_ext = ext0 if ext0 else "FOLDER"

        hub_w = (self.inner_radius * 2) - 18.0
        if self.in_sub_bab:
            ch_lbl = self._display_label(self.chapters[self.active_chapter_idx])
            painter.setFont(_fit_font(ch_lbl, "Segoe UI", 9, 7, True, hub_w))
            painter.setPen(QColor(readable_color(accent_col.name(), hub_bg.name())))
            painter.drawText(QRectF(cx - hub_w / 2.0, cy - 34, hub_w, 20), Qt.AlignCenter, ch_lbl)

            title_sub = "{0} × {1}".format(cnt, main_ext) if main_ext else "{0} File".format(cnt)
            painter.setFont(_fit_font(title_sub, "Segoe UI", 7, 6, False, hub_w))
            painter.setPen(sub_col)
            painter.drawText(QRectF(cx - hub_w / 2.0, cy - 12, hub_w, 16), Qt.AlignCenter, title_sub)

            painter.setFont(QFont("Segoe UI", 8, QFont.Bold))
            painter.setPen(QColor(readable_color(accent_col.name(), hub_bg.name())))
            painter.drawText(QRectF(cx - hub_w / 2.0, cy + 10, hub_w, 20), Qt.AlignCenter, "‹ Back" if self._lang == "en" else "‹ Kembali")
        else:
            title_hub = "{0} × {1}".format(cnt, main_ext) if main_ext else "{0} File".format(cnt)
            painter.setFont(_fit_font(title_hub, "Segoe UI", 9, 7, True, hub_w))
            painter.setPen(text_col)
            painter.drawText(QRectF(cx - hub_w / 2.0, cy - 34, hub_w, 20), Qt.AlignCenter, title_hub)

            painter.setFont(QFont("Segoe UI", 7))
            painter.setPen(sub_col)
            painter.drawText(QRectF(cx - hub_w / 2.0, cy - 11, hub_w, 20), Qt.AlignCenter, "Choose a category" if self._lang == "en" else "Pilih kategori")

            painter.setFont(QFont("Segoe UI", 7))
            painter.setPen(QColor(self.palette.get("danger", "#F38BA8")))
            painter.drawText(QRectF(cx - hub_w / 2.0, cy + 14, hub_w, 18), Qt.AlignCenter, "↑ ↓ · Enter")


class FloatingBadgeWidget(QtWidgets.QWidget):
    files_dropped = pyqtSignal(list, int, int)
    open_home_requested = pyqtSignal()
    position_changed = pyqtSignal(int, int)

    def __init__(self, palette):
        super(FloatingBadgeWidget, self).__init__(None)
        self.palette = palette
        self.busy = False
        self.pct = 0
        self.ring_style = "arc"
        self.drag_offset = None
        self.size_px = 68

        self.setFixedSize(self.size_px, self.size_px)
        self.setAcceptDrops(True)
        self.setToolTip("Progres File")
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
        )
        icon_file = get_resource_path(os.path.join("assets", "filee.png"))
        self.logo_pix = QPixmap(icon_file) if os.path.exists(icon_file) else QPixmap()
        self._apply_window_transparency_mode()

    def _apply_window_transparency_mode(self):
        if is_dwm_aero_enabled():
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.clearMask()
        else:
            self.setAttribute(Qt.WA_TranslucentBackground, False)
            self.setMask(QRegion(2, 2, self.size_px - 4, self.size_px - 4, QRegion.Ellipse))

    def update_palette(self, palette):
        self.palette = palette
        self.update()

    def set_progress(self, busy, pct=0):
        self.busy = busy
        self.pct = pct
        self.update()

    def set_ring_style(self, style):
        self.ring_style = "ticks" if str(style).lower() == "ticks" else "arc"
        self.update()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        paths = [u.toLocalFile() for u in urls if u.isLocalFile() and os.path.exists(u.toLocalFile())]
        if paths:
            gpos = self.mapToGlobal(event.pos())
            self.files_dropped.emit(paths, gpos.x(), gpos.y())
        event.acceptProposedAction()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.drag_offset is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPos() - self.drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event):
        if self.drag_offset is not None:
            self.drag_offset = None
            self.position_changed.emit(self.x(), self.y())

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.open_home_requested.emit()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        bg = QColor(self.palette["surface"])
        if is_dwm_aero_enabled():
            bg.setAlpha(240)
        accent = QColor(self.palette["accent"])
        border = QColor(self.palette["border"])
        rect = QRectF(4, 4, self.size_px - 8, self.size_px - 8)

        p.setPen(QPen(accent if self.busy else border, 2.2))
        p.setBrush(QBrush(bg))
        p.drawEllipse(rect)

        if self.busy:
            if self.ring_style == "ticks":
                cx = self.size_px / 2.0
                cy = self.size_px / 2.0
                r_o = self.size_px / 2.0 - 7.0
                r_i = r_o - 5.5
                total_ticks = 32
                lit = int(round(total_ticks * max(0, min(100, self.pct)) / 100.0))
                dim_col = QColor(self.palette.get("border", "#454542"))
                for ti in range(total_ticks):
                    ang = math.radians(ti * (360.0 / total_ticks) - 90.0)
                    p.setPen(QPen(accent if ti < lit else dim_col, 1.8, Qt.SolidLine, Qt.RoundCap))
                    p.drawLine(
                        QPointF(cx + r_i * math.cos(ang), cy + r_i * math.sin(ang)),
                        QPointF(cx + r_o * math.cos(ang), cy + r_o * math.sin(ang)),
                    )
            else:
                pen_arc = QPen(accent, 4.5)
                pen_arc.setCapStyle(Qt.RoundCap)
                p.setPen(pen_arc)
                p.drawArc(rect.adjusted(2, 2, -2, -2), 90 * 16, int(-3.6 * self.pct * 16))
            p.setPen(QColor(self.palette["text"]))
            p.setFont(QFont("Segoe UI", 9, QFont.Bold))
            p.drawText(rect, Qt.AlignCenter, "{0}%".format(self.pct))
        elif not self.logo_pix.isNull():
            scaled = self.logo_pix.scaled(38, 38, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawPixmap((self.size_px - scaled.width()) // 2, (self.size_px - scaled.height()) // 2, scaled)
        else:
            p.setPen(accent)
            p.setFont(QFont("Segoe UI", 14, QFont.Bold))
            p.drawText(rect, Qt.AlignCenter, "F")
