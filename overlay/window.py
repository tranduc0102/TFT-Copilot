"""Small native, always-on-top reference and manual board-comparison window."""
import ctypes
import json
import os
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QComboBox, QCompleter, QDialog, QDialogButtonBox,
    QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMenu, QMessageBox, QPushButton, QSizeGrip, QSlider, QSpinBox,
    QSplitter, QSystemTrayIcon, QTabWidget, QTextBrowser,
    QVBoxLayout, QWidget)

from .catalog import Catalog, KINDS
from .matchup import compare, validate_board
from simulation.coverage import status_text

STYLE = """
QWidget { background:#121a29; color:#e1e9f8; font:13px 'Segoe UI'; }
QLabel#title { color:#edc66d; font-size:18px; font-weight:700; }
QLabel#dim { color:#97a8c2; font-size:11px; }
QLabel#metric { color:#79d6bf; font-size:16px; font-weight:600; }
QPushButton, QComboBox, QSpinBox, QLineEdit { background:#1d2a40; border:1px solid #354866; border-radius:5px; padding:6px; }
QPushButton:hover { border-color:#edc66d; }
QPushButton:checked { background:#6e5724; border-color:#edc66d; }
QPushButton:disabled { color:#7b899e; }
QListWidget, QTextBrowser { border:1px solid #30415c; border-radius:6px; background:#101725; }
QListWidget::item { padding:9px 6px; border-bottom:1px solid #24334a; }
QListWidget::item:selected { background:#2a3c56; color:white; }
QTabBar::tab { background:#1d2a40; padding:8px 12px; }
QTabBar::tab:selected { color:#edc66d; border-bottom:2px solid #edc66d; }
QTextBrowser { padding:8px; }
QSlider::groove:horizontal { background:#354866; height:4px; }
QSlider::handle:horizontal { background:#edc66d; width:10px; margin:-5px 0; }
"""


def label(text, dim=False):
    widget = QLabel(text)
    widget.setWordWrap(True)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if dim:
        widget.setObjectName('dim')
    return widget


def searchable_combo(names):
    combo = QComboBox()
    combo.addItems(names)
    combo.setEditable(True)
    combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    combo.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
    combo.completer().setFilterMode(Qt.MatchFlag.MatchContains)
    combo.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    return combo


class GlobalHotkey(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self.callback, self.registered, self.user32 = callback, False, None
        if os.name == 'nt':
            self.user32 = ctypes.WinDLL('user32', use_last_error=True)
            self.user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
            self.user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
            self.registered = bool(self.user32.RegisterHotKey(None, 0x5A71, 0x4003, ord('T')))

    def nativeEventFilter(self, event_type, message):
        if self.registered and bytes(event_type) in (b'windows_generic_MSG', b'windows_dispatcher_MSG'):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0312 and msg.wParam == 0x5A71:
                self.callback()
                return True, 0
        return False, 0

    def release(self):
        if self.registered:
            self.user32.UnregisterHotKey(None, 0x5A71)
            self.registered = False


class UnitDialog(QDialog):
    def __init__(self, catalog, unit=None, parent=None):
        super().__init__(parent)
        self.catalog = catalog
        self.setWindowTitle('Tướng trên bàn')
        self.resize(390, 360)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.units = {catalog.name(c['name']): c['name'] for c in catalog.kn.champions}
        self.unit_box = searchable_combo(sorted(self.units))
        self.unit_box.setAccessibleName('Tên tướng')
        self.star = QSpinBox(); self.star.setRange(1, 4); self.star.setValue(1)
        self.row = QSpinBox(); self.row.setRange(0, 3)
        self.col = QSpinBox(); self.col.setRange(0, 6)
        form.addRow('Tướng', self.unit_box)
        form.addRow('Số sao', self.star)
        form.addRow('Hàng • 0 là tiền tuyến', self.row)
        form.addRow('Cột • trái → phải: 0–6', self.col)
        self.items = {'— Không có —': None, **{catalog.name(i['name']): i['name']
                      for group in catalog.kn.items.values() for i in group}}
        self.item_boxes = []
        for i in range(3):
            box = searchable_combo(list(self.items))
            if catalog.version['set'] == 19:
                from simulation.portraits import portrait_path
                for index, canonical_name in enumerate(self.items.values()):
                    if canonical_name:
                        api = catalog.kn.index[canonical_name][1]['apiName']
                        filename = portrait_path(api, 'items')
                        if filename: box.setItemIcon(index, QIcon(str(filename)))
            self.item_boxes.append(box)
            form.addRow(f'Trang bị {i + 1}', box)
        layout.addLayout(form)
        self.error = label('', True); layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.check)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if unit:
            self.unit_box.setCurrentText(catalog.name(unit['unit']))
            self.star.setValue(unit['star']); self.row.setValue(unit['pos'][0]); self.col.setValue(unit['pos'][1])
            for box, item in zip(self.item_boxes, unit['items']):
                box.setCurrentText(catalog.name(item))

    def check(self):
        try:
            if self.unit_box.currentText() not in self.units:
                raise ValueError('Chọn tên tướng trong danh sách.')
            if any(b.currentText() not in self.items for b in self.item_boxes):
                raise ValueError('Chọn tên trang bị trong danh sách.')
            self.result_unit = {'unit': self.units[self.unit_box.currentText()], 'star': self.star.value(),
                'pos': [self.row.value(), self.col.value()],
                'items': [self.items[b.currentText()] for b in self.item_boxes if self.items[b.currentText()]]}
            validate_board(self.catalog, [self.result_unit])
            self.accept()
        except ValueError as exc:
            self.error.setText(str(exc))


