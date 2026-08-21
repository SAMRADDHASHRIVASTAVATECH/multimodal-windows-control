"""Visual mapping canvas: drag blocks, wire them, zoom, pan, undo."""

from __future__ import annotations

from .qt_compat import (
    QT_AVAILABLE,
    QT_ERROR,
    Qt,
    QPointF,
    QRectF,
    Signal,
    QThread,
    QImage,
    QPixmap,
    QColor,
    QPainter,
    QPainterPath,
    QPen,
    QBrush,
    QFont,
    QKeySequence,
    QShortcut,
    QMimeData,
    QDrag,
    QTimer,
    QUrl,
    QDesktopServices,
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QMenu,
    QDialog,
    QLineEdit,
    QComboBox,
    QDialogButtonBox,
    QTextEdit,
    QListWidget,
    QListWidgetItem,
    QFileDialog,
    QMessageBox,
    QToolButton,
    QFormLayout,
    QInputDialog,
    QSplitter,
    QDoubleSpinBox,
    QSpinBox,
)


from ..mapping.api import MappingAPI
from ..mapping.catalog import block_by_id
from ..mapping.types import kinds_compatible

NODE_W, NODE_H = 200, 72
PORT_R = 6
GRID = 20

COL = {
    "input": QColor("#1d4e4a"),
    "logic": QColor("#1e3a5f"),
    "output": QColor("#4a2c1d"),
}
ACCENT = {
    "input": QColor("#2dd4bf"),
    "logic": QColor("#60a5fa"),
    "output": QColor("#fb923c"),
}
LIVE = {
    "triggered": QColor("#4ade80"),
    "active": QColor("#22d3ee"),
    "waiting": QColor("#fbbf24"),
    "error": QColor("#f87171"),
    "invalid": QColor("#f87171"),
    "idle": QColor("#334155"),
    "ok": QColor("#4ade80"),
}


class PortItem(QGraphicsEllipseItem):
    def __init__(self, node: "NodeItem", port_id: str, title: str, kind: str, incoming: bool):
        super().__init__(-PORT_R, -PORT_R, PORT_R * 2, PORT_R * 2)
        self.node = node
        self.port_id = port_id
        self.title = title
        self.kind = kind
        self.incoming = incoming
        self.setBrush(QBrush(QColor("#94a3b8")))
        self.setPen(QPen(QColor("#0f172a"), 1))
        self.setZValue(3)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def hoverEnterEvent(self, e):
        self.setBrush(QBrush(QColor("#e2e8f0")))
        super().hoverEnterEvent(e)

    def hoverLeaveEvent(self, e):
        self.setBrush(QBrush(QColor("#94a3b8")))
        super().hoverLeaveEvent(e)


