"""Native local simulator controls and replay; no screenshots or API calls."""
import copy
import html
import json
import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel,
    QMessageBox, QPushButton, QSlider, QSpinBox, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from simulation.season19 import Cancelled, Season19, distance
from simulation.portraits import portrait_path


def _format_mana(cur, max_mana, api=''):
    if not max_mana:
        return 'Nội tại (0/0)'
    if api == 'DA_Gnar19' and max_mana == 3:
        return f'{round(cur)}/{round(max_mana)} đòn'
    if api == 'DA_Jhin19' and max_mana == 4:
        return f'{round(cur)}/{round(max_mana)} phát'
    if api == 'DA_Smeech19' and max_mana == 4:
        return f'{round(cur)}/{round(max_mana)}s'
    return f'{round(cur)}/{round(max_mana)}'


class BattleWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    advanced = Signal(int, int)

    def __init__(self, own, enemy, options, parent=None):
        super().__init__(parent)
        self.own, self.enemy, self.options = copy.deepcopy(own), copy.deepcopy(enemy), options

    def run(self):
        try:
            result = Season19().simulate(self.own, self.enemy, **self.options,
                progress=lambda done, total: self.advanced.emit(done, total),
                cancelled=self.isInterruptionRequested)
            self.completed.emit(result)
        except Cancelled:
            self.failed.emit('Đã dừng mô phỏng; không có kết quả hoàn chỉnh.')
        except Exception as exc:
            self.failed.emit(str(exc))