class BoardEditor(QWidget):
    def __init__(self, catalog, title, changed, parent=None):
        super().__init__(parent)
        self.catalog, self.changed, self.board = catalog, changed, []
        self.icons = {}
        layout = QVBoxLayout(self); layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label(title))
        self.roster = QListWidget(); self.roster.setMaximumHeight(130)
        self.roster.setAccessibleName(title)
        self.roster.itemDoubleClicked.connect(lambda _: self.edit())
        layout.addWidget(self.roster)
        buttons = QHBoxLayout()
        for text, callback in [('＋ Tướng', self.add), ('Sửa', self.edit), ('Bỏ', self.remove)]:
            button = QPushButton(text); button.clicked.connect(callback); buttons.addWidget(button)
        layout.addLayout(buttons)
        layout.addWidget(label('Hàng 0 ở tiền tuyến; cột nhìn từ phía của bên đó.', True))
        self.grid = QGridLayout(); self.grid.setSpacing(3)
        self.cells = {}
        for row in range(4):
            for col in range(7):
                cell = QPushButton('·'); cell.setMinimumHeight(40); cell.setIconSize(QSize(26, 26))
                cell.setToolTip(f'Hàng {row}, cột {col} • chọn tướng rồi nhấn ô để di chuyển')
                cell.clicked.connect(lambda checked=False, r=row, c=col: self.move_to(r, c))
                self.grid.addWidget(cell, row, col); self.cells[row, col] = cell
        layout.addLayout(self.grid)

    def refresh(self):
        selected = self.roster.currentRow()
        self.roster.clear()
        for unit in self.board:
            entry = QListWidgetItem(f"{self.catalog.name(unit['unit'])} {'★' * unit['star']}  ·  {len(unit['items'])} đồ  ·  {unit['pos']}")
            entry.setIcon(self.unit_icon(unit)); self.roster.addItem(entry)
        if self.board:
            self.roster.setCurrentRow(min(max(selected, 0), len(self.board) - 1))
        for pos, cell in self.cells.items():
            unit = next((u for u in self.board if u['pos'] == list(pos)), None)
            cell.setText(self.catalog.name(unit['unit'])[:4] + f"\n{unit['star']}★" if unit else '·')
            cell.setIcon(self.unit_icon(unit) if unit else QIcon())
            cell.setStyleSheet('border-color:#edc66d; color:#edc66d' if unit else '')
        self.changed()

    def unit_icon(self, unit):
        if self.catalog.version['set'] != 19: return QIcon()
        from simulation.portraits import portrait_path
        api = self.catalog.kn.index[unit['unit']][1]['apiName']
        key = (api, tuple(unit['items']))
        if key not in self.icons:
            filename = portrait_path(api)
            if not filename: return QIcon()
            canvas = QPixmap(64, 84 if unit['items'] else 64); canvas.fill(Qt.GlobalColor.transparent)
            painter = QPainter(canvas); painter.drawPixmap(0, 0, 64, 64, QPixmap(str(filename)))
            for index, name in enumerate(unit['items']):
                item_api = self.catalog.kn.index[name][1]['apiName']
                item_file = portrait_path(item_api, 'items')
                if item_file: painter.drawPixmap(index*21, 64, 20, 20, QPixmap(str(item_file)))
            painter.end(); self.icons[key] = QIcon(canvas)
        return self.icons[key]

    def add(self):
        free = next(([r, c] for r in range(4) for c in range(7) if not any(u['pos'] == [r, c] for u in self.board)), None)
        if free is None:
            return
        dialog = UnitDialog(self.catalog, parent=self)
        dialog.row.setValue(free[0]); dialog.col.setValue(free[1])
        if dialog.exec():
            self.apply([*self.board, dialog.result_unit])

    def edit(self):
        idx = self.roster.currentRow()
        if idx < 0:
            return
        dialog = UnitDialog(self.catalog, self.board[idx], self)
        if dialog.exec():
            updated = self.board[:]; updated[idx] = dialog.result_unit; self.apply(updated)

    def apply(self, board):
        try:
            self.board = validate_board(self.catalog, board)
            self.refresh()
        except ValueError as exc:
            QMessageBox.warning(self, 'Kiểm tra bàn đấu', str(exc))

    def remove(self):
        idx = self.roster.currentRow()
        if idx >= 0:
            self.board.pop(idx); self.refresh()

    def move_to(self, row, col):
        idx = self.roster.currentRow()
        if idx < 0:
            return
        board = json.loads(json.dumps(self.board))
        occupied = next((i for i, u in enumerate(board) if u['pos'] == [row, col]), None)
        if occupied is not None:
            board[occupied]['pos'] = board[idx]['pos']
        board[idx]['pos'] = [row, col]
        self.apply(board)


