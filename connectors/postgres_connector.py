import pandas as pd
from sqlalchemy import create_engine, inspect
from core.base_connector import BaseConnector, ColumnInfo

class PostgresConnector(BaseConnector):
    def __init__(self, config: dict):
        super().__init__(config)
        self.engine = None

    def connect(self):
        """
        Config espera: {
            'user': 'postgres',
            'password': 'tu_password',
            'host': 'localhost',
            'port': '5432',
            'database': 'tu_base'
        }
        """
        user = self.config.get('user')
        password = self.config.get('password')
        host = self.config.get('host', 'localhost')
        port = self.config.get('port', '5432')
        database = self.config.get('database')

        connection_string = f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{database}"
        self.engine = create_engine(connection_string)

        # Probamos la conexión
        with self.engine.connect() as conn:
            pass
        return True

    def get_tables(self) -> list:
        """Retorna la lista de tablas en el esquema público de la base de datos."""
        inspector = inspect(self.engine)
        return inspector.get_table_names()

    def get_schema(self, table_name: str):
        """Obtiene el esquema real de la tabla desde PostgreSQL usando SQLAlchemy Inspector."""
        inspector = inspect(self.engine)
        columns = inspector.get_columns(table_name)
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
        """Convierte tipos SQLAlchemy a nuestros tipos estándar."""
        type_str = str(sqlalchemy_type).upper()
        if 'INTEGER' in type_str or 'BIGINT' in type_str or 'SMALLINT' in type_str: return 'int'
        if 'NUMERIC' in type_str or 'DECIMAL' in type_str or 'FLOAT' in type_str or 'REAL' in type_str: return 'float'
        if 'BOOLEAN' in type_str: return 'bool'
        if 'TIMESTAMP' in type_str or 'DATE' in type_str or 'TIME' in type_str: return 'datetime'
        if 'UUID' in type_str: return 'uuid'
        if 'JSON' in type_str: return 'json'
        return 'string'  # VARCHAR, TEXT, CHAR, etc.

    def extract_data(self, source_name: str, limit: int = 100) -> pd.DataFrame:
        """Extrae datos de una tabla de Postgres usando Pandas."""
        from sqlalchemy import text
        query = text("SELECT * FROM :source_name LIMIT :limit")
        df = pd.read_sql(query, self.engine, params={"source_name": source_name, "limit": limit})
        return df

    def load_data(self, df: pd.DataFrame, target_name: str):
        """Carga un DataFrame en una tabla de Postgres."""
        # if_exists puede ser 'fail', 'replace', o 'append'
        df.to_sql(target_name, self.engine, if_exists='append', index=False)
        return True
