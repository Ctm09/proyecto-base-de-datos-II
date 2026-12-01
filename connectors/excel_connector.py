import pandas as pd
from core.base_connector import BaseConnector, ColumnInfo

class ExcelConnector(BaseConnector):
    def connect(self):
        """Para Excel, la conexión es simplemente validar que el archivo existe."""
        self.file_path = self.config.get('path')
        if not self.file_path:
            raise ValueError("Se requiere la ruta del archivo Excel.")
        return True

    def get_tables(self) -> list:
        """En Excel, las 'tablas' son los nombres de las hojas."""
        xls = pd.ExcelFile(self.file_path)
        return xls.sheet_names

    def get_schema(self, table_name: str):
        """Infiere el esquema leyendo la primera fila (header) y algunas filas de datos."""
        # Leer solo 5 filas para inferir tipos rápido
        df = pd.read_excel(self.file_path, sheet_name=table_name, nrows=5)
        schema = []
        for col in df.columns:
            dtype = self._normalize_dtype(df[col].dtype)
            schema.append(ColumnInfo(name=str(col), dtype=dtype, nullable=True))
        return schema

    def _normalize_dtype(self, pandas_dtype) -> str:
        """Convierte tipos de Pandas a nuestros tipos estándar."""
        dtype_str = str(pandas_dtype)
        if 'int' in dtype_str: return 'int'
        if 'float' in dtype_str: return 'float'
        if 'bool' in dtype_str: return 'bool'
        if 'datetime' in dtype_str: return 'datetime'
        if 'object' in dtype_str: return 'string'
        return 'string'

    def extract_data(self, source_name: str, limit: int = 100) -> pd.DataFrame:
        """Lee una hoja específica de Excel."""
        df = pd.read_excel(self.file_path, sheet_name=source_name, nrows=limit)
        return df

    def load_data(self, df: pd.DataFrame, target_name: str):
        """Guarda un DataFrame en un nuevo archivo Excel."""
        df.to_excel(target_name, index=False)
        return True