class OverlayWindow(QWidget):
    def __init__(self, catalog=None, settings=None, system_integration=True):
        super().__init__()
        self.catalog = catalog or Catalog()
        self.settings = settings or QSettings('TFTCopilot', 'Overlay')
        self.pins = set(self.settings.value('pins', [], type=list))
        self.hotkey, self.tray = None, None
        self.setWindowTitle('TFT Copilot Overlay • S' + str(self.catalog.version['set']))
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setMinimumSize(460, 600); self.resize(560, 840)
        self.setStyleSheet(STYLE)
        layout = QVBoxLayout(self); layout.setSpacing(8)
        header = QHBoxLayout()
        title = label('TFT COPILOT'); title.setObjectName('title'); header.addWidget(title)
        header.addStretch()
        hide = QPushButton('Ẩn'); hide.clicked.connect(self.hide_safely); header.addWidget(hide)
        leave = QPushButton('Thoát'); leave.clicked.connect(self.quit); header.addWidget(leave)
        layout.addLayout(header)
        self.subtitle = label(f"S{self.catalog.version['set']} · patch {self.catalog.version['patch']} · snapshot {self.catalog.version['built_at']}", True)
        layout.addWidget(self.subtitle)
        controls = QHBoxLayout()
        self.top = QPushButton('Luôn nổi'); self.top.setCheckable(True); self.top.setChecked(True)
        self.top.toggled.connect(self.set_top); controls.addWidget(self.top)
        controls.addWidget(label('Độ rõ', True))
        self.opacity = QSlider(Qt.Orientation.Horizontal); self.opacity.setRange(70, 100)
        self.opacity.setValue(int(self.settings.value('opacity', 98)))
        self.opacity.valueChanged.connect(lambda value: self.setWindowOpacity(value / 100))
        self.setWindowOpacity(self.opacity.value() / 100); controls.addWidget(self.opacity)
        layout.addLayout(controls)
        self.tabs = QTabWidget(); layout.addWidget(self.tabs, 1)
        self.build_matchup()
        if self.catalog.version['set'] == 19:
            from .battle import BattlePanel
            self.battle = BattlePanel(self.catalog, BoardEditor, lambda: (self.own.board, self.enemy.board))
            self.tabs.addTab(self.battle, 'Giả lập trận chiến')
        self.build_reference()
        self.hotkey_note = label('Ctrl+Alt+T • ẩn / hiện. Dùng game ở chế độ cửa sổ không viền.', True)
        layout.addWidget(self.hotkey_note)
        layout.addWidget(QSizeGrip(self), 0, Qt.AlignmentFlag.AlignRight)
        self.restore_draft()
        geometry = self.settings.value('geometry')
        if geometry:
            self.restoreGeometry(geometry)
        self.ensure_on_screen()
        if system_integration:
            self.install_system_integration()

    def build_matchup(self):
        page = QWidget(); outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 8, 0, 0)
        outer.addWidget(label('So hai bàn • nhập thủ công, chưa tự đọc trận', True))
        outer.addWidget(label(status_text(self.catalog.version['set']), True))
        self.boards = QTabWidget()
        self.own = BoardEditor(self.catalog, 'Bàn của tôi', self.draft_changed)
        self.enemy = BoardEditor(self.catalog, 'Bàn đối thủ', self.draft_changed)
        self.boards.addTab(self.own, 'Tôi'); self.boards.addTab(self.enemy, 'Đối thủ')
        outer.addWidget(self.boards, 1)
        actions = QHBoxLayout()
        analyze = QPushButton('So sánh hai bàn'); analyze.clicked.connect(self.analyze); actions.addWidget(analyze)
        paste = QPushButton('Nhập JSON'); paste.clicked.connect(self.import_boards); actions.addWidget(paste)
        reset = QPushButton('Trận mới'); reset.clicked.connect(self.reset_boards); actions.addWidget(reset)
        outer.addLayout(actions)
        self.match_result = QTextBrowser(); self.match_result.setOpenExternalLinks(False)
        self.boards.addTab(self.match_result, 'Kết quả')
        self.match_result.setPlainText('Thêm tướng hai bên, chọn số sao và đồ. Nhấn ô để thay vị trí, sau đó so sánh.\n\nTỷ lệ thắng đối đầu: chưa xác định — chưa có bộ mô phỏng S19 đã kiểm chứng.')
        self.tabs.addTab(page, 'So hai bàn')

    def build_reference(self):
        page = QWidget(); outer = QVBoxLayout(page); outer.setContentsMargins(0, 8, 0, 0)
        filters = QHBoxLayout()
        self.kind = QComboBox()
        for key, title in KINDS.items(): self.kind.addItem(title, key)
        self.kind.addItem('★ Đã ghim', 'pins')
        self.kind.currentIndexChanged.connect(self.refresh_reference); filters.addWidget(self.kind)
        self.search = QLineEdit(); self.search.setPlaceholderText('Tìm tên có hoặc không dấu…')
        self.search.textChanged.connect(self.refresh_reference); filters.addWidget(self.search, 1)
        outer.addLayout(filters)
        sorting = QHBoxLayout()
        self.sort = QComboBox()
        for text, key in [('Hạng TB tốt nhất', 'avg_placement'), ('Top 4 cao nhất', 'top4_pct'), ('Thắng cao nhất', 'win_pct'), ('Tên', 'name')]: self.sort.addItem(text, key)
        self.sort.currentIndexChanged.connect(self.refresh_reference); sorting.addWidget(self.sort)
        sorting.addWidget(label('Mẫu ≥', True))
        self.minimum = QSpinBox(); self.minimum.setRange(0, 10000000); self.minimum.setValue(100); self.minimum.setSingleStep(100)
        self.minimum.valueChanged.connect(self.refresh_reference); sorting.addWidget(self.minimum)
        outer.addLayout(sorting)
        self.split = QSplitter(Qt.Orientation.Vertical)
        self.results = QListWidget(); self.results.currentItemChanged.connect(self.show_entry)
        self.results.setAccessibleName('Kết quả tra cứu S19'); self.split.addWidget(self.results)
        details = QWidget(); detail_layout = QVBoxLayout(details); detail_layout.setContentsMargins(0, 0, 0, 0)
        self.entry_title = label(''); self.entry_title.setObjectName('title'); detail_layout.addWidget(self.entry_title)
        self.metrics = label(''); self.metrics.setObjectName('metric'); detail_layout.addWidget(self.metrics)
        tools = QHBoxLayout()
        self.pin = QPushButton('☆ Ghim'); self.pin.clicked.connect(self.toggle_pin); tools.addWidget(self.pin)
        self.copy = QPushButton('Chép mã đội hình'); self.copy.clicked.connect(self.copy_code); tools.addWidget(self.copy)
        detail_layout.addLayout(tools)
        self.detail = QTextBrowser(); self.detail.setOpenExternalLinks(False); detail_layout.addWidget(self.detail, 1)
        self.split.addWidget(details); self.split.setSizes([230, 340]); outer.addWidget(self.split, 1)
        outer.addWidget(label('Tỷ lệ meta là thống kê chung. Không dùng làm % thắng trước đối thủ đang gặp.', True))
        self.tabs.addTab(page, 'Tra cứu S19')
        self.refresh_reference()

    def refresh_reference(self, *unused):
        if not hasattr(self, 'results'):
            return
        selected = self.results.currentItem().data(Qt.ItemDataRole.UserRole) if self.results.currentItem() else None
        self.results.blockSignals(True); self.results.clear()
        rows = self.catalog.query(self.kind.currentData(), self.search.text(), self.minimum.value(), self.sort.currentData(), self.pins)
        for entry in rows:
            stats = entry['stats'] or {}
            suffix = f"\nThắng {stats['win_pct']:.1f}% · Top 4 {stats['top4_pct']:.1f}% · TB {stats['avg_placement']:.2f} · n={stats['games']:,}" if 'games' in stats else ''
            if entry['kind'] == 'units': suffix = f" · {entry['data']['cost']} vàng" + (' · 🔒' if entry['data'].get('unlock') else '') + suffix
            item = QListWidgetItem(('★ ' if entry['key'] in self.pins else '') + self.catalog.title(entry) + suffix)
            item.setData(Qt.ItemDataRole.UserRole, entry['key']); self.results.addItem(item)
            if entry['key'] == selected: self.results.setCurrentItem(item)
        self.results.blockSignals(False)
        if rows and not self.results.currentItem(): self.results.setCurrentRow(0)
        self.show_entry(self.results.currentItem())
        measured = self.kind.currentData() in ('comps', 'units', 'items')
        self.minimum.setEnabled(measured)

    def selected_entry(self):
        item = self.results.currentItem()
        return self.catalog.entries.get(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def show_entry(self, current=None, previous=None):
        entry = self.selected_entry()
        self.pin.setEnabled(bool(entry)); self.copy.setEnabled(bool(entry and entry['kind'] == 'comps'))
        if not entry:
            self.entry_title.setText('Không có kết quả'); self.metrics.clear(); self.detail.clear(); return
        self.entry_title.setText(self.catalog.title(entry))
        stats = entry['stats'] or {}
        self.metrics.setText(f"Thắng {stats['win_pct']:.1f}%    Top 4 {stats['top4_pct']:.1f}%\nHạng TB {stats['avg_placement']:.2f}    {stats['games']:,} trận" if 'games' in stats else 'Chưa có tỷ lệ thắng đo được cho mục này')
        self.detail.setHtml(self.catalog.details(entry))
        self.pin.setText('★ Bỏ ghim' if entry['key'] in self.pins else '☆ Ghim')

    def toggle_pin(self):
        entry = self.selected_entry()
        if entry:
            if entry['key'] in self.pins: self.pins.remove(entry['key'])
            else: self.pins.add(entry['key'])
            self.settings.setValue('pins', sorted(self.pins)); self.refresh_reference()

    def copy_code(self):
        entry = self.selected_entry()
        if entry and entry['kind'] == 'comps':
            QApplication.clipboard().setText(entry['data']['team_code'])
            self.copy.setText('Đã chép mã'); QTimer.singleShot(1600, lambda: self.copy.setText('Chép mã đội hình'))

    def draft_changed(self):
        if not hasattr(self, 'enemy'):
            return
        self.match_result.setPlainText('Bàn đấu đã đổi. Nhấn “So sánh hai bàn” để xem kết quả mới.\nTỷ lệ thắng đối đầu: chưa xác định.')
        self.settings.setValue(f"draft_set{self.catalog.version['set']}", json.dumps({'own': self.own.board, 'enemy': self.enemy.board}, ensure_ascii=False))

    def restore_draft(self):
        try:
            saved = json.loads(self.settings.value(f"draft_set{self.catalog.version['set']}", '{}'))
            own = validate_board(self.catalog, saved.get('own', []))
            enemy = validate_board(self.catalog, saved.get('enemy', []))
            self.own.board, self.enemy.board = own, enemy
            self.own.refresh(); self.enemy.refresh()
        except (ValueError, TypeError, json.JSONDecodeError):
            self.match_result.setPlainText('Bàn nháp cũ không còn khớp dữ liệu mùa này. Hãy nhập lại hai bàn.')

    def analyze(self):
        import html
        esc = lambda value: html.escape(str(value))
        try:
            result = compare(self.catalog, self.own.board, self.enemy.board)
            lines = ['<h2>Tỷ lệ thắng đối đầu: chưa xác định</h2><p>' + esc(result['probability_reason']) + '</p>']
            delta = result['difference']
            lines.append(f"<h3>Chênh lệch của tôi so với đối thủ</h3><p>Tướng: {delta['units']:+d} · Đồ: {delta['items']:+d} · Tiền tuyến: {delta['front']:+d} · Hậu tuyến: {delta['back']:+d}<br>Các chênh lệch này không xác định bên thắng.</p>")
            for key, title in [('own', 'Bàn của tôi'), ('enemy', 'Bàn đối thủ')]:
                side = result[key]
                stars = ', '.join(f'{n} tướng {s}★' for s, n in sorted(side['stars'].items()))
                lines.append(f"<h3>{title}</h3><p>{side['units']} tướng · {side['items']} đồ · {esc(stars)}<br>Tiền tuyến: {side['front']} · Hậu tuyến: {side['back']}</p>")
                lines.append('<p>' + '<br>'.join(esc(f"{self.catalog.name(t['name'])}: {t['count']} → mốc {t['active']}" if t['active'] else f"{self.catalog.name(t['name'])}: {t['count']} → chưa kích hoạt") for t in side['traits']) + '</p>')
            lines.append('<h3>So trang bị</h3>')
            for row in result['gear']:
                side = 'Tôi' if row['side'] == 'own' else 'Địch'
                gear = ', '.join(self.catalog.name(n) for n in row['items']) or 'Chưa có đồ'
                lines.append('<p>' + esc(f"{side} • {self.catalog.name(row['unit'])}: {gear}. Khớp {len(row['common_matches'])} món với đồ thường gặp trong snapshot.") + '</p>')
            lines.append('<h3>So vị trí ban đầu</h3>')
            for row in result['positioning']:
                side = 'Tôi' if row['side'] == 'own' else 'Địch'
                lines.append('<p>' + esc(f"{side} • {self.catalog.name(row['unit'])}: tầm cơ bản {row['base_range']} ô, địch gần nhất cách {row['nearest_enemy_hexes']} ô. " + ('Đang ở hậu tuyến.' if row['back_row'] else 'Đang ở hai hàng trước.')) + '</p>')
            lines.append('<h3>Phạm vi phân tích</h3><p>' + '<br>'.join(esc(n) for n in result['limits']) + '</p>')
            self.match_result.setHtml(''.join(lines))
            self.boards.setCurrentWidget(self.match_result)
        except ValueError as exc:
            self.match_result.setPlainText(str(exc))
            self.boards.setCurrentWidget(self.match_result)

    def import_boards(self):
        dialog = QDialog(self); dialog.setWindowTitle('Nhập hai bàn bằng JSON'); dialog.resize(450, 400)
        from PySide6.QtWidgets import QPlainTextEdit
        layout = QVBoxLayout(dialog)
        layout.addWidget(label('Dạng {"own": [...], "enemy": [...]}. Mỗi tướng có unit, star, pos: [0–3, 0–6], items.'))
        text = QPlainTextEdit(); text.setPlaceholderText('{"own":[{"unit":"Elise","star":2,"pos":[0,3],"items":[]}],"enemy":[]}'); layout.addWidget(text)
        error = label('', True); layout.addWidget(error)
        load = QPushButton('Mở tệp JSON…')
        def read_file():
            from pathlib import Path
            from PySide6.QtWidgets import QFileDialog
            filename, _ = QFileDialog.getOpenFileName(dialog, 'Mở hai bàn', '', 'JSON (*.json)')
            if filename:
                try:
                    path = Path(filename)
                    if path.stat().st_size > 100000: raise ValueError('JSON quá lớn.')
                    text.setPlainText(path.read_text(encoding='utf-8-sig'))
                except (OSError, ValueError) as exc: error.setText(str(exc))
        load.clicked.connect(read_file); layout.addWidget(load)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        def accept():
            try:
                raw = text.toPlainText()
                if len(raw) > 100000: raise ValueError('JSON quá lớn.')
                value = json.loads(raw)
                if not isinstance(value, dict): raise ValueError('JSON phải có own và enemy.')
                own, enemy = validate_board(self.catalog, value['own']), validate_board(self.catalog, value['enemy'])
                self.own.board, self.enemy.board = own, enemy; self.own.refresh(); self.enemy.refresh(); dialog.accept()
            except (ValueError, TypeError, KeyError) as exc: error.setText(str(exc))
        buttons.accepted.connect(accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons); dialog.exec()

    def reset_boards(self):
        if QMessageBox.question(self, 'Trận mới', 'Xóa hai bàn nháp hiện tại?') == QMessageBox.StandardButton.Yes:
            self.own.board, self.enemy.board = [], []; self.own.refresh(); self.enemy.refresh()

    def set_top(self, enabled):
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, enabled); self.show()

    def toggle_visible(self):
        if self.isVisible() and not self.isMinimized(): self.hide()
        else: self.showNormal(); self.raise_(); self.activateWindow()

    def hide_safely(self):
        if self.tray or self.hotkey and self.hotkey.registered: self.hide()
        else: self.showMinimized()

    def ensure_on_screen(self):
        screen = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        self.resize(min(self.width(), area.width()), min(self.height(), area.height()))
        self.move(max(area.left(), min(self.x(), area.right() - self.width() + 1)),
                  max(area.top(), min(self.y(), area.bottom() - self.height() + 1)))

    def install_system_integration(self):
        self.hotkey = GlobalHotkey(self.toggle_visible)
        QApplication.instance().installNativeEventFilter(self.hotkey)
        if not self.hotkey.registered:
            self.hotkey_note.setText('Không đăng ký được Ctrl+Alt+T (có thể app khác đang dùng). Mở lại bằng biểu tượng khay hoặc thanh tác vụ.')
        pixmap = QPixmap(32, 32); pixmap.fill(QColor('#121a29'))
        painter = QPainter(pixmap); painter.setPen(QColor('#edc66d')); font = painter.font(); font.setPixelSize(25); font.setBold(True); painter.setFont(font)
        painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, 'T'); painter.end()
        self.setWindowIcon(QIcon(pixmap))
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.windowIcon(), self); self.tray.setToolTip('TFT Copilot • Ctrl+Alt+T')
            menu = QMenu(self)
            show = menu.addAction('Hiện / Ẩn'); show.triggered.connect(self.toggle_visible)
            quit_action = menu.addAction('Thoát'); quit_action.triggered.connect(self.quit)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(lambda reason: self.toggle_visible() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
            self.tray.show()
        self.escape = QShortcut(QKeySequence('Escape'), self)
        self.escape.activated.connect(self.hide_safely)
        QApplication.instance().aboutToQuit.connect(self.cleanup)

    def cleanup(self):
        if hasattr(self, 'battle'): self.battle.shutdown()
        self.settings.setValue('geometry', self.saveGeometry()); self.settings.setValue('opacity', self.opacity.value()); self.settings.sync()
        if self.hotkey: self.hotkey.release()
        if self.tray: self.tray.hide()

    def quit(self):
        self.cleanup(); QApplication.instance().quit()

    def closeEvent(self, event):
        if self.tray:
            self.hide(); event.ignore()
        else:
            self.cleanup(); event.accept(); QApplication.instance().quit()
