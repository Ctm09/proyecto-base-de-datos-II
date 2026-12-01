from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                             QLineEdit, QPushButton, QFormLayout, QGroupBox, QMessageBox,
                             QFileDialog, QSpinBox)
from PySide6.QtCore import Signal

class ConnectionWidget(QWidget):
    """
    Widget reutilizable para configurar una conexión a base de datos.
    Emite 'connection_ready' con el conector instanciado y configurado cuando todo está ok.
    """

    # Definición de campos por tipo de conector
    CONNECTOR_FIELDS = {
        "Excel": [
            {"key": "path", "label": "Archivo Excel (*.xlsx)", "type": "file", "placeholder": "Selecciona un archivo .xlsx"}
        ],
        "PostgreSQL": [
            {"key": "host", "label": "Host", "type": "text", "default": "localhost"},
            {"key": "port", "label": "Puerto", "type": "int", "default": 5432},
            {"key": "database", "label": "Base de Datos", "type": "text", "placeholder": "nombre_db"},
            {"key": "user", "label": "Usuario", "type": "text", "default": "postgres"},
            {"key": "password", "label": "Contraseña", "type": "password", "placeholder": "********"},
        ],
        "Oracle": [
            {"key": "apex_url", "label": "APEX URL", "type": "text", "placeholder": "https://mi-instancia.oraclecloud.com/apex"},
            {"key": "workspace", "label": "Workspace", "type": "text", "placeholder": "MI_WORKSPACE"},
            {"key": "application", "label": "Application ID", "type": "text", "placeholder": "100"},
            {"key": "username", "label": "Usuario APEX", "type": "text", "placeholder": "mi_usuario"},
            {"key": "password", "label": "Contraseña APEX", "type": "password", "placeholder": "********"},
            {"key": "auth_type", "label": "Auth Type", "type": "combo", "options": ["basic", "token"], "default": "basic"},
        ],
        "MongoDB": [
            {"key": "uri", "label": "URI de Conexión", "type": "text", "default": "mongodb://localhost:27017/"},
            {"key": "database", "label": "Base de Datos", "type": "text", "placeholder": "nombre_db"},
        ],
        "Cassandra": [
            {"key": "contact_points", "label": "Puntos de Contacto (IPs separadas por coma)", "type": "text", "default": "127.0.0.1"},
            {"key": "keyspace", "label": "Keyspace", "type": "text", "placeholder": "mi_keyspace"},
            {"key": "user", "label": "Usuario (opcional)", "type": "text", "placeholder": "cassandra"},
            {"key": "password", "label": "Contraseña (opcional)", "type": "password", "placeholder": "********"},
        ],
    }

    # Mapeo de nombre amigable a clase del conector
    CONNECTOR_MAP = {
        "Excel": "connectors.excel_connector.ExcelConnector",
        "PostgreSQL": "connectors.postgres_connector.PostgresConnector",
        "Oracle": "connectors.oracle_apex_connector.OracleApexConnector",
        "MongoDB": "connectors.mongodb_connector.MongoConnector",
        "Cassandra": "connectors.cassandra_connector.CassandraConnector",
    }

    connection_ready = Signal(object, str)  # Emite (instancia_conector, nombre_tipo)
    table_selected = Signal(str)            # Emite el nombre de la tabla seleccionada

    def __init__(self, title="Configurar Origen"):
        super().__init__()
        self.connector_instance = None
        self.connector_type = None
        self.init_ui(title)

    def init_ui(self, title):
        main_layout = QVBoxLayout(self)

        group = QGroupBox(title)
        layout = QVBoxLayout(group)

        # 1. Selector de tipo de base de datos
        type_layout = QHBoxLayout()
        type_layout.addWidget(QLabel("Tipo:"))
        self.combo_type = QComboBox()
        self.combo_type.addItems(self.CONNECTOR_FIELDS.keys())
        self.combo_type.currentTextChanged.connect(self.on_type_changed)
        type_layout.addWidget(self.combo_type)
        type_layout.addStretch()
        layout.addLayout(type_layout)

        # 2. Área dinámica de formularios
        self.form_container = QWidget()
        self.form_layout = QFormLayout(self.form_container)
        self.form_fields = {} # Guardamos referencias a los inputs {key: widget}
        layout.addWidget(self.form_container)

        # 3. Botones de acción
        btn_layout = QHBoxLayout()
        self.btn_test = QPushButton("Probar Conexión")
        self.btn_test.clicked.connect(self.test_connection)
        btn_layout.addWidget(self.btn_test)

        self.btn_load_tables = QPushButton("Cargar Tablas/Colecciones")
        self.btn_load_tables.clicked.connect(self.load_tables)
        btn_layout.addWidget(self.btn_load_tables)

        layout.addLayout(btn_layout)

        # 4. Selector de Tabla/Colección (se llena tras cargar)
        table_layout = QHBoxLayout()
        table_layout.addWidget(QLabel("Tabla / Colección:"))
        self.combo_tables = QComboBox()
        self.combo_tables.setEnabled(False)
        self.combo_tables.currentTextChanged.connect(self.table_selected.emit)
        table_layout.addWidget(self.combo_tables)
        layout.addLayout(table_layout)

        main_layout.addWidget(group)

        # Inicializar con el primer tipo
        self.on_type_changed(self.combo_type.currentText())

    def on_type_changed(self, connector_type):
        self.connector_type = connector_type
        self.clear_form()
        self.combo_tables.clear()
        self.combo_tables.setEnabled(False)

        fields = self.CONNECTOR_FIELDS.get(connector_type, [])
        for field in fields:
            self.add_form_field(field)

    def add_form_field(self, field_def):
        key = field_def["key"]
        label = field_def["label"]
        f_type = field_def.get("type", "text")
        default = field_def.get("default", "")
        placeholder = field_def.get("placeholder", "")

        if f_type == "file":
            widget = QLineEdit()
            widget.setPlaceholderText(placeholder)
            btn_browse = QPushButton("Examinar...")
            btn_browse.clicked.connect(lambda: self.browse_file(widget))
            h_layout = QHBoxLayout()
            h_layout.addWidget(widget)
            h_layout.addWidget(btn_browse)
            container = QWidget()
            container.setLayout(h_layout)
            self.form_layout.addRow(label, container)
            self.form_fields[key] = widget
        elif f_type == "password":
            widget = QLineEdit()
            widget.setEchoMode(QLineEdit.Password)
            widget.setPlaceholderText(placeholder)
            widget.setText(default)
            self.form_layout.addRow(label, widget)
            self.form_fields[key] = widget
        elif f_type == "int":
            widget = QSpinBox()
            widget.setRange(1, 65535)
            widget.setValue(default)
            self.form_layout.addRow(label, widget)
            self.form_fields[key] = widget
        elif f_type == "combo":
            widget = QComboBox()
            options = field_def.get("options", [])
            widget.addItems(options)
            if default:
                idx = widget.findText(str(default))
                if idx >= 0:
                    widget.setCurrentIndex(idx)
            self.form_layout.addRow(label, widget)
            self.form_fields[key] = widget
        else: # text
            widget = QLineEdit()
            widget.setPlaceholderText(placeholder)
            widget.setText(str(default))
            self.form_layout.addRow(label, widget)
            self.form_fields[key] = widget

    def browse_file(self, line_edit):
        file_path, _ = QFileDialog.getOpenFileName(self, "Seleccionar Archivo Excel", "", "Excel Files (*.xlsx *.xls)")
        if file_path:
            line_edit.setText(file_path)

    def clear_form(self):
        while self.form_layout.rowCount() > 0:
            self.form_layout.removeRow(0)
        self.form_fields.clear()

    def get_config(self):
        """Recolecta los valores del formulario en un diccionario."""
        config = {}
        for key, widget in self.form_fields.items():
            if isinstance(widget, QSpinBox):
                config[key] = widget.value()
            elif isinstance(widget, QLineEdit):
                config[key] = widget.text()
            elif isinstance(widget, QWidget):
                child = widget.findChild(QLineEdit)
                if child:
                    config[key] = child.text()
        return config

    def test_connection(self):
        config = self.get_config()
        if not self.validate_config(config):
            return

        # Para Cassandra, verificar disponibilidad antes
        if self.connector_type == "Cassandra":
            from connectors.cassandra_connector import CassandraConnector
            available, msg = CassandraConnector.is_available()
            if not available:
                QMessageBox.warning(self, "Cassandra no disponible",
                    f"El módulo cassandra-driver no está cargado.\n\n"
                    f"{msg}\n\n"
                    "Seleccione Python 3.11/3.12 o use Conda para obtener binarios precompilados.")
                return

        try:
            class_path = self.CONNECTOR_MAP[self.connector_type]
            module_path, class_name = class_path.rsplit('.', 1)
            module = __import__(module_path, fromlist=[class_name])
            ConnectorClass = getattr(module, class_name)

            self.connector_instance = ConnectorClass(config)
            self.connector_instance.connect()

            QMessageBox.information(self, "Éxito", f"Conexión a {self.connector_type} establecida correctamente.")
            self.btn_load_tables.setEnabled(True)
        except ImportError as e:
            QMessageBox.critical(self, "Error de Import", f"No se pudo importar el módulo:\n{str(e)}")
        except Exception as e:
            QMessageBox.critical(self, "Error de Conexión", f"No se pudo conectar:\n{str(e)}")
            self.connector_instance = None

    def load_tables(self):
        if not self.connector_instance:
            QMessageBox.warning(self, "Advertencia", "Primero debes probar la conexión.")
            return

        try:
            tables = self.connector_instance.get_tables()
            self.combo_tables.clear()
            self.combo_tables.addItems(tables)
            self.combo_tables.setEnabled(True)
            self.connection_ready.emit(self.connector_instance, self.connector_type)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No se pudieron listar las tablas:\n{str(e)}")

    def validate_config(self, config):
        if self.connector_type == "Excel" and not config.get("path"):
            QMessageBox.warning(self, "Falta archivo", "Debes seleccionar un archivo Excel.")
            return False
        if self.connector_type == "PostgreSQL" and not config.get("database"):
            QMessageBox.warning(self, "Falta base de datos", "El nombre de la base de datos es obligatorio.")
            return False
        if self.connector_type == "Oracle":
            # Validar campos de Oracle APEX
            required = ["apex_url", "workspace", "application", "username", "password"]
            missing = [field for field in required if not config.get(field)]
            if missing:
                QMessageBox.warning(self, "Faltan campos", f"Los siguientes campos son obligatorios para Oracle APEX: {', '.join(missing)}")
                return False
        if self.connector_type == "MongoDB" and not config.get("database"):
            QMessageBox.warning(self, "Falta base de datos", "El nombre de la base de datos es obligatorio.")
            return False
        if self.connector_type == "Cassandra" and not config.get("keyspace"):
            QMessageBox.warning(self, "Falta keyspace", "El keyspace es obligatorio.")
            return False
        return True

    def get_selected_table(self):
        return self.combo_tables.currentText()

    def get_connector_type(self):
        return self.connector_type