class ReplayBoard(QWidget):
    def __init__(self):
        super().__init__()
        self.frame = None
        self.portraits = {}
        self.item_pictures = {}
        self.setMinimumHeight(310)
        self.setAccessibleName('Diễn biến bàn đấu giả lập')

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = min(self.width() / 8, self.height() / 7.9)
        radius = size * 0.48
        origin_x = (self.width() - 7.5 * size) / 2 + size / 2
        origin_y = (self.height() - 7 * 0.866 * size) / 2
        centers = {}
        for row in range(8):
            for col in range(7):
                x, y = origin_x + (col + 0.5 * (row % 2)) * size, origin_y + row * size * 0.866
                centers[col, row] = (x, y)
                polygon = QPolygonF([
                    QPointF(x + radius * math.cos(math.radians(30 + 60 * i)),
                            y + radius * math.sin(math.radians(30 + 60 * i)))
                    for i in range(6)
                ])
                painter.setBrush(QColor('#17263a' if row >= 4 else '#302336'))
                painter.setPen(QColor('#354866'))
                painter.drawPolygon(polygon)
        if not self.frame:
            return
        for effect in self.frame.get('effects', []):
            kind = effect['kind']
            color = QColor('#9be8db' if effect['side'] == 0 else '#ffafc4')
            if kind in ['web', 'confetti', 'projectile', 'item_zap', 'item_execute']:
                a, b = centers[tuple(effect['source'])], centers[tuple(effect['center'])]
                line_col = QColor('#66d9ff') if kind == 'item_zap' else QColor('#ff4d6d') if kind == 'item_execute' else color
                painter.setPen(QPen(line_col, 2.5 if kind.startswith('item_') or kind == 'projectile' else 2))
                painter.drawLine(QPointF(*a), QPointF(*b))
            elif kind in ['chandelier', 'disco_ball', 'sona_wave']:
                cx, cy = centers[tuple(effect['center'])]
                ring_col = QColor('#ffd43b') if kind == 'chandelier' else QColor('#e599f7') if kind == 'disco_ball' else QColor('#74c0fc')
                fill = QColor(ring_col); fill.setAlpha(45)
                painter.setBrush(fill); painter.setPen(QPen(ring_col, 2.5))
                rad = size * (1.8 if kind == 'chandelier' else 2.2 if kind == 'sona_wave' else max(0.6, effect.get('radius', 1) * 0.6))
                painter.drawEllipse(QPointF(cx, cy), rad, rad)
            elif kind in ['item_shield', 'item_stasis', 'item_heal']:
                cx, cy = centers[tuple(effect['center'])]
                ring_col = QColor('#5ce88a') if kind == 'item_heal' else QColor('#ffe066') if kind == 'item_stasis' else QColor('#f3d27a')
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(ring_col, 2.5))
                painter.drawEllipse(QPointF(cx, cy - size * 0.04), size * 0.36, size * 0.36)
            elif kind == 'item_burn':
                cx, cy = centers[tuple(effect['center'])]
                fill = QColor('#ff6b3d'); fill.setAlpha(75)
                painter.setBrush(fill); painter.setPen(QPen(QColor('#ff7b47'), 1.5))
                painter.drawPolygon(QPolygonF([
                    QPointF(cx + radius * math.cos(math.radians(30 + 60 * i)),
                            cy + radius * math.sin(math.radians(30 + 60 * i)))
                    for i in range(6)
                ]))
            elif effect.get('cells'):
                color.setAlpha(65)
                painter.setBrush(color)
                painter.setPen(QPen(QColor('#edc66d'), 1))
                for pos in effect['cells']:
                    pt = centers.get(tuple(pos))
                    if pt:
                        x, y = pt
                        painter.drawPolygon(QPolygonF([
                            QPointF(x + radius * math.cos(math.radians(30 + 60 * i)),
                                    y + radius * math.sin(math.radians(30 + 60 * i)))
                            for i in range(6)
                        ]))
            else:
                if kind == 'item_thorns':
                    color = QColor('#f59f00')
                color.setAlpha(65)
                painter.setBrush(color)
                painter.setPen(QPen(QColor('#edc66d'), 1))
                for pos, (x, y) in centers.items():
                    if distance(pos, tuple(effect['center'])) <= effect.get('radius', 0):
                        painter.drawPolygon(QPolygonF([
                            QPointF(x + radius * math.cos(math.radians(30 + 60 * i)),
                                    y + radius * math.sin(math.radians(30 + 60 * i)))
                            for i in range(6)
                        ]))
        for unit in self.frame['units']:
            if unit['hp'] <= 0:
                continue
            x, y = centers[tuple(unit['pos'])]
            painter.setBrush(QColor('#247f83' if unit['side'] == 0 else '#a04d65'))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(x, y - size * 0.04), size * 0.30, size * 0.30)
            api = unit['apiName']
            if api not in self.portraits:
                filename = portrait_path(api)
                self.portraits[api] = QPixmap(str(filename)).scaled(
                    96, 96, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                ) if filename else QPixmap()
            pixmap = self.portraits[api]
            if not pixmap.isNull():
                painter.save()
                clip = QPainterPath()
                clip.addEllipse(QPointF(x, y - size * 0.07), size * 0.27, size * 0.27)
                painter.setClipPath(clip)
                painter.drawPixmap(
                    QRectF(x - size * 0.27, y - size * 0.34, size * 0.54, size * 0.54),
                    pixmap, QRectF(pixmap.rect()),
                )
                painter.restore()
            font = painter.font()
            font.setPixelSize(max(7, int(size * 0.16)))
            painter.setFont(font)
            painter.setPen(QColor('#edc66d'))
            painter.drawText(int(x - size * 0.35), int(y - size * 0.50), int(size * 0.7), int(size * 0.18),
                             Qt.AlignmentFlag.AlignCenter, '★' * unit['star'])
            for index, item_api in enumerate(unit['items']):
                if item_api not in self.item_pictures:
                    filename = portrait_path(item_api, 'items')
                    self.item_pictures[item_api] = QPixmap(str(filename)) if filename else QPixmap()
                image = self.item_pictures[item_api]
                if not image.isNull():
                    painter.drawPixmap(
                        QRectF(x - len(unit['items']) * size * 0.09 + index * size * 0.18, y - size * 0.02, size * 0.17, size * 0.17),
                        image, QRectF(image.rect()),
                    )
            # HP bar + shield overlay
            bx, bw = int(x - size * 0.34), max(14, int(size * 0.68))
            by_hp = int(y + size * 0.17)
            painter.fillRect(bx, by_hp, bw, 4, QColor('#121a28'))
            hp_ratio = max(0.0, min(1.0, unit['hp'] / max(1.0, unit['max_hp'])))
            painter.fillRect(bx, by_hp, int(bw * hp_ratio), 4, QColor('#73de95'))
            if unit.get('shield', 0) > 0:
                sh_w = max(2, int(bw * min(1.0, unit['shield'] / max(1.0, unit['max_hp']))))
                painter.fillRect(bx + bw - sh_w, by_hp, sh_w, 4, QColor('#f3d27a'))
            # Mana bar
            by_mp = by_hp + 5
            painter.fillRect(bx, by_mp, bw, 3, QColor('#121a28'))
            max_mana = unit.get('max_mana', 0)
            if max_mana > 0:
                mp_ratio = max(0.0, min(1.0, unit.get('mana', 0) / max_mana))
                painter.fillRect(bx, by_mp, int(bw * mp_ratio), 3, QColor('#47b8ff'))
            else:
                painter.fillRect(bx, by_mp, bw, 3, QColor('#2d3f59'))
            # Compact HP/Mana label
            painter.setPen(QColor('#ffffff'))
            painter.drawText(int(x - size * 0.48), by_mp + 4, int(size * 0.96), int(size * 0.18),
                             Qt.AlignmentFlag.AlignCenter, unit['name'][:8])
            painter.setPen(QColor('#8ad4ff'))
            mp_short = f"{round(unit.get('mana', 0))}/{round(max_mana)}" if max_mana > 0 else 'NT'
            painter.drawText(int(x - size * 0.50), by_mp + int(size * 0.19), int(size * 1.0), int(size * 0.17),
                             Qt.AlignmentFlag.AlignCenter, f"{round(unit['hp'])} · {mp_short}")
            # Bonus HP & Shield badges
            if unit.get('bonus_hp', 0) > 0:
                painter.setPen(QColor('#7ef2a1'))
                painter.drawText(int(x - size * 0.48), int(y - size * 0.16), '+' + str(round(unit['bonus_hp'])))
            if unit.get('shield', 0) > 0:
                painter.setPen(QColor('#f4d58a'))
                painter.drawText(int(x + size * 0.22), int(y - size * 0.16), '+' + str(round(unit['shield'])))


