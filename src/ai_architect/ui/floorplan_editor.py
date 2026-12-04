"""2D Floor Plan Editor."""

from __future__ import annotations

from typing import Any
from pathlib import Path

from PySide6.QtWidgets import QGraphicsView, QGraphicsScene, QGraphicsRectItem, QGraphicsTextItem
from PySide6.QtCore import Qt, QRectF, QPointF, Signal, QObject
from PySide6.QtGui import QPen, QBrush, QColor, QFont, QPainter, QTransform

from ..core.entities import CAS, Rectangle2D, RoomEntity, WallEntity
from ..config.constants import PRECISION_UNIT_MM


class FloorPlanEditor(QGraphicsView):
    """2D floor plan editor with graphics view."""
    
    selectionChanged = Signal(list)  # List of selected entity IDs
    
    def __init__(self):
        super().__init__()
        
        self.scene = QGraphicsScene()
        self.setScene(self.scene)
        
        self.cas: CAS | None = None
        self.scale_factor = 10.0  # pixels per precision unit
        
        # View settings
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorUnderMouse)
        
        # Selection
        self._selected_items: list[QGraphicsRectItem] = []
        self._item_to_entity: dict[QGraphicsRectItem, str] = {}
        
        # Grid
        self.grid_size = 20  # pixels
        self.show_grid = True
        
        # Enable mouse tracking
        self.setMouseTracking(True)
    
    def load_cas(self, cas: CAS) -> None:
        """Load CAS into editor."""
        self.cas = cas
        self.redraw()
    
    def get_cas(self) -> CAS | None:
        return self.cas
    
    def redraw(self) -> None:
        """Redraw entire scene from CAS."""
        self.scene.clear()
        self._item_to_entity.clear()
        self._selected_items.clear()
        
        if not self.cas or not self.cas.buildings:
            return
        
        building = self.cas.buildings[0]
        
        # Draw building footprint
        self._draw_rectangle(building.footprint, QColor(0, 0, 0), 2, "footprint")
        
        # Draw floors
        for floor in self.cas.floors:
            if floor.building_id != building.id:
                continue
            
            # Draw rooms
            for room in self.cas.rooms:
                if room.floor_id != floor.id:
                    continue
                self._draw_room(room)
            
            # Draw walls
            for wall in self.cas.walls:
                if wall.floor_id != floor.id:
                    continue
                self._draw_wall(wall)
            
            # Draw openings
            for opening in self.cas.openings:
                wall = next((w for w in self.cas.walls if w.id == opening.wall_id), None)
                if wall and wall.floor_id == floor.id:
                    self._draw_opening(opening, wall)
        
        # Fit view
        self.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)
    
    def _draw_rectangle(self, rect: Rectangle2D, color: QColor, width: float, layer: str) -> QGraphicsRectItem:
        """Draw rectangle."""
        x = rect.x * self.scale_factor
        y = rect.y * self.scale_factor
        w = rect.width * self.scale_factor
        h = rect.height * self.scale_factor
        
        item = QGraphicsRectItem(x, y, w, h)
        item.setPen(QPen(color, width))
        item.setBrush(QBrush(Qt.NoBrush))
        item.setData(0, layer)
        self.scene.addItem(item)
        return item
    
    def _draw_room(self, room: RoomEntity) -> None:
        """Draw room."""
        geom = room.geometry
        
        # Room fill
        color_map = {
            "living": QColor(255, 200, 150, 100),
            "bedroom": QColor(200, 255, 200, 100),
            "kitchen": QColor(255, 255, 150, 100),
            "bathroom": QColor(150, 200, 255, 100),
            "office": QColor(200, 150, 255, 100),
        }
        fill_color = color_map.get(room.room_type, QColor(200, 200, 200, 100))
        
        item = self._draw_rectangle(geom, QColor(100, 100, 100), 1, f"room_{room.id}")
        item.setBrush(QBrush(fill_color))
        item.setData(1, room.id)  # Entity ID
        item.setData(2, "room")   # Entity type
        item.setFlag(QGraphicsRectItem.ItemIsSelectable, True)
        item.setFlag(QGraphicsRectItem.ItemIsMovable, True)
        item.setFlag(QGraphicsRectItem.ItemSendsGeometryChanges, True)
        
        self._item_to_entity[item] = room.id
        
        # Room label
        label = QGraphicsTextItem(f"{room.name}\n{room.room_type}")
        label.setPos(geom.x * self.scale_factor + 5, geom.y * self.scale_factor + 5)
        label.setFont(QFont("Arial", 8))
        label.setDefaultTextColor(QColor(50, 50, 50))
        self.scene.addItem(label)
        
        # Area label
        area_m2 = geom.width * geom.height * 0.25 / 1_000_000
        area_label = QGraphicsTextItem(f"{area_m2:.1f} m²")
        area_label.setPos(geom.x * self.scale_factor + 5, geom.y * self.scale_factor + 20)
        area_label.setFont(QFont("Arial", 7))
        area_label.setDefaultTextColor(QColor(100, 100, 100))
        self.scene.addItem(area_label)
    
    def _draw_wall(self, wall: WallEntity) -> None:
        """Draw wall."""
        x1 = wall.start.x * self.scale_factor
        y1 = wall.start.y * self.scale_factor
        x2 = wall.end.x * self.scale_factor
        y2 = wall.end.y * self.scale_factor
        
        color = QColor(0, 0, 0) if wall.wall_type == "external" else QColor(80, 80, 80)
        width = 2 if wall.wall_type == "external" else 1
        
        # For simplicity, draw as rectangle with thickness
        # Real implementation would draw two parallel lines
        self.scene.addLine(x1, y1, x2, y2, QPen(color, width))
    
    def _draw_opening(self, opening: Any, wall: WallEntity) -> None:
        """Draw door/window opening."""
        # Simplified - draw as gap in wall
        pass
    
    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        """Draw grid background."""
        if not self.show_grid:
            return
        
        super().drawBackground(painter, rect)
        
        # Grid lines
        grid_pen = QPen(QColor(220, 220, 220), 0.5)
        painter.setPen(grid_pen)
        
        left = int(rect.left()) - (int(rect.left()) % self.grid_size)
        top = int(rect.top()) - (int(rect.top()) % self.grid_size)
        
        # Vertical lines
        x = left
        while x < rect.right():
            painter.drawLine(x, rect.top(), x, rect.bottom())
            x += self.grid_size
        
        # Horizontal lines
        y = top
        while y < rect.bottom():
            painter.drawLine(rect.left(), y, rect.right(), y)
            y += self.grid_size
    
    def wheelEvent(self, event) -> None:
        """Zoom with mouse wheel."""
        if event.modifiers() & Qt.ControlModifier:
            factor = 1.15 if event.angleDelta().y() > 0 else 1/1.15
            self.scale(factor, factor)
        else:
            super().wheelEvent(event)
    
    def keyPressEvent(self, event) -> None:
        """Handle key presses."""
        if event.key() == Qt.Key_Delete:
            self.delete_selected()
        elif event.key() == Qt.Key_Escape:
            self.clear_selection()
        else:
            super().keyPressEvent(event)
    
    def clear_selection(self) -> None:
        """Clear selection."""
        for item in self._selected_items:
            item.setSelected(False)
        self._selected_items.clear()
        self.selectionChanged.emit([])
    
    def delete_selected(self) -> None:
        """Delete selected items."""
        for item in self._selected_items:
            entity_id = item.data(1)
            if entity_id and self.cas:
                # Remove from CAS
                # Implementation would remove entity
                pass
            self.scene.removeItem(item)
        
        self._selected_items.clear()
        self.selectionChanged.emit([])
    
    def get_selected_entities(self) -> list[str]:
        """Get selected entity IDs."""
        return [item.data(1) for item in self._selected_items if item.data(1)]
    
    def set_selection(self, entity_ids: list[str]) -> None:
        """Set selection by entity IDs."""
        self.clear_selection()
        
        for item, eid in self._item_to_entity.items():
            if eid in entity_ids:
                item.setSelected(True)
                self._selected_items.append(item)
    
    def undo(self) -> None:
        """Undo last edit."""
        # Implementation would use edit history
        pass
    
    def redo(self) -> None:
        """Redo last undone edit."""
        pass