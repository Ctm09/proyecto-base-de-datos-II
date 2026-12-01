"""
OracleApexConnector
-------------------
Conector que trabaja exclusivamente con Oracle APEX (sin acceso directo a la BD).
Se comunica con Oracle APEX / ORDS mediante sus servicios REST (GET/POST).

No requiere oracledb ni SQLAlchemy. Solo necesita:
  - URL base del servidor APEX/ORDS
  - Workspace, Application, Usuario y Contraseña de APEX
  - Endpoints REST configurados en APEX (GET/POST /tables/{tabla})
"""

import requests
import pandas as pd
from typing import List, Dict, Any, Optional
from core.base_connector import BaseConnector, ColumnInfo


class OracleApexConnector(BaseConnector):
    """
    Conexión a Oracle APEX mediante servicios REST.
    Implementa la interfaz de BaseConnector sin tocar la base de datos directamente.
    """

    def __init__(self, config: dict):
        super().__init__(config)
        self.session = requests.Session()
        self.base_url: Optional[str] = None
        self.auth_type: str = "basic"

    # ------------------------------------------------------------------
    #  Conexión
    # ------------------------------------------------------------------
    def connect(self):
        """
        Valida la conexión a Oracle APEX haciendo una petición ligera al servidor.

        Config espera: {
            'apex_url': 'https://mi-instancia.oraclecloud.com/apex',
            'workspace': 'MI_WORKSPACE',
            'application': 'MI_APP',
            'username': 'mi_usuario',
            'password': 'mi_password',
            'auth_type': 'basic'   # 'basic' | 'token'
        }
        """
        apex_url = self.config.get("apex_url", "").rstrip("/")
        workspace = self.config.get("workspace", "")
        application = self.config.get("application", "")
        username = self.config.get("username", "")
        password = self.config.get("password", "")
        self.auth_type = self.config.get("auth_type", "basic")

        missing = [
            k for k, v in {
                "apex_url": apex_url,
                "workspace": workspace,
                "application": application,
                "username": username,
                "password": password,
            }.items()
            if not v
        ]
        if missing:
            raise ValueError(
                "Faltan parámetros obligatorios para Oracle APEX: "
                + ", ".join(missing)
            )

        # URL base del servicio REST (patrón ORDS)
        # Ejemplo: https://mi-instancia.oraclecloud.com/ords/MI_WORKSPACE/
        self.base_url = f"{apex_url}/ords/{workspace}/"

        # Configurar autenticación HTTP
        self.session.headers.update({
            "Accept": "application/json",
            "Content-Type": "application/json",
        })

        if self.auth_type == "basic":
            self.session.auth = (username, password)
        elif self.auth_type == "token":
            token = self.config.get("token", "")
            if not token:
                raise ValueError("Para auth_type='token' se requiere el campo 'token'.")
            self.session.auth = None
            self.session.headers["Authorization"] = f"Bearer {token}"
        else:
            raise ValueError(
                f"auth_type '{self.auth_type}' no soportado. Use 'basic' o 'token'."
            )

        # Probar conectividad con un GET ligero a la raíz del servicio
        try:
            resp = self.session.get(self.base_url, timeout=10)
            # 200, 401 (autenticación OK pero recurso vacío), 404 (endpoint raíz no expuesto)
            # indican que el servidor responde y la conexión es válida.
            if resp.status_code in (200, 401, 404):
                return True
            resp.raise_for_status()
        except requests.ConnectionError as exc:
            raise ConnectionError(
                f"No se pudo conectar al servidor APEX ({apex_url}): {exc}"
            ) from exc
        except requests.Timeout as exc:
            raise ConnectionError(
                f"Tiempo de espera agotado conectando a APEX ({apex_url}): {exc}"
            ) from exc
        except requests.HTTPError as exc:
            # Si el servidor respondió con algún código HTTP, la red funciona.
            if exc.response is not None:
                return True
            raise ConnectionError(f"Error HTTP conectando a APEX: {exc}") from exc
        except Exception as exc:
            raise ConnectionError(f"Error conectando a APEX: {exc}") from exc

        return True

    # ------------------------------------------------------------------
    #  Helpers HTTP
    # ------------------------------------------------------------------
    def _get(self, endpoint: str, params: Optional[Dict] = None) -> Any:
        """Petición GET al servicio REST de APEX."""
        if not self.base_url:
            raise ConnectionError("No se ha llamado a connect() antes de hacer peticiones.")
        url = f"{self.base_url}{endpoint}"
        resp = self.session.get(url, params=params, timeout=30)
        resp.raise_for_status()
        try:
            return resp.json()
        except ValueError:
            return resp.text

    def _post(self, endpoint: str, json_body: Any) -> Any:
        """Petición POST al servicio REST de APEX."""
        if not self.base_url:
            raise ConnectionError("No se ha llamado a connect() antes de hacer peticiones.")
        url = f"{self.base_url}{endpoint}"
        resp = self.session.post(url, json=json_body, timeout=60)
        resp.raise_for_status()
        try:
            return resp.json()
        except ValueError:
            return resp.text

    # ------------------------------------------------------------------
    #  BaseConnector API
    # ------------------------------------------------------------------
    def get_tables(self) -> list:
        """Retorna lista de tablas disponibles vía REST (endpoint GET /tables)."""
        try:
            data = self._get("tables")
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                # El endpoint /tables no está expuesto; devolver lista vacía.
                return []
            raise

        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get("items", data.get("tables", []))
        return []

    def get_schema(self, table_name: str) -> List[ColumnInfo]:
        """Obtiene el esquema de una tabla vía REST.

        Intenta GET /tables/{tabla}/schema. Si no existe, infiere el esquema
        extrayendo una pequeña muestra de datos.
        """
        # 1) Intentar endpoint de esquema dedicado
        try:
            data = self._get(f"tables/{table_name}/schema")
            if isinstance(data, list):
                return [
                    ColumnInfo(
                        name=col.get("name", ""),
                        dtype=col.get("type", "string"),
                        nullable=col.get("nullable", True),
                        is_pk=col.get("is_pk", False),
                    )
                    for col in data
                ]
        except requests.HTTPError:
            pass

        # 2) Fallback: extraer 5 filas e inferir tipos de pandas
        try:
            df = self.extract_data(table_name, limit=5)
            schema: List[ColumnInfo] = []
            for col in df.columns:
                schema.append(ColumnInfo(
                    name=str(col),
                    dtype=self._infer_dtype(df[col]),
                    nullable=True,
                ))
            return schema
        except Exception:
            # Último recurso: sin esquema
            return []

    @staticmethod
    def _infer_dtype(series: pd.Series) -> str:
        """Infere el tipo estándar a partir de una Series de pandas."""
        dtype_str = str(series.dtype)
        if "int" in dtype_str:
            return "int"
        if "float" in dtype_str:
            return "float"
        if "bool" in dtype_str:
            return "bool"
        if "datetime" in dtype_str:
            return "datetime"
        return "string"

    def extract_data(self, source_name: str, limit: int = 100) -> pd.DataFrame:
        """Extrae datos de una tabla vía GET /tables/{tabla}."""
        params: Dict = {}
        if limit:
            params["limit"] = limit

        data = self._get(f"tables/{source_name}", params=params)

        # Normalizar la respuesta a una lista de registros
        if isinstance(data, list):
            records = data
        elif isinstance(data, dict):
            records = data.get("items", data.get("data", []))
        else:
            records = []

        if not records:
            return pd.DataFrame()

        return pd.DataFrame(records)

    def load_data(self, df: pd.DataFrame, target_name: str):
        """Carga un DataFrame en una tabla vía POST /tables/{tabla}/rows (bulk insert)."""
        if df.empty:
            return True

        batch_size = 500
        total = len(df)

        for i in range(0, total, batch_size):
            batch = df.iloc[i : i + batch_size]
            records = batch.to_dict(orient="records")
            self._post(f"tables/{target_name}/rows", records)

        return True