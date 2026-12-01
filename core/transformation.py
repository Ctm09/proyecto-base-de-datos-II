"""Transformation logic for data migration ETL pipeline.

Contains column mapping, normalization, and transformation operations
that can be applied to pandas DataFrames during migration.
"""

import pandas as pd
import numpy as np
import unicodedata
from typing import List, Dict, Optional, Any, Callable
from core.base_connector import ColumnInfo


def normalize_column_name(name: str) -> str:
    """Normalize a column name using NFKD unicodedata normalization.

    Converts to lowercase, removes diacritics, replaces spaces with underscores,
    and makes the name a valid Python identifier.
    """
    if not name:
        return name
    # NFKD normalization to decompose characters with diacritics
    normalized = unicodedata.normalize('NFKD', str(name))
    # Remove combining characters (diacritics)
    normalized = ''.join(
        c for c in normalized
        if not unicodedata.category(c) == 'Mn'
    )
    # Lowercase and replace spaces/ special chars with underscores
    normalized = normalized.lower().strip()
    normalized = '_'.join(normalized.split())
    # Remove any remaining non-alphanumeric chars except underscores
    normalized = ''.join(c for c in normalized if c.isalnum() or c == '_')
    # Ensure it starts with a letter or underscore
    if normalized and not normalized[0].isalpha() and normalized[0] != '_':
        normalized = '_' + normalized
    return normalized


def apply_column_mapping(
    df: pd.DataFrame,
    column_mapping: List[Dict],
    rename_func: Callable = normalize_column_name
) -> pd.DataFrame:
    """Apply column mapping configuration to a DataFrame.

    The column_mapping is a list of dicts with keys:
        - "source": source column name
        - "target": target column name
        - "dtype": target data type ('int', 'float', 'string', 'bool', 'uuid', 'datetime', 'binary')
        - "default": default value if source is missing or enabled is False
        - "enabled": whether this mapping should be applied

    Mapping is only applied when "enabled" is True.

    Args:
        df: Input DataFrame to transform
        column_mapping: List of mapping configuration dicts
        rename_func: Function to normalize column names (default: normalize_column_name)

    Returns:
        Transformed DataFrame with renamed/mapped columns
    """
    if not column_mapping:
        return df

    # Build rename mapping from enabled entries
    rename_map = {}
    for mapping in column_mapping:
        if not mapping.get("enabled", True):
            continue
        source = mapping.get("source", "")
        target = mapping.get("target", "")
        if source and target:
            # Use provided target or normalize source name
            rename_map[source] = target or rename_func(source)

    # Apply renames
    if rename_map:
        df = df.rename(columns=rename_map)

    # Apply dtype conversions
    for mapping in column_mapping:
        if not mapping.get("enabled", True):
            continue
        target_col = mapping.get("target", "")
        dtype = mapping.get("dtype", "")
        default = mapping.get("default", None)

        if target_col not in df.columns:
            continue

        if default is not None:
            df[target_col] = df[target_col].fillna(default)

        if dtype == "int":
            df[target_col] = pd.to_numeric(df[target_col], errors="coerce").fillna(0).astype("Int64")
        elif dtype == "float":
            df[target_col] = pd.to_numeric(df[target_col], errors="coerce").fillna(0.0).astype("float64")
        elif dtype == "bool":
            df[target_col] = df[target_col].astype(str).map({
                "true": True, "yes": True, "1": True,
                "false": False, "no": False, "0": False
            }).fillna(default if default is not None else False).astype('boolean')
        elif dtype == "uuid":
            df[target_col] = df[target_col].astype(str).map(
                lambda x: unicodedata.normalize('NFKD', x) if pd.notna(x) else x
            )
        elif dtype == "datetime":
            df[target_col] = pd.to_datetime(df[target_col], errors="coerce")

    return df


def validate_column_mapping(
    column_mapping: List[Dict],
    source_columns: List[str]
) -> Dict[str, str]:
    """Validate column mapping configuration against source DataFrame columns.

    Returns a dict mapping source column names to validation status:
        - "ok": column exists and is enabled
        - "missing": column not found in source
        - "disabled": mapping exists but is disabled

    Args:
        column_mapping: List of mapping configuration dicts
        source_columns: List of actual column names from the source DataFrame

    Returns:
        Dict mapping source column names to status strings
    """
    status = {}
    enabled_columns = set()

    for mapping in column_mapping:
        source = mapping.get("source", "")
        enabled = mapping.get("enabled", True)

        if not source:
            continue

        if not enabled:
            status[source] = "disabled"
            continue

        if source in source_columns:
            status[source] = "ok"
            enabled_columns.add(source)
        else:
            status[source] = "missing"

    # Mark source columns that have no mapping
    for col in source_columns:
        if col not in status:
            status[col] = "unmapped"

    return status


def transform_for_target_df(
    df: pd.DataFrame,
    column_mapping: List[Dict],
    target_columns: List[str]
) -> pd.DataFrame:
    """Transform DataFrame columns to match target schema.

    Ensures that the DataFrame has exactly the target columns specified,
    in the correct order, with proper types and defaults.

    Args:
        df: Input DataFrame (after mapping)
        column_mapping: Full mapping configuration
        target_columns: List of target column names in desired order

    Returns:
        DataFrame with columns reordered and typed for target
    """
    if not column_mapping and set(df.columns) == set(target_columns):
        return df

    # Build the rename map from mapping config (enabled only)
    rename_map = {}
    for mapping in column_mapping:
        source = mapping.get("source", "")
        target = mapping.get("target", "")
        if source and target and mapping.get("enabled", True):
            rename_map[source] = target

    # Rename columns
    df = df.rename(columns=rename_map)

    # Ensure all target columns exist
    for tc in target_columns:
        if tc not in df.columns:
            df[tc] = None

    # Select and order columns
    df = df[[tc for tc in target_columns if tc in df.columns]]

    # Apply dtype conversions from enabled mapping
    for mapping in column_mapping:
        if not mapping.get("enabled", True):
            continue
        source = mapping.get("source", "")
        target = mapping.get("target", "")
        dtype = mapping.get("dtype", "")
        default = mapping.get("default", None)

        if target not in df.columns:
            continue

        if dtype == "int":
            df[target] = pd.to_numeric(df[target], errors="coerce").fillna(0 if default is None else default).astype("Int64")
        elif dtype == "float":
            df[target] = pd.to_numeric(df[target], errors="coerce").fillna(default if default is not None else 0.0).astype("float64")
        elif dtype == "bool":
            df[target] = df[target].astype(str).map({
                "true": True, "yes": True, "1": True,
                "false": False, "no": False, "0": False
            }).fillna(default if default is not False else False)
        elif dtype == "datetime":
            df[target] = pd.to_datetime(df[target], errors="coerce")

    return df