import pandas as pd
from core.base_connector import BaseConnector, ColumnInfo

# Verificar disponibilidad al importar el módulo
CASSANDRA_AVAILABLE = False
CASSANDRA_ERROR_MSG = ""
try:
    from cassandra.cluster import Cluster
    from cassandra.auth import PlainTextAuthProvider
    CASSANDRA_AVAILABLE = True
except ImportError as e:
    CASSANDRA_ERROR_MSG = str(e)


class CassandraConnector(BaseConnector):
    def __init__(self, config: dict):
        super().__init__(config)
        self.cluster = None
        self.session = None

    @classmethod
    def is_available(cls) -> tuple[bool, str]:
        """Retorna (disponible, mensaje_error_si_no)"""
        return CASSANDRA_AVAILABLE, CASSANDRA_ERROR_MSG

    def connect(self):
        """
        Config espera: {
            'contact_points': ['127.0.0.1'],
            'keyspace': 'tu_keyspace',
            'user': 'username',      # Opcional
            'password': 'password'   # Opcional
        }
        """
        if not CASSANDRA_AVAILABLE:
            raise ImportError(
                "❌ Cassandra no disponible: cassandra-driver no está instalado.\n\n"
                "🔧 SOLUCIONES PARA WINDOWS PYTHON 3.15:\n\n"
                "OPCIÓN 1 - Recomendada (Conda):\n"
                "   conda install -c conda-forge python-cassandra-driver\n\n"
                "Esto descarga binarios precompilados que NO requieren compilación.\n\n"
                "OPCIÓN 2 - Python 3.11/3.12:\n"
                "   1. Instalar Python 3.11 o 3.12 (tienen wheels oficiales)\n"
                "   2. pip install cassandra-driver\n\n"
                "OPCIÓN 3 - Visual C++ Build Tools:\n"
                "   1. Descargar e instalar: https://visualstudio.microsoft.com/visual-cpp-build-tools/\n"
                "   2. Asegurarse de usar el prompt x64 (no x86) para evitar error de arquitectura\n"
                "   3. pip install cassandra-driver\n\n"
                f"Detalle técnico: {CASSANDRA_ERROR_MSG}\n\n"
                "⚠️ Nota: Python 3.15 en Windows no tiene wheel precompilado oficial, "
                "por lo que siempre requiere compilación."
            )

        contact_points = self.config.get('contact_points', ['127.0.0.1'])
        keyspace = self.config.get('keyspace')
        user = self.config.get('user')
        password = self.config.get('password')

        auth_provider = None
        if user and password:
            auth_provider = PlainTextAuthProvider(username=user, password=password)

        self.cluster = Cluster(contact_points=contact_points, auth_provider=auth_provider)
        self.session = self.cluster.connect(keyspace)
        return True

    def get_tables(self) -> list:
        """En Cassandra, las 'tablas' son las tablas dentro del keyspace actual."""
        if not self.cluster or not self.session:
            return []
        keyspace_metadata = self.cluster.metadata.keyspaces.get(self.session.keyspace)
        if keyspace_metadata:
            return list(keyspace_metadata.tables.keys())
        return []

    def get_schema(self, table_name: str):
        """Obtiene el esquema de la tabla desde los metadatos de Cassandra."""
        if not self.cluster or not self.session:
            return []
        keyspace_metadata = self.cluster.metadata.keyspaces.get(self.session.keyspace)
        if not keyspace_metadata:
            return []

        table_metadata = keyspace_metadata.tables.get(table_name)
        if not table_metadata:
            return []

        schema = []
        partition_keys = set(table_metadata.partition_key)
        clustering_keys = set(table_metadata.clustering_key)
        all_pks = partition_keys.union(clustering_keys)

        for col_name, col_type in table_metadata.columns.items():
            dtype = self._normalize_dtype(col_type)
            is_pk = col_name in all_pks
            nullable = not is_pk
            schema.append(ColumnInfo(name=col_name, dtype=dtype, nullable=nullable, is_pk=is_pk))
        return schema

    def _normalize_dtype(self, cql_type) -> str:
        """Convierte tipos CQL a nuestros tipos estándar."""
        type_str = str(cql_type).lower()
        if 'int' in type_str or 'counter' in type_str or 'varint' in type_str: return 'int'
        if 'float' in type_str or 'double' in type_str or 'decimal' in type_str: return 'float'
        if 'bool' in type_str: return 'bool'
        if 'uuid' in type_str or 'timeuuid' in type_str: return 'uuid'
        if 'timestamp' in type_str or 'date' in type_str or 'time' in type_str: return 'datetime'
        if 'blob' in type_str: return 'binary'
        if 'inet' in type_str: return 'ip'
        return 'string'

    def extract_data(self, source_name: str, limit: int = 100) -> pd.DataFrame:
        """Extrae filas de una tabla de Cassandra."""
        query = f"SELECT * FROM {source_name} LIMIT {limit}"
        rows = self.session.execute(query)
        data = [dict(row._asdict()) for row in rows]
        if not data:
            return pd.DataFrame()
        return pd.DataFrame(data)

    def load_data(self, df: pd.DataFrame, target_name: str):
        """Inserta los registros de un DataFrame en una tabla de Cassandra."""
        if df.empty:
            return True

        columns = list(df.columns)
        placeholders = ", ".join(["%s"] * len(columns))
        cols_str = ", ".join(columns)

        query = f"INSERT INTO {target_name} ({cols_str}) VALUES ({placeholders})"
        prepared = self.session.prepare(query)

        for _, row in df.iterrows():
            values = tuple(row)
            self.session.execute(prepared, values)

        return True