class BattlePanel(QWidget):
    def __init__(self, catalog, editor_class, source_boards, parent=None):
        super().__init__(parent)
        self.catalog, self.source_boards = catalog, source_boards
        self.worker = None
        self.result = None
        self.frames = []
        engine_meta = Season19()
        skill_count = len(engine_meta.rules['skills'])
        trait_count = len(engine_meta.rules.get('traits', {}))
        aug_rules = engine_meta.rules.get('augments', {})
        combat_aug_count = sum(1 for a in aug_rules.values() if a.get('kind') == 'combat')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 0)
        note = QLabel(f'S19 • mô hình thử nghiệm chạy CPU, 0 token (đủ {skill_count} tướng, 33 nội tại, {trait_count} tộc/hệ, 140 đồ và {combat_aug_count}/{len(aug_rules)} lõi giao tranh). % thuộc mô hình, chưa xác nhận bằng trận thật.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.pages = QTabWidget()
        layout.addWidget(self.pages, 1)
        self.own = editor_class(catalog, 'Bàn của tôi • giả lập', self.invalidate)
        self.enemy = editor_class(catalog, 'Bàn đối thủ • giả lập', self.invalidate)
        self.pages.addTab(self.own, 'Tôi')
        self.pages.addTab(self.enemy, 'Đối thủ')
        aug_page = QWidget()
        aug_layout = QVBoxLayout(aug_page)
        tier_label = {'silver': 'Bạc', 'gold': 'Vàng', 'prismatic': 'KC'}
        sorted_augs = sorted(
            aug_rules.items(),
            key=lambda kv: (0 if kv[1].get('kind') == 'combat' else 1, kv[1].get('display', kv[0])),
        )
        self.own_aug_boxes = []
        self.enemy_aug_boxes = []
        for title, target_list in [('Lõi công nghệ của tôi (tối đa 3):', self.own_aug_boxes), ('Lõi công nghệ đối thủ (tối đa 3):', self.enemy_aug_boxes)]:
            aug_layout.addWidget(QLabel(title))
            for idx in range(3):
                cb = QComboBox()
                cb.addItem(f'— Không chọn lõi {idx + 1} —', '')
                for api, meta in sorted_augs:
                    kind_tag = '' if meta.get('kind') == 'combat' else (' [Cấp Ấn]' if meta.get('kind') == 'emblem_grant' else ' [KT]')
                    cb.addItem(f"[{tier_label.get(meta.get('tier'), 'Vàng')}] {meta.get('display', api)}{kind_tag}", api)
                cb.currentIndexChanged.connect(self.invalidate)
                target_list.append(cb)
                aug_layout.addWidget(cb)
        aug_layout.addStretch(1)
        self.pages.addTab(aug_page, 'Lõi')
        replay_page = QWidget()
        replay_layout = QVBoxLayout(replay_page)
        self.canvas = ReplayBoard()
        replay_layout.addWidget(self.canvas, 1)
        playback = QHBoxLayout()
        self.play = QPushButton('▶')
        self.play.clicked.connect(self.toggle_play)
        playback.addWidget(self.play)
        self.timeline = QSlider(Qt.Orientation.Horizontal)
        self.timeline.valueChanged.connect(self.show_frame)
        playback.addWidget(self.timeline, 1)
        self.clock = QLabel('0.0s')
        playback.addWidget(self.clock)
        replay_layout.addLayout(playback)
        self.frame_details = QTextBrowser()
        self.frame_details.setOpenExternalLinks(False)
        self.frame_details.setMaximumHeight(125)
        self.frame_details.setPlainText('Chạy mô phỏng để xem chi tiết máu, máu cộng thêm và mana từng tướng theo từng mốc thời gian.')
        replay_layout.addWidget(self.frame_details)
        legend = QLabel('Thanh xanh lá: Máu · vàng: Lá chắn · xanh dương: Mana đầy đủ. Ô sáng: vùng kỹ năng; đường sáng: đòn có mục tiêu.')
        legend.setWordWrap(True)
        replay_layout.addWidget(legend)
        self.pages.addTab(replay_page, 'Diễn biến')
        self.output = QTextBrowser()
        self.output.setOpenExternalLinks(False)
        self.pages.addTab(self.output, 'Kết quả')
        actions = QHBoxLayout()
        self.copy_button = QPushButton('Lấy hai bàn hiện tại')
        self.copy_button.clicked.connect(self.copy_boards)
        actions.addWidget(self.copy_button)
        self.sample = QPushButton('Bàn mẫu S19')
        self.sample.clicked.connect(self.load_sample)
        actions.addWidget(self.sample)
        help_button = QPushButton('Phạm vi hỗ trợ')
        help_button.clicked.connect(self.show_support)
        actions.addWidget(help_button)
        layout.addLayout(actions)
        controls = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.addItem(f'Kỹ năng, nội tại, {trait_count} tộc/hệ & lõi • {skill_count}/94 tướng', 'skills')
        self.mode.addItem('Chỉ đánh thường • 94 tướng', 'basic')
        self.mode.currentIndexChanged.connect(self.invalidate)
        controls.addWidget(self.mode, 1)
        self.trials = QSpinBox()
        self.trials.setRange(1, 1000)
        self.trials.setValue(100)
        self.trials.setPrefix('Lượt: ')
        self.trials.valueChanged.connect(self.invalidate)
        controls.addWidget(self.trials)
        layout.addLayout(controls)
        run_line = QHBoxLayout()
        self.seed = QSpinBox()
        self.seed.setRange(0, 2147483647)
        self.seed.setValue(1901)
        self.seed.setPrefix('Seed: ')
        self.seed.valueChanged.connect(self.invalidate)
        run_line.addWidget(self.seed)
        self.start = QPushButton('Giả lập trận chiến')
        self.start.clicked.connect(self.run)
        run_line.addWidget(self.start, 1)
        self.stop = QPushButton('Dừng')
        self.stop.setEnabled(False)
        self.stop.clicked.connect(self.cancel)
        run_line.addWidget(self.stop)
        self.export = QPushButton('Lưu JSON')
        self.export.setEnabled(False)
        self.export.clicked.connect(self.export_result)
        run_line.addWidget(self.export)
        layout.addLayout(run_line)
        self.status = QLabel('Thêm tướng hoặc chọn Bàn mẫu S19 để chạy.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.timer = QTimer(self)
        self.timer.setInterval(160)
        self.timer.timeout.connect(self.advance_frame)
        self.output.setPlainText('Kết quả sẽ gồm tỷ lệ của mô hình, máu tối đa/máu cộng thêm, mana, sát thương/hồi máu/lá chắn trung bình và diễn biến lượt đầu. Không gọi Codex hoặc dịch vụ AI.')

    def invalidate(self, *args):
        self.result = None
        self.frames = []
        if hasattr(self, 'timer'):
            self.timer.stop()
        if hasattr(self, 'export'):
            self.export.setEnabled(False)
        if hasattr(self, 'canvas'):
            self.canvas.frame = None
            self.canvas.update()
        if hasattr(self, 'frame_details'):
            self.frame_details.setPlainText('Bàn đấu hoặc cấu hình đã đổi. Chạy lại để xem diễn biến mới.')
        if hasattr(self, 'play'):
            self.play.setText('▶')
        if hasattr(self, 'output'):
            self.output.setPlainText('Bàn đấu hoặc cấu hình đã đổi. Chạy lại mô phỏng để có kết quả mới.')

    def copy_boards(self):
        own, enemy = self.source_boards()
        self.own.apply(copy.deepcopy(own))
        self.enemy.apply(copy.deepcopy(enemy))

    def load_sample(self):
        data = json.loads((Path(__file__).resolve().parents[1] / 'examples/simulator-set19.json').read_text(encoding='utf-8'))
        for side in data.values():
            for unit in side:
                unit['items'] = [next(e['data']['name'] for e in self.catalog.entries.values()
                    if e['kind'] == 'items' and e['data']['apiName'] == item) for item in unit['items']]
        self.own.apply(data['own'])
        self.enemy.apply(data['enemy'])

    def show_support(self):
        try:
            engine = Season19()
            champions = [
                engine.names.get(u['name'], u['name']) + (' [NT]' if engine.rules['skills'][u['apiName']].get('has_passive') else '')
                for u in engine.champions if u['apiName'] in engine.rules['skills']
            ]
            names = sorted({engine.names.get(item['name'], item['name']) for item in engine.items.values() if item['apiName'] in engine.rules['items']})
            QMessageBox.information(
                self, 'Phạm vi mô phỏng S19',
                f'Kỹ năng/nội tại thử nghiệm ({len(champions)}/94): ' + ', '.join(champions)
                + f'\n\nTrang bị hỗ trợ ({len(names)}/140): ' + ', '.join(names)
                + '\n\n' + '\n\n'.join(engine.limitations(self.mode.currentData())),
            )
        except ValueError as exc:
            self.status.setText(str(exc))

    def _selected_augments(self, boxes):
        return [cb.currentData() for cb in boxes if cb.currentData()]

    def run(self):
        if self.worker is not None:
            return
        own_augs = self._selected_augments(self.own_aug_boxes)
        enemy_augs = self._selected_augments(self.enemy_aug_boxes)
        options = {
            'mode': self.mode.currentData(),
            'trials': self.trials.value(),
            'seed': self.seed.value(),
            'own_augments': own_augs,
            'enemy_augments': enemy_augs,
        }
        try:
            engine = Season19()
            engine.prepare(self.own.board, 0, options['mode'])
            engine.prepare(self.enemy.board, 1, options['mode'])
            engine.prepare_augments(own_augs)
            engine.prepare_augments(enemy_augs)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.invalidate()
        self.set_running(True)
        self.status.setText('Đang giả lập trên CPU…')
        self.worker = BattleWorker(self.own.board, self.enemy.board, options, self)
        self.worker.advanced.connect(lambda done, total: self.status.setText(f'Đang giả lập: {done}/{total} lượt'))
        self.worker.completed.connect(self.completed)
        self.worker.failed.connect(self.status.setText)
        self.worker.finished.connect(self.finished)
        self.worker.start()

    def set_running(self, running):
        for widget in [self.own, self.enemy, self.mode, self.trials, self.seed, self.start, self.sample, self.copy_button, *self.own_aug_boxes, *self.enemy_aug_boxes]:
            widget.setEnabled(not running)
        self.stop.setEnabled(running)

    def completed(self, result):
        self.result = result
        self.frames = result['replay']
        self.export.setEnabled(True)
        self.timeline.setRange(0, max(0, len(self.frames) - 1))
        self.timeline.setValue(0)
        self.show_frame(0)
        rate = 'Chưa phân định' if result['model_win_pct'] is None else f"{result['model_win_pct']:.1f}%"
        esc = html.escape
        parts = [
            f'<h2>Tôi thắng trong mô hình: {rate}</h2>',
            f"<p>{result['own_wins']} thắng · {result['enemy_wins']} thua · {result['draws']} hòa · {result['unresolved']} chưa phân định / {result['trials']} lượt</p>",
            '<p><b>Chưa phải xác suất thắng trận thật.</b> Đã áp dụng kỹ năng/nội tại/tộc-hệ và lõi giao tranh thử nghiệm.</p>',
        ]
        for key, label in [('own', 'Tộc/hệ tôi'), ('enemy', 'Tộc/hệ địch')]:
            active_t = [t for t in result.get('traits', {}).get(key, []) if t.get('active', 0) > 0]
            if active_t:
                items_html = '<br>'.join(
                    f"• <b>{esc(t['display'])} ({t['count']}{'★' if t.get('count_mode')=='stars' else ''}/{t['active']})</b>"
                    + (f": {esc(t['effect_vi'])}" if t.get('effect_vi') else '')
                    for t in active_t
                )
                parts.append(f'<p><b>{label}:</b><br>{items_html}</p>')
        for key, label in [('own', 'Lõi của tôi'), ('enemy', 'Lõi đối thủ')]:
            augs = result.get('augments', {}).get(key, [])
            if augs:
                aug_html = '<br>'.join(f"• <b>{esc(a['display'])}</b>: {esc(a.get('summary_vi', ''))}" for a in augs)
                parts.append(f'<p><b>{label}:</b><br>{aug_html}</p>')
        interval = result['model_sampling_interval_95']
        if interval:
            parts.append(f'<p>Khoảng lấy mẫu 95%: {interval[0]:.1f}–{interval[1]:.1f}%. Chỉ đo nhiễu của mô hình, không đo độ chính xác với game.</p>')
        parts.append(f"<p>Giao tranh TB {result['mean_combat_seconds']:.1f}s · CPU {result['compute_seconds']:.2f}s · seed {result['seed']} · 0 lượt gọi LLM</p>")
        parts.append('<table cellspacing="5"><tr><th>Bên / Tướng</th><th>Máu (cộng)</th><th>Mana</th><th>ST TB</th><th>Hồi TB</th><th>Chắn TB</th><th>Chiêu TB</th></tr>')
        for unit in result['units']:
            bonus = round(unit.get('bonus_hp', 0))
            hp_txt = f"{round(unit.get('max_hp', 0))}" + (f" <span style='color:#7ef2a1'>(+{bonus})</span>" if bonus > 0 else '')
            mana_txt = esc(_format_mana(unit.get('start_mana', 0), unit.get('max_mana', 0), unit.get('apiName', '')))
            parts.append(
                '<tr><td>' + esc(('Tôi' if unit['side'] == 0 else 'Địch') + ' / ' + unit['unit'])
                + f"</td><td>{hp_txt}</td><td style='color:#7fd0ff'>{mana_txt}</td>"
                + f"<td>{unit['damage']:.0f}</td><td>{unit['healing']:.0f}</td><td>{unit['shielding']:.0f}</td><td>{unit['casts']:.1f}</td></tr>"
            )
        parts.append('</table><h3>Giới hạn mô hình</h3><p>' + '<br><br>'.join(esc(text) for text in result['limitations']) + '</p>')
        self.output.setHtml(''.join(parts))
        self.pages.setCurrentWidget(self.output)
        self.status.setText('Đã chạy xong. Mở Diễn biến để xem lượt đầu hoặc lưu JSON để kiểm tra.')

    def finished(self):
        worker = self.worker
        self.worker = None
        self.set_running(False)
        if worker:
            worker.deleteLater()

    def cancel(self):
        if self.worker:
            self.worker.requestInterruption()
            self.status.setText('Đang dừng…')

    def shutdown(self):
        self.timer.stop()
        if self.worker:
            self.worker.requestInterruption()
            self.worker.wait()

    def show_frame(self, index):
        if not self.frames:
            return
        frame = self.frames[index]
        self.canvas.frame = frame
        self.canvas.update()
        self.clock.setText(f"{frame['time']:.1f}s")
        esc = html.escape
        lines = []
        for u in frame['units']:
            side = 'Tôi' if u['side'] == 0 else 'Địch'
            color = '#9be8db' if u['side'] == 0 else '#ffafc4'
            bonus = round(u.get('bonus_hp', 0))
            bonus_parts = []
            if round(u.get('item_bonus_hp', 0)) > 0:
                bonus_parts.append(f"đồ +{round(u['item_bonus_hp'])}")
            if round(u.get('trait_bonus_hp', 0)) > 0:
                bonus_parts.append(f"tộc/hệ +{round(u['trait_bonus_hp'])}")
            if round(u.get('augment_bonus_hp', 0)) > 0:
                bonus_parts.append(f"lõi +{round(u['augment_bonus_hp'])}")
            if round(u.get('skill_bonus_hp', 0)) > 0:
                bonus_parts.append(f"chiêu/NT +{round(u['skill_bonus_hp'])}")
            bonus_str = f" <span style='color:#7ef2a1'>(+{bonus}: {', '.join(bonus_parts)})</span>" if bonus > 0 else ''
            shield_str = f" · <span style='color:#f3d27a'>Chắn +{round(u['shield'])}</span>" if round(u.get('shield', 0)) > 0 else ''
            heal_str = f" · Hồi +{round(u['healing'])}" if round(u.get('healing', 0)) > 0 else ''
            mana_str = esc(_format_mana(u.get('mana', 0), u.get('max_mana', 0), u.get('apiName', '')))
            dead_str = " <span style='color:#9cadc7'>[Hạ gục]</span>" if u['hp'] <= 0 else ''
            lines.append(
                f"<div style='margin:2px 0'><b style='color:{color}'>{side} · {esc(u['name'])}</b>{dead_str} — "
                f"Máu {round(u['hp'])}/{round(u['max_hp'])}{bonus_str}{shield_str}{heal_str} · "
                f"<span style='color:#7fd0ff'>Mana {mana_str}</span> · Chiêu {u['casts']}</div>"
            )
        self.frame_details.setHtml(''.join(lines))

    def advance_frame(self):
        value = self.timeline.value() + 1
        if value > self.timeline.maximum():
            self.timer.stop()
            self.play.setText('▶')
        else:
            self.timeline.setValue(value)

    def toggle_play(self):
        if not self.frames:
            return
        if self.timer.isActive():
            self.timer.stop()
            self.play.setText('▶')
        else:
            if self.timeline.value() == self.timeline.maximum():
                self.timeline.setValue(0)
            self.timer.start()
            self.play.setText('Ⅱ')

    def export_result(self):
        if not self.result:
            return
        filename, _ = QFileDialog.getSaveFileName(self, 'Lưu kết quả mô phỏng', 's19-battle.json', 'JSON (*.json)')
        if filename:
            try:
                Path(filename).write_text(json.dumps(self.result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            except OSError as exc:
                self.status.setText(str(exc))
