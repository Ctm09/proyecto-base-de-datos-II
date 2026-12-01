import pandas as pd
import oracledb
from sqlalchemy import create_engine, inspect
from core.base_connector import BaseConnector, ColumnInfo

class OracleConnector(BaseConnector):
    def __init__(self, config: dict):
        super().__init__(config)
        self.engine = None

    def connect(self):
        """
        Config espera: {
            'user': 'system',
            'password': 'tu_password',
            'host': 'localhost',
            'port': '1521',
            'service_name': 'ORCL'
        }
        """
        user = self.config.get('user')
        password = self.config.get('password')
        host = self.config.get('host', 'localhost')
        port = self.config.get('port', '1521')
        service_name = self.config.get('service_name', 'ORCL')

        # Usamos el modo delgado (Thin mode) de oracledb, sin requerir Oracle Client pesado
        dsn = oracledb.makedsn(host, port, service_name=service_name)
        connection_string = f"oracle+oracledb://{user}:{password}@{dsn}"

        self.engine = create_engine(connection_string)

        # Probamos la conexión
        with self.engine.connect() as conn:
            pass
        return True

    def get_tables(self) -> list:
        """Retorna la lista de tablas del usuario conectado en Oracle."""
        inspector = inspect(self.engine)
        return inspector.get_table_names()

    def get_schema(self, table_name: str):
        """Obtiene el esquema real de la tabla desde Oracle usando SQLAlchemy Inspector."""
        inspector = inspect(self.engine)
        columns = inspector.get_columns(table_name)
        # Oracle PK detection via inspector can be tricky, fallback to basic
        pk_constraint = inspector.get_pk_constraint(table_name)
        pk_columns = pk_constraint.get('constrained_columns', [])

        schema = []
        for col in columns:
            dtype = self._normalize_dtype(col['type'])
            nullable = col.get('nullable', True)
            is_pk = col['name'] in pk_columns
            schema.append(ColumnInfo(name=col['name'], dtype=dtype, nullable=nullable, is_pk=is_pk))
        return schema

    def _normalize_dtype(self, sqlalchemy_type) -> str:
        """Convierte tipos SQLAlchemy (Oracle dialect) a nuestros tipos estándar."""
        type_str = str(sqlalchemy_type).upper()
        if 'NUMBER' in type_str:
            # NUMBER(38,0) -> int, NUMBER(10,2) -> float
            if 'NUMBER(' in type_str and ')' in type_str:
                precision_scale = type_str.split('(')[1].split(')')[0]
                if ',' in precision_scale:
                    scale = int(precision_scale.split(',')[1])
                    if scale == 0: return 'int'
                else:
                    return 'int'
            return 'float'
        if 'INTEGER' in type_str: return 'int'
        if 'FLOAT' in type_str or 'BINARY_FLOAT' in type_str or 'BINARY_DOUBLE' in type_str: return 'float'
        if 'VARCHAR' in type_str or 'NVARCHAR' in type_str or 'CHAR' in type_str or 'NCHAR' in type_str or 'CLOB' in type_str or 'NCLOB' in type_str: return 'string'
        if 'DATE' in type_str or 'TIMESTAMP' in type_str: return 'datetime'
        if 'RAW' in type_str or 'BLOB' in type_str: return 'binary'
        return 'string'

    def extract_data(self, source_name: str, limit: int = 100) -> pd.DataFrame:
        """Extrae datos de una tabla de Oracle."""
        from sqlalchemy import text
        query = text("SELECT * FROM :source_name FETCH FIRST :limit ROWS ONLY")
        df = pd.read_sql(query, self.engine, params={"source_name": source_name, "limit": limit})
        return df

    def load_data(self, df: pd.DataFrame, target_name: str):
        """Carga un DataFrame en una tabla de Oracle."""
        df.to_sql(target_name, self.engine, if_exists='append', index=False)
        return True
