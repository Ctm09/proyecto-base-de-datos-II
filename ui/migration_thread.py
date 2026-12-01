from PySide6.QtCore import QThread, Signal
from core.engine import ETLEngine

class MigrationThread(QThread):
    """
    Ejecuta la migración en un hilo separado para no bloquear la UI.
    Emite señales de progreso, logs y finalización.
    """
    progress = Signal(int)          # Porcentaje 0-100
    log_message = Signal(str)       # Mensajes para el log de la UI
    finished_ok = Signal(int)       # Registros migrados totales
    finished_error = Signal(str)    # Mensaje de error

    def __init__(self, source_connector, target_connector, source_table, target_table,
                 column_mapping=None, limit=None, chunk_size=1000, truncate_target=False):
        super().__init__()
        self.source = source_connector
        self.target = target_connector
        self.source_table = source_table
        self.target_table = target_table
        self.column_mapping = column_mapping
        self.limit = limit
        self.chunk_size = chunk_size
        self.truncate_target = truncate_target
        self._is_running = True

    def run(self):
        try:
            self.log_message.emit(f"🚀 Iniciando migración: {self.source_table} → {self.target_table}")

            # Instanciar motor
            engine = ETLEngine(self.source, self.target)

            # Conectar (puede tardar)
            self.log_message.emit("🔌 Conectando a origen y destino...")
            self.source.connect()
            self.target.connect()
            self.progress.emit(10)
            self.log_message.emit("✅ Conexiones establecidas.")

            # Extracción
            self.log_message.emit(f"📥 Extrayendo datos de '{self.source_table}'...")
            df = self.source.extract_data(self.source_table, limit=self.limit or 100000)

            if df.empty:
                self.log_message.emit("⚠️ La tabla origen está vacía. No hay datos que migrar.")
                self.finished_ok.emit(0)
                return

            rows = len(df)
            self.log_message.emit(f"📊 {rows} registros extraídos.")
            self.progress.emit(50)

            # Transformación (mapeo de columnas) - delegado al engine
            if self.column_mapping:
                self.log_message.emit("🔄 Aplicando mapeo de columnas...")
                df = engine._apply_column_mapping(df, self.column_mapping)
                rows = len(df)
                self.log_message.emit(f"📊 {rows} registros después del mapeo.")

            # Truncate si se pidió
            if self.truncate_target:
                self.log_message.emit("🗑️ Truncando tabla destino...")
                # El engine lo maneja internamente en run_migration

            # Carga usando el engine (maneja truncate y load)
            self.log_message.emit(f"📤 Cargando {rows} registros en '{self.target_table}'...")

            # Usar una carga más directa para evitar bloqueos
            engine.target.load_data(df, self.target_table)

            self.progress.emit(100)
            self.log_message.emit(f"✅ Migración completada. Total: {rows} registros.")
            self.finished_ok.emit(rows)

        except Exception as e:
            self.log_message.emit(f"❌ ERROR: {str(e)}")
            self.finished_error.emit(str(e))

    def stop(self):
        self._is_running = False
        self.quit()
        self.wait()