class NodeItem(QGraphicsItem):
    def __init__(self, api: MappingAPI, node_id: str):
        super().__init__()
        self.api = api
        self.node_id = node_id
        self.setFlags(
            QGraphicsItem.ItemIsMovable
            | QGraphicsItem.ItemIsSelectable
            | QGraphicsItem.ItemSendsGeometryChanges
        )
        self.setZValue(2)
        n = api.doc.graph.node(node_id)
        b = block_by_id(n.block) if n else None
        self.bdef = b
        self.setPos(n.x if n else 80, n.y if n else 80)
        self.in_ports: dict[str, PortItem] = {}
        self.out_ports: dict[str, PortItem] = {}
        n_in = len(b.inputs) if b else 0
        n_out = len(b.outputs) if b else 0
        self._h = NODE_H + 16 * max(0, max(n_in, n_out) - 1)
        if b:
            for i, p in enumerate(b.inputs):
                it = PortItem(self, p.id, p.title, p.kind, True)
                it.setParentItem(self)
                it.setPos(0, 36 + i * 16)
                it.setToolTip(f"{p.title}  ({p.kind})" + ("  optional" if p.optional else ""))
                self.in_ports[p.id] = it
            for i, p in enumerate(b.outputs):
                it = PortItem(self, p.id, p.title, p.kind, False)
                it.setParentItem(self)
                it.setPos(NODE_W, 36 + i * 16)
                it.setToolTip(f"{p.title}  ({p.kind})")
                self.out_ports[p.id] = it

    def boundingRect(self) -> QRectF:
        return QRectF(-8, -8, NODE_W + 16, self._h + 16)

    def paint(self, p: QPainter, option, widget=None):
        n = self.api.doc.graph.node(self.node_id)
        b = self.bdef
        if not n or not b:
            return
        st = self.api.engine.node_status.get(self.node_id, "idle")
        body = COL.get(b.category, QColor("#1e293b"))
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QBrush(body))
        pen = QPen(ACCENT.get(b.category, QColor("#64748b")), 2 if self.isSelected() else 1)
        if st in LIVE:
            pen = QPen(LIVE[st], 2)
        p.setPen(pen)
        p.drawRoundedRect(0, 0, NODE_W, self._h, 10, 10)
        p.setPen(QColor("#94a3b8"))
        p.setFont(QFont("Segoe UI", 8))
        p.drawText(QRectF(10, 6, NODE_W - 20, 14), Qt.AlignLeft, b.group.upper())
        p.setPen(QColor("#f8fafc"))
        p.setFont(QFont("Segoe UI", 11, QFont.DemiBold))
        p.drawText(QRectF(10, 20, NODE_W - 20, 22), Qt.AlignLeft, b.title)
        miss = self.api.engine.missing.get(self.node_id)
        if miss:
            p.setPen(QColor("#fbbf24"))
            p.setFont(QFont("Segoe UI", 9, QFont.Bold))
            p.drawText(QRectF(NODE_W - 22, 6, 16, 14), Qt.AlignRight, "!")
        live = self.api.engine.live.get(self.node_id)
        if live is not None:
            p.setPen(QColor("#67e8f9"))
            p.setFont(QFont("Segoe UI", 8))
            p.drawText(QRectF(10, self._h - 16, NODE_W - 20, 14), Qt.AlignLeft, _fmt(live))

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged:
            pos = self.pos()
            gx = round(pos.x() / GRID) * GRID
            gy = round(pos.y() / GRID) * GRID
            self.api.move_block(self.node_id, gx, gy)
            if self.scene():
                self.scene().update_wires()
        return super().itemChange(change, value)


class WireItem(QGraphicsPathItem):
    def __init__(self, scene: "MappingScene", src: PortItem, dst: PortItem):
        super().__init__()
        self.msc = scene
        self.src = src
        self.dst = dst
        self.setZValue(1)
        self.setPen(QPen(QColor("#64748b"), 2))
        self.rebuild()

    def rebuild(self):
        a = self.src.scenePos()
        b = self.dst.scenePos()
        dx = abs(b.x() - a.x()) * 0.45
        path = QPainterPath(a)
        path.cubicTo(a.x() + dx, a.y(), b.x() - dx, b.y(), b.x(), b.y())
        self.setPath(path)


