from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
                                QHeaderView, QPushButton, QLabel, QComboBox, QCheckBox,
                                QMessageBox, QAbstractItemView, QGroupBox, QFormLayout,
                                QLineEdit, QInputDialog)
from PySide6.QtCore import Qt, Signal
from core.base_connector import ColumnInfo
from typing import List, Dict, Optional


class MappingDialog(QDialog):
    """
    Diálogo modal para mapear columnas de origen a destino.
    Permite: renombrar, cambiar tipo, asignar valor por defecto, ignorar columnas.
    """
    mapping_ready = Signal(list)  # Emite la lista de mapeos configurados

    # Tipos de datos soportados para el combobox
    SUPPORTED_TYPES = ['int', 'float', 'bool', 'string', 'datetime', 'auto']

    def __init__(self, source_schema: List[ColumnInfo], target_schema: List[ColumnInfo],
                 source_table: str = "Origen", target_table: str = "Destino",
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"🔗 Mapeo de Columnas: {source_table} → {target_table}")
        self.setMinimumSize(900, 550)
        self.setModal(True)

        self.source_schema = source_schema
        self.target_schema = target_schema
        self.source_table = source_table
        self.target_table = target_table

        # Mapa de nombre destino -> ColumnInfo para lookup rápido
        self.target_cols_map = {col.name: col for col in target_schema}

        self.init_ui()
        self.populate_table()

    def init_ui(self):
        layout = QVBoxLayout(self)

        # Info header
        info_label = QLabel(
            f"<b>Origen:</b> {self.source_table} ({len(self.source_schema)} columnas) &nbsp;|&nbsp; "
            f"<b>Destino:</b> {self.target_table} ({len(self.target_schema)} columnas)"
        )
        info_label.setStyleSheet("padding: 5px; background-color: #f0f0f0; border-radius: 3px;")
        layout.addWidget(info_label)

        # Tabla de mapeo
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            "✓", "Columna Origen", "Tipo Origen", "Columna Destino", "Tipo Destino", "Valor por Defecto"
        ])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 35)
        layout.addWidget(self.table)

        # Botones de acción rápida
        actions_layout = QHBoxLayout()
        self.btn_auto_map = QPushButton("🔗 Auto-Mapear por Nombre")
        self.btn_auto_map.clicked.connect(self.auto_map_by_name)
        self.btn_reset = QPushButton("🔄 Resetear")
        self.btn_reset.clicked.connect(self.populate_table)
        self.btn_invert = QPushButton("↕ Invertir Selección")
        self.btn_invert.clicked.connect(self.invert_selection)
        actions_layout.addWidget(self.btn_auto_map)
        actions_layout.addWidget(self.btn_reset)
        actions_layout.addWidget(self.btn_invert)
        actions_layout.addStretch()
        layout.addLayout(actions_layout)

        # Botones OK/Cancel
        buttons_layout = QHBoxLayout()
        buttons_layout.addStretch()
        self.btn_ok = QPushButton("✅ Aplicar Mapeo")
        self.btn_ok.setStyleSheet("font-weight: bold; background-color: #27ae60; color: white; padding: 8px 20px; border-radius: 4px;")
        self.btn_ok.clicked.connect(self.accept_mapping)
        self.btn_cancel = QPushButton("❌ Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        buttons_layout.addWidget(self.btn_ok)
        buttons_layout.addWidget(self.btn_cancel)
        layout.addLayout(buttons_layout)

    def populate_table(self):
        """Llena la tabla con las columnas de origen y sus mapeos sugeridos."""
        self.table.setRowCount(len(self.source_schema))

        for row, src_col in enumerate(self.source_schema):
            # 1. Checkbox habilitado
            chk = QCheckBox()
            chk.setChecked(True)
            chk.setToolTip("Incluir esta columna en la migración")
            chk.stateChanged.connect(lambda state, r=row: self.on_enabled_changed(r, state))
            self.table.setCellWidget(row, 0, chk)

            # 2. Columna Origen (read-only)
            src_item = QTableWidgetItem(src_col.name)
            src_item.setFlags(src_item.flags() & ~Qt.ItemIsEditable)
            src_item.setToolTip(f"Tipo: {src_col.dtype} | Nullable: {src_col.nullable} | PK: {src_col.is_pk}")
            self.table.setItem(row, 1, src_item)

            # 3. Tipo Origen (read-only)
            dtype_item = QTableWidgetItem(src_col.dtype)
            dtype_item.setFlags(dtype_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(row, 2, dtype_item)

            # 4. Columna Destino (ComboBox)
            combo_target = QComboBox()
            combo_target.addItem("⚠️ IGNORAR (No migrar)", userData=None)
            # Añadir columnas de destino existentes
            for tgt_col in self.target_schema:
                combo_target.addItem(f"{tgt_col.name} ({tgt_col.dtype})", userData=tgt_col.name)
            # Opción para crear nuevo nombre
            combo_target.addItem("✏️ Nuevo nombre...", userData="__NEW__")

            # Sugerencia automática inteligente
            best_idx = self._find_best_match(src_col.name, combo_target)
            if best_idx >= 0:
                combo_target.setCurrentIndex(best_idx)

            combo_target.currentIndexChanged.connect(lambda idx, r=row: self.on_target_changed(r, idx))
            self.table.setCellWidget(row, 3, combo_target)

            # 5. Tipo Destino (ComboBox) - se actualiza basado en selección de destino
            combo_dtype = QComboBox()
            combo_dtype.addItems(self.SUPPORTED_TYPES)
            combo_dtype.setCurrentText("auto")
            combo_dtype.currentTextChanged.connect(lambda text, r=row: self.on_dtype_changed(r, text))
            self.table.setCellWidget(row, 4, combo_dtype)

            # 6. Valor por Defecto (LineEdit) - opcional
            le_default = QLineEdit()
            le_default.setPlaceholderText("Opcional (ej: 0, 'N/A', CURRENT_TIMESTAMP)")
            le_default.setToolTip("Valor por defecto si la columna origen tiene nulos. Para SQL usar sintaxis nativa.")
            le_default.textChanged.connect(lambda text, r=row: self.on_default_changed(r, text))
            self.table.setCellWidget(row, 5, le_default)

            # Guardar datos originales en la fila para referencia
            self.table.item(row, 1).setData(Qt.UserRole, src_col.name)  # source name

        self.resize_columns()

    def resize_columns(self):
        self.table.resizeColumnsToContents()
        # Asegurar anchos mínimos
        self.table.setColumnWidth(0, 35)
        self.table.setColumnWidth(2, 80)
        self.table.setColumnWidth(4, 100)

    def get_row_widgets(self, row: int) -> Dict:
        """Obtiene los widgets de una fila."""
        return {
            'enabled': self.table.cellWidget(row, 0),
            'combo_target': self.table.cellWidget(row, 3),
            'combo_dtype': self.table.cellWidget(row, 4),
            'le_default': self.table.cellWidget(row, 5),
            'src_name': self.table.item(row, 1).data(Qt.UserRole)
        }

    def on_enabled_changed(self, row: int, state: int):
        """Cuando se marca/desmarca el checkbox de habilitado."""
        widgets = self.get_row_widgets(row)
        enabled = state == Qt.Checked
        # Deshabilitar controles si no está enabled
        widgets['combo_target'].setEnabled(enabled)
        widgets['combo_dtype'].setEnabled(enabled)
        widgets['le_default'].setEnabled(enabled)
        # Cambiar color de fila visual
        for col in range(self.table.columnCount()):
            item = self.table.item(row, col)
            if item:
                item.setBackground(Qt.white if enabled else Qt.lightGray)

    def on_target_changed(self, row: int, idx: int):
        """Cuando cambia la columna destino seleccionada."""
        widgets = self.get_row_widgets(row)
        combo_target = widgets['combo_target']
        combo_dtype = widgets['combo_dtype']

        target_name = combo_target.itemData(idx)

        if target_name == "__NEW__":
            # Pedir nuevo nombre
            new_name, ok = QInputDialog.getText(self, "Nueva Columna Destino",
                                                 "Nombre para la nueva columna en destino:",
                                                 text=widgets['src_name'])
            if ok and new_name:
                # Añadir a combo y seleccionar
                combo_target.insertItem(combo_target.count() - 1, f"{new_name} (nuevo)", userData=new_name)
                combo_target.setCurrentIndex(combo_target.count() - 2)
                # Actualizar tipo destino sugerido basado en tipo origen
                src_col = next((c for c in self.source_schema if c.name == widgets['src_name']), None)
                if src_col:
                    combo_dtype.setCurrentText(src_col.dtype if src_col.dtype in self.SUPPORTED_TYPES else 'auto')
            else:
                # Revertir a IGNORAR
                combo_target.setCurrentIndex(0)
        elif target_name and target_name != "IGNORAR":
            # Si seleccionó una columna existente, sugerir su tipo
            tgt_col = self.target_cols_map.get(target_name)
            if tgt_col and tgt_col.dtype in self.SUPPORTED_TYPES:
                combo_dtype.setCurrentText(tgt_col.dtype)
            else:
                combo_dtype.setCurrentText("auto")

    def on_dtype_changed(self, row: int, dtype: str):
        """Cuando cambia el tipo destino."""
        pass

    def on_default_changed(self, row: int, text: str):
        """Cuando cambia el valor por defecto."""
        pass

    def _normalize_name(self, name: str) -> str:
        import unicodedata
        if not name or name.startswith("__") or name == "⚠️ IGNORAR (No migrar)":
            return ""
        s = str(name).lower().strip()
        s = unicodedata.normalize('NFKD', s).encode('ASCII', 'ignore').decode('utf-8')
        s = s.replace(' ', '').replace('_', '').replace('-', '')
        if s in ['id', 'codigo', 'pk', 'key']:
            return 'id'
        return s

    def _find_best_match(self, src_name: str, combo_target: QComboBox) -> int:
        # 1. Coincidencia exacta
        idx = combo_target.findData(src_name)
        if idx >= 0:
            return idx

        # 2. Coincidencia inteligente (normalizada)
        norm_src = self._normalize_name(src_name)
        for i in range(combo_target.count()):
            data = combo_target.itemData(i)
            if data and self._normalize_name(data) == norm_src:
                return i
        return -1

    def auto_map_by_name(self):
        """Mapea automáticamente columnas con coincidencia inteligente de nombres."""
        for row in range(self.table.rowCount()):
            widgets = self.get_row_widgets(row)
            src_name = widgets['src_name']
            combo_target = widgets['combo_target']
            best_idx = self._find_best_match(src_name, combo_target)
            if best_idx >= 0:
                combo_target.setCurrentIndex(best_idx)

    def invert_selection(self):
        """Invierte la selección de columnas habilitadas."""
        for row in range(self.table.rowCount()):
            chk = self.table.cellWidget(row, 0)
            if isinstance(chk, QCheckBox):
                chk.setChecked(not chk.isChecked())

    def accept_mapping(self):
        """Recopila el mapeo y emite la señal."""
        mapping = []

        for row in range(self.table.rowCount()):
            widgets = self.get_row_widgets(row)
            chk = widgets['enabled']
            combo_target = widgets['combo_target']
            combo_dtype = widgets['combo_dtype']
            le_default = widgets['le_default']

            src_name = widgets['src_name']

            if not chk.isChecked():
                # Columna deshabilitada - se ignora
                mapping.append({
                    "source": src_name,
                    "target": src_name,
                    "dtype": "auto",
                    "default": None,
                    "enabled": False
                })
                continue

            target_data = combo_target.currentData()

            if target_data is None:
                # IGNORAR seleccionado - tratar como deshabilitado
                mapping.append({
                    "source": src_name,
                    "target": src_name,
                    "dtype": "auto",
                    "default": None,
                    "enabled": False
                })
                continue

            target_name = target_data
            dtype = combo_dtype.currentText()
            if dtype == "auto":
                dtype = None  # El engine inferirá
            default_val = le_default.text().strip() if le_default.text().strip() else None

            mapping.append({
                "source": src_name,
                "target": target_name,
                "dtype": dtype,
                "default": default_val,
                "enabled": True
            })

        if not any(m['enabled'] for m in mapping):
            QMessageBox.warning(self, "Mapeo vacío", "No hay columnas habilitadas para migrar. Habilite al menos una.")
            return

        self.mapping_ready.emit(mapping)
        self.accept()

    def get_mapping(self) -> List[Dict]:
        """Retorna el mapeo actual (para testing o uso síncrono)."""
        mapping = []
        for row in range(self.table.rowCount()):
            widgets = self.get_row_widgets(row)
            # ... misma lógica que accept_mapping
        return mapping