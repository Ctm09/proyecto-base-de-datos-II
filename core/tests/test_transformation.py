"""Unit tests for transformation module."""

import pandas as pd
import pytest
from core.transformation import (
    normalize_column_name,
    apply_column_mapping,
    validate_column_mapping,
    transform_for_target_df
)


def test_normalize_column_name():
    """Test column name normalization."""
    # Basic normalization
    assert normalize_column_name('  Datos Niño  ') == 'datos_nino'
    assert normalize_column_name('Café Name') == 'cafe_name'
    assert normalize_column_name('Nombre') == 'nombre'

    # Edge cases
    assert normalize_column_name('') == ''
    assert normalize_column_name('___') == '___'
    assert normalize_column_name('123name') == '_123name'


def test_apply_column_mapping():
    """Test column mapping functionality."""
    # Create test DataFrame
    df = pd.DataFrame({
        'nombre': ['Ana', None, 'Carlos'],
        'edad': ['30', '25', 'invalid'],
        'email': ['ana@example.com', 'bob@example.com', 'carlos@example.com'],
        'activo': ['true', 'false', 'true']
    })

    # Define column mapping
    mapping = [
        {'source': 'nombre', 'target': 'name', 'dtype': 'string', 'enabled': True},
        {'source': 'edad', 'target': 'age', 'dtype': 'int', 'enabled': True},
        {'source': 'email', 'target': 'email', 'dtype': 'string', 'enabled': False},  # disabled
        {'source': 'activo', 'target': 'active', 'dtype': 'bool', 'enabled': True}
    ]

    # Apply mapping
    result = apply_column_mapping(df, mapping)

    # Check column names - disabled mapping keeps 'email' in original position
    # Original order: nombre, edad, email, activo -> after mapping: name, age, email, active
    expected_columns = ['name', 'age', 'email', 'active']
    assert list(result.columns) == expected_columns

    # Check dtype conversions
    assert result['name'].dtype == 'string'
    assert result['age'].dtype == 'Int64'
    assert result['active'].dtype == 'boolean'
    assert result['email'].dtype == 'string'  # unchanged (disabled)

    # Check default values - 'invalid' coerces to NaN then fills with 0
    assert list(result['age']) == [30, 25, 0]
    assert result['active'].isna().sum() == 0  # 'true'/'false' mapped correctly


def test_validate_column_mapping():
    """Test column mapping validation."""
    source_columns = ['id', 'name', 'email', 'created_at']
    mapping = [
        {'source': 'id', 'target': 'user_id', 'enabled': True},
        {'source': 'name', 'target': 'full_name', 'enabled': False},  # disabled
        {'source': 'missing_col', 'target': 'new_col', 'enabled': True}  # missing source
    ]

    result = validate_column_mapping(mapping, source_columns)

    # Check validation results
    assert result['id'] == 'ok'
    assert result['name'] == 'disabled'
    assert result['missing_col'] == 'missing'
    assert result['email'] == 'unmapped'  # unmapped column
    assert result['created_at'] == 'unmapped'  # unmapped column


def test_transform_for_target_df():
    """Test DataFrame transformation to target schema."""
    # Create test DataFrame
    df = pd.DataFrame({
        'source_name': ['Alice', 'Bob'],
        'source_age': [25, 30],
        'source_email': ['a@x.com', 'b@y.com'],
        'source_active': ['true', 'false']
    })

    # Define target columns and mapping
    target_columns = ['name', 'age', 'email', 'active']
    mapping = [
        {'source': 'source_name', 'target': 'name', 'dtype': 'string', 'enabled': True},
        {'source': 'source_age', 'target': 'age', 'dtype': 'int', 'enabled': True},
        {'source': 'source_email', 'target': 'email', 'dtype': 'string', 'enabled': True},
        {'source': 'source_active', 'target': 'active', 'dtype': 'bool', 'enabled': True}
    ]

    # Transform
    result = transform_for_target_df(df, mapping, target_columns)

    # Check result
    assert list(result.columns) == target_columns
    assert list(result['name']) == ['Alice', 'Bob']
    assert list(result['age']) == [25, 30]
    assert list(result['email']) == ['a@x.com', 'b@y.com']
    assert list(result['active']) == [True, False]