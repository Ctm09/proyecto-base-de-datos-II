from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
                             QLabel, QPushButton, QProgressBar, QTextEdit, QMessageBox,
                             QGroupBox, QSpinBox, QCheckBox, QFormLayout, QDialog)
from PySide6.QtCore import Qt, QSettings
from ui.widgets.connection_widget import ConnectionWidget
from ui.migration_thread import MigrationThread
from ui.mapping_dialog import MappingDialog

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Data Migrator Pro")
        self.setMinimumSize(1000, 700)

        # Estado
        self.source_connector = None
        self.target_connector = None
        self.migration_thread = None

        self.init_ui()
        self.load_settings()

    def init_ui(self):
        # Widget central
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)

        # --- 1. Área Superior: Origen y Destino (Splitter) ---
        splitter = QSplitter(Qt.Horizontal)

        # Panel Origen
        self.source_widget = ConnectionWidget("📥 ORIGEN (Fuente de datos)")
        self.source_widget.connection_ready.connect(self.on_source_ready)
        self.source_widget.table_selected.connect(self.check_ready_to_migrate)
        splitter.addWidget(self.source_widget)

        # Panel Destino
        self.target_widget = ConnectionWidget("📤 DESTINO (Hacia dónde migrar)")
        self.target_widget.connection_ready.connect(self.on_target_ready)
        self.target_widget.table_selected.connect(self.check_ready_to_migrate)
        splitter.addWidget(self.target_widget)

        splitter.setSizes([500, 500])
        main_layout.addWidget(splitter, 1) # El 1 hace que se estire

        # --- 2. Área Media: Opciones de Migración ---
        options_group = QGroupBox("⚙️ Opciones de Migración")
        options_layout = QFormLayout(options_group)

        self.spin_limit = QSpinBox()
        self.spin_limit.setRange(0, 10000000)
        self.spin_limit.setValue(0)
        self.spin_limit.setSpecialValueText("Sin límite (Todo)")
        self.spin_limit.setToolTip("Número máximo de filas a migrar. 0 = Todas.")
        options_layout.addRow("Límite de filas:", self.spin_limit)

        self.chk_truncate = QCheckBox("Truncar tabla destino antes de insertar (Solo SQL)")
        self.chk_truncate.setToolTip("Ejecuta un TRUNCATE TABLE en el destino antes de cargar. Requiere permisos DDL.")
        options_layout.addRow(self.chk_truncate)

        main_layout.addWidget(options_group)

        # --- 3. Botón Principal de Migración ---
        self.btn_migrate = QPushButton("🚀 INICIAR MIGRACIÓN")
        self.btn_migrate.setFixedHeight(45)
        self.btn_migrate.setStyleSheet("""
            QPushButton {
                font-weight: bold;
                font-size: 14px;
                border-radius: 5px;
            }
            QPushButton:enabled {
                background-color: #27ae60;
                color: white;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
                color: #7f8c8d;
            }
        """)
        self.btn_migrate.clicked.connect(self.start_migration)
        self.btn_migrate.setEnabled(False)
        main_layout.addWidget(self.btn_migrate)

        # --- 4. Área Inferior: Progreso y Logs ---
        bottom_group = QGroupBox("📋 Progreso y Registro")
        bottom_layout = QVBoxLayout(bottom_group)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        bottom_layout.addWidget(self.progress_bar)

        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setMaximumHeight(150)
        self.txt_log.setStyleSheet("""
            QTextEdit {
                font-family: 'Consolas', 'Monospace';
                font-size: 11px;
                background-color: #1e1e1e;
                color: #d4d4d4;
                border: 1px solid #333;
            }
        """)
        bottom_layout.addWidget(self.txt_log)

        main_layout.addWidget(bottom_group)

        # Barra de estado
        self.statusBar().showMessage("Listo. Configure origen y destino.")

    def on_source_ready(self, connector, conn_type):
        self.source_connector = connector
        self.log(f"✅ Origen configurado: {conn_type} - Tabla: {self.source_widget.get_selected_table()}")
        self.check_ready_to_migrate()

    def on_target_ready(self, connector, conn_type):
        self.target_connector = connector
        self.log(f"✅ Destino configurado: {conn_type} - Tabla: {self.target_widget.get_selected_table()}")
        self.check_ready_to_migrate()

    def check_ready_to_migrate(self):
        ready = bool(self.source_connector and self.target_connector and
                     self.source_widget.get_selected_table() and
                     self.target_widget.get_selected_table())
        self.btn_migrate.setEnabled(ready)
        if ready:
            self.statusBar().showMessage("Listo para migrar. Pulse 'INICIAR MIGRACIÓN'.")

    def start_migration(self):
        source_table = self.source_widget.get_selected_table()
        target_table = self.target_widget.get_selected_table()
        limit = self.spin_limit.value() if self.spin_limit.value() > 0 else None
        truncate = self.chk_truncate.isChecked()

        # Obtener esquemas para el mapeo
        try:
            self.log("📋 Obteniendo esquemas para mapeo de columnas...")
            source_schema = self.source_connector.get_schema(source_table)
            target_schema = self.target_connector.get_schema(target_table)
        except Exception as e:
            QMessageBox.warning(self, "Error esquema", f"No se pudo obtener esquema: {e}\nContinuando sin mapeo...")
            source_schema = []
            target_schema = []

        # Mostrar diálogo de mapeo si tenemos esquemas
        column_mapping = None
        if source_schema and target_schema:
            dialog = MappingDialog(source_schema, target_schema, source_table, target_table, self)
            # Capturar el mapeo vía signal de forma síncrona
            captured_mapping = []

            def on_mapping_ready(mapping):
                captured_mapping.append(mapping)

            dialog.mapping_ready.connect(on_mapping_ready)
            if dialog.exec() == QDialog.Accepted:
                if captured_mapping:
                    column_mapping = captured_mapping[0]
                    self.log(f"🔗 Mapeo personalizado aplicado: {sum(1 for m in column_mapping if m['enabled'])} columnas habilitadas")
                else:
                    self.log("⏭️ Mapeo vacío. Usando mapeo automático.")
                    column_mapping = self._build_auto_mapping(source_schema, target_schema)
            else:
                self.log("⏭️ Mapeo cancelado. Usando mapeo automático (nombres iguales).")
                column_mapping = self._build_auto_mapping(source_schema, target_schema)
        else:
            self.log("⏭️ Sin esquemas disponibles. Usando mapeo automático.")
            column_mapping = self._build_auto_mapping(source_schema, target_schema)

        # Deshabilitar UI durante migración
        self.set_ui_enabled(False)
        self.progress_bar.setValue(0)
        self.txt_log.clear()
        self.log(f"▶️ Iniciando: {source_table} → {target_table} (Límite: {limit or 'Ilimitado'})")

        # Crear y lanzar hilo
        self.migration_thread = MigrationThread(
            self.source_connector,
            self.target_connector,
            source_table,
            target_table,
            column_mapping=column_mapping,
            limit=limit,
            truncate_target=truncate
        )
        self.migration_thread.progress.connect(self.progress_bar.setValue)
        self.migration_thread.log_message.connect(self.log)
        self.migration_thread.finished_ok.connect(self.on_migration_finished)
        self.migration_thread.finished_error.connect(self.on_migration_error)
        self.migration_thread.start()

    def _build_auto_mapping(self, source_schema, target_schema) -> list:
        """Construye mapeo automático por nombre de columna (coincidencia inteligente)."""
        import unicodedata
        mapping = []

        def norm(s: str) -> str:
            if not s: return ""
            st = str(s).lower().strip()
            st = unicodedata.normalize('NFKD', st).encode('ASCII', 'ignore').decode('utf-8')
            st = st.replace(' ', '').replace('_', '').replace('-', '')
            if st in ['id', 'codigo', 'pk', 'key']:
                return 'id'
            return st

        target_norm = {norm(col.name): col.name for col in target_schema}
        for col in target_schema:
            if col.name == '_id':
                target_norm['id'] = '_id'

        for src_col in source_schema:
            target_name = target_norm.get(norm(src_col.name), src_col.name)
            mapping.append({
                "source": src_col.name,
                "target": target_name,
                "dtype": src_col.dtype if src_col.dtype in ['int', 'float', 'bool', 'string', 'datetime'] else None,
                "default": None,
                "enabled": True
            })
        return mapping

    def on_migration_finished(self, rows):
        self.log(f"🎉 ¡MIGRACIÓN FINALIZADA! Registros procesados: {rows}")
        QMessageBox.information(self, "Éxito", f"Migración completada correctamente.\nRegistros migrados: {rows}")
        self.set_ui_enabled(True)
        self.statusBar().showMessage(f"Completado: {rows} registros.")

    def on_migration_error(self, error_msg):
        self.log(f"💥 FALLO CRÍTICO: {error_msg}")
        QMessageBox.critical(self, "Error en Migración", f"La migración falló:\n{error_msg}")
        self.set_ui_enabled(True)
        self.statusBar().showMessage("Error en migración.")

    def set_ui_enabled(self, enabled):
        self.source_widget.setEnabled(enabled)
        self.target_widget.setEnabled(enabled)
        self.btn_migrate.setEnabled(enabled and self.source_connector and self.target_connector)
        self.spin_limit.setEnabled(enabled)
        self.chk_truncate.setEnabled(enabled)

    def log(self, message):
        from datetime import datetime
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.txt_log.append(f"[{timestamp}] {message}")
        # Auto-scroll
        self.txt_log.verticalScrollBar().setValue(self.txt_log.verticalScrollBar().maximum())

    def closeEvent(self, event):
        self.save_settings()
        if self.migration_thread and self.migration_thread.isRunning():
            reply = QMessageBox.question(self, "Salir", "Hay una migración en curso. ¿Detener y salir?",
                                         QMessageBox.Yes | QMessageBox.No)
            if reply == QMessageBox.Yes:
                self.migration_thread.stop()
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()

    def save_settings(self):
        settings = QSettings("DataMigrator", "DataMigratorPro")
        settings.setValue("geometry", self.saveGeometry())
        settings.setValue("windowState", self.saveState())
        settings.setValue("source_type", self.source_widget.get_connector_type())
        settings.setValue("target_type", self.target_widget.get_connector_type())

    def load_settings(self):
        settings = QSettings("DataMigrator", "DataMigratorPro")
        self.restoreGeometry(settings.value("geometry", b""))
        self.restoreState(settings.value("windowState", b""))