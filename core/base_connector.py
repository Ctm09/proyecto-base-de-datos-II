from abc import ABC, abstractmethod
import pandas as pd
from typing import List, Dict, Any

class ColumnInfo:
    """Estructura estándar para metadatos de columna."""
    def __init__(self, name: str, dtype: str, nullable: bool = True, is_pk: bool = False):
        self.name = name
        self.dtype = dtype          # Tipo normalizado: 'int', 'float', 'string', 'bool', 'datetime', 'object'
        self.nullable = nullable
        self.is_pk = is_pk

    def to_dict(self):
        return {"name": self.name, "dtype": self.dtype, "nullable": self.nullable, "is_pk": self.is_pk}

    @classmethod
    def from_dict(cls, data):
        return cls(data["name"], data["dtype"], data.get("nullable", True), data.get("is_pk", False))

class BaseConnector(ABC):
    def __init__(self, config: dict):
        self.config = config

    @abstractmethod
    def connect(self):
        """Establece la conexión con la base de datos."""
        pass

    @abstractmethod
    def get_tables(self) -> list:
        """Retorna una lista de tablas o colecciones disponibles."""
        pass

    @abstractmethod
    def get_schema(self, table_name: str) -> List[ColumnInfo]:
        """
        Retorna la lista de columnas con sus metadatos (nombre, tipo, nullable, PK).
        Fundamental para el Mapeo de Columnas.
        """
        pass

    @abstractmethod
    def extract_data(self, source_name: str, limit: int = 100) -> pd.DataFrame:
        """Extrae datos y los convierte a un DataFrame de Pandas."""
        pass

    @abstractmethod
    def load_data(self, df: pd.DataFrame, target_name: str):
        """Carga el DataFrame en el destino especificado."""
        pass