class MappingScene(QGraphicsScene):
    node_selected = Signal(str)
    status_msg = Signal(str)

    def __init__(self, api: MappingAPI):
        super().__init__()
        self.api = api
        self.setSceneRect(-2000, -2000, 6000, 4000)
        self.setBackgroundBrush(QBrush(QColor("#0b0e14")))
        self.nodes: dict[str, NodeItem] = {}
        self.wires: list[WireItem] = []
        self._drag_port: PortItem | None = None
        self._temp_path: QGraphicsPathItem | None = None
        self.rebuild()

    def rebuild(self):
        for it in list(self.items()):
            self.removeItem(it)
        self.nodes.clear()
        self.wires.clear()
        for n in self.api.doc.graph.nodes:
            item = NodeItem(self.api, n.id)
            self.addItem(item)
            self.nodes[n.id] = item
        self.update_wires()

    def update_wires(self):
        for w in self.wires:
            self.removeItem(w)
        self.wires.clear()
        for e in self.api.doc.graph.edges:
            a = self.nodes.get(e.src)
            b = self.nodes.get(e.dst)
            if not a or not b:
                continue
            sp, dp = a.out_ports.get(e.src_port), b.in_ports.get(e.dst_port)
            if sp and dp:
                w = WireItem(self, sp, dp)
                self.addItem(w)
                self.wires.append(w)

    def add_block_at(self, block_id: str, scene_pos: QPointF):
        nid = self.api.add_block(block_id, scene_pos.x(), scene_pos.y())
        item = NodeItem(self.api, nid)
        self.addItem(item)
        self.nodes[nid] = item
        return item

    def mousePressEvent(self, e):
        it = self.itemAt(e.scenePos(), self.views()[0].transform() if self.views() else None)
        if isinstance(it, PortItem):
            self._drag_port = it
            self._temp_path = QGraphicsPathItem()
            self._temp_path.setPen(QPen(QColor("#2dd4bf"), 2, Qt.DashLine))
            self.addItem(self._temp_path)
            e.accept()
            return
        if isinstance(it, NodeItem):
            self.node_selected.emit(it.node_id)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_port and self._temp_path:
            a = self._drag_port.scenePos()
            b = e.scenePos()
            path = QPainterPath(a)
            dx = abs(b.x() - a.x()) * 0.45
            path.cubicTo(a.x() + dx, a.y(), b.x() - dx, b.y(), b.x(), b.y())
            self._temp_path.setPath(path)
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drag_port:
            it = self.itemAt(e.scenePos(), self.views()[0].transform() if self.views() else None)
            src = self._drag_port
            if self._temp_path:
                self.removeItem(self._temp_path)
                self._temp_path = None
            self._drag_port = None
            if isinstance(it, PortItem) and it is not src:
                a, b = src, it
                if a.incoming and not b.incoming:
                    a, b = b, a
                if (not a.incoming) and b.incoming:
                    ok, why = self.api.connect(a.node.node_id, a.port_id, b.node.node_id, b.port_id)
                    self.status_msg.emit(why)
                    self.update_wires()
                else:
                    self.status_msg.emit("Connect an output into an input.")
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def contextMenuEvent(self, e):
        it = self.itemAt(e.scenePos(), self.views()[0].transform() if self.views() else None)
        menu = QMenu()
        if isinstance(it, NodeItem):
            act = menu.addAction("Duplicate")
            rm = menu.addAction("Delete")
            chosen = menu.exec(e.screenPos())
            if chosen is rm:
                self.api.remove_block(it.node_id)
                self.rebuild()
            elif chosen is act:
                n = self.api.doc.graph.node(it.node_id)
                if n:
                    self.add_block_at(n.block, QPointF(n.x + 30, n.y + 30))
        else:
            super().contextMenuEvent(e)

    def drawBackground(self, p: QPainter, rect):
        super().drawBackground(p, rect)
        p.setPen(QPen(QColor("#151a22"), 1))
        left = int(rect.left()) - (int(rect.left()) % GRID)
        top = int(rect.top()) - (int(rect.top()) % GRID)
        x = left
        while x < rect.right():
            p.drawLine(x, int(rect.top()), x, int(rect.bottom()))
            x += GRID
        y = top
        while y < rect.bottom():
            p.drawLine(int(rect.left()), y, int(rect.right()), y)
            y += GRID


class MappingView(QGraphicsView):
    def __init__(self, api: MappingAPI):
        super().__init__()
        self.msc = MappingScene(api)
        self.setScene(self.msc)
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setAcceptDrops(True)
        self._panning = False

    def wheelEvent(self, e):
        f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        self.scale(f, f)

    def mousePressEvent(self, e):
        if e.button() == Qt.MiddleButton or (e.button() == Qt.LeftButton and e.modifiers() & Qt.AltModifier):
            self._panning = True
            self.setDragMode(QGraphicsView.ScrollHandDrag)
            super().mousePressEvent(e)
            return
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        if self._panning:
            self._panning = False
            self.setDragMode(QGraphicsView.RubberBandDrag)
        super().mouseReleaseEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasText():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        e.acceptProposedAction()

    def dropEvent(self, e):
        bid = e.mimeData().text()
        pos = self.mapToScene(e.position().toPoint())
        self.msc.add_block_at(bid, pos)
        e.acceptProposedAction()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            for it in self.msc.selectedItems():
                if isinstance(it, NodeItem):
                    self.msc.api.remove_block(it.node_id)
            self.msc.rebuild()
            return
        if e.matches(QKeySequence.Undo):
            self.msc.api.undo()
            self.msc.rebuild()
            return
        if e.matches(QKeySequence.Redo):
            self.msc.api.redo()
            self.msc.rebuild()
            return
        super().keyPressEvent(e)


def _fmt(v) -> str:
    if isinstance(v, bool):
        return "ON" if v else "off"
    if isinstance(v, str):
        return v[:24] or "—"
    if isinstance(v, float):
        return f"{v:.2f}"
    if isinstance(v, (list, tuple)) and len(v) >= 2:
        return f"{float(v[0]):.2f}, {float(v[1]):.2f}"
    return str(v)[:24]