import pandas as pd
import numpy as np
from core.base_connector import BaseConnector
from core.transformation import apply_column_mapping
from typing import Dict, List, Optional, Any

class ETLEngine:
    def __init__(self, source_connector: BaseConnector, target_connector: BaseConnector):
        self.source = source_connector
        self.target = target_connector

    def run_migration(self, source_table: str, target_table: str,
                      column_mapping: Optional[List[Dict]] = None,
                      limit: int = None, chunk_size: int = 1000,
                      truncate_target: bool = False):
        """
        Ejecuta la migración aplicando mapeo de columnas.

        Args:
            column_mapping: Lista de dicts con la configuración de mapeo por columna.
                Ej: [
                    {"source": "id", "target": "user_id", "dtype": "int", "default": None, "enabled": True},
                    {"source": "name", "target": "full_name", "dtype": "string", "default": "Sin Nombre", "enabled": True},
                    {"source": "email", "target": "email", "dtype": "string", "enabled": False}  # Se ignora
                ]
            truncate_target: Si True, intenta truncar la tabla destino antes de insertar (solo SQL).
        """
        # 1. Establecer conexiones
        self.source.connect()
        self.target.connect()

        # 1.5 Truncate si se pide y el conector lo soporta (tiene engine SQLAlchemy)
        if truncate_target and hasattr(self.target, 'engine') and self.target.engine:
            try:
                from sqlalchemy import text
                with self.target.engine.connect() as conn:
                    conn.execute(text("TRUNCATE TABLE :table"), {"table": target_table})
                    conn.commit()
            except Exception as e:
                print(f"Advertencia: No se pudo truncar tabla destino: {e}")

        # 2. Extracción
        fetch_limit = limit if limit else 100000
        df = self.source.extract_data(source_table, limit=fetch_limit)

        if df.empty:
            raise ValueError(f"No se encontraron datos en la fuente '{source_table}'.")

        # 3. Transformación / Mapeo de Columnas (delegado a core.transformation)
        if column_mapping:
            df = apply_column_mapping(df, column_mapping)

        # 4. Carga
        self.target.load_data(df, target_table)
        return len(df)

    def _apply_column_mapping(self, df: pd.DataFrame, mapping: List[Dict]) -> pd.DataFrame:
        """
        Aplica el mapeo al DataFrame:
        - Filtra columnas deshabilitadas (enabled=False)
        - Renombra columnas (source -> target)
        - Castea tipos de datos (dtype)
        - Rellena nulos con valores por defecto (default)
        """
        # 1. Construir diccionario de renombrado y lista de columnas a mantener
        rename_dict = {}
        cast_dict = {}
        defaults = {}
        enabled_cols = []

        for col_map in mapping:
            if not col_map.get("enabled", True):
                continue

            src = col_map.get("source")
            tgt = col_map.get("target", src)
            dtype = col_map.get("dtype")
            default = col_map.get("default")

            if src not in df.columns:
                # Columna origen no existe, si hay default la creamos, sino warning
                if default is not None:
                    df[src] = default
                else:
                    print(f"Advertencia: Columna origen '{src}' no encontrada en datos.")
                    continue

            enabled_cols.append(src)
            if src != tgt:
                rename_dict[src] = tgt
            if dtype:
                cast_dict[tgt if src != tgt else src] = dtype
            if default is not None:
                defaults[tgt if src != tgt else src] = default

        # 2. Filtrar solo columnas habilitadas
        df = df[enabled_cols].copy()

        # 3. Renombrar
        if rename_dict:
            df.rename(columns=rename_dict, inplace=True)

        # 4. Aplicar defaults (llenar NaN) ANTES de castear
        for col, default_val in defaults.items():
            if col in df.columns:
                df[col] = df[col].fillna(default_val)

        # 5. Castear tipos
        for col, dtype in cast_dict.items():
            if col in df.columns:
                df[col] = self._cast_column(df[col], dtype)

        return df

    def _cast_column(self, series: pd.Series, target_dtype: str) -> pd.Series:
        """Intenta castear una Series de Pandas al tipo objetivo."""
        try:
            if target_dtype == 'int':
                # Int nullable para soportar NaN -> pd.NA
                return pd.to_numeric(series, errors='coerce').astype('Int64')
            elif target_dtype == 'float':
                return pd.to_numeric(series, errors='coerce').astype('float64')
            elif target_dtype == 'bool':
                # Mapear valores comunes a bool
                return series.astype(str).str.lower().map({
                    'true': True, '1': True, 'yes': True, 'si': True, 'sí': True,
                    'false': False, '0': False, 'no': False
                }).astype('boolean') # Nullable boolean
            elif target_dtype == 'datetime':
                return pd.to_datetime(series, errors='coerce')
            elif target_dtype == 'string':
                return series.astype(str).replace('nan', pd.NA).astype('string')
            else:
                return series
        except Exception as e:
            print(f"Error casteando columna '{series.name}' a {target_dtype}: {e}")
            return series
