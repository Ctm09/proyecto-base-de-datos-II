import pandas as pd
import datetime
from pymongo import MongoClient
from core.base_connector import BaseConnector, ColumnInfo
from bson import ObjectId

class MongoConnector(BaseConnector):
    def __init__(self, config: dict):
        super().__init__(config)
        self.client = None
        self.db = None

    def connect(self):
        """
        Config espera: {
            'uri': 'mongodb://localhost:27017/',
            'database': 'nombre_base'
        }
        """
        uri = self.config.get('uri', 'mongodb://localhost:27017/')
        db_name = self.config.get('database')

        if not db_name:
            raise ValueError("Se requiere el nombre de la base de datos de MongoDB.")

        self.client = MongoClient(uri)
        self.db = self.client[db_name]

        # Verificar conexión haciendo un ping
        self.client.admin.command('ping')
        return True

    def get_tables(self) -> list:
        """En MongoDB, las 'tablas' equivalen a las colecciones."""
        return self.db.list_collection_names()

    def get_schema(self, table_name: str):
        """
        Infiere el esquema muestreando documentos de la colección o leyendo las reglas $jsonSchema.
        """
        collection = self.db[table_name]
        sample_docs = list(collection.find().limit(100))

        keys_with_types = {}

        if sample_docs:
            for doc in sample_docs:
                for k, v in doc.items():
                    if k not in keys_with_types and v is not None:
                        keys_with_types[k] = self._infer_type(v)
                    elif k not in keys_with_types:
                        keys_with_types[k] = 'string'

        # También inspeccionar $jsonSchema en los metadatos de la colección
        try:
            colls = list(self.db.list_collections(filter={'name': table_name}))
            if colls and 'options' in colls[0]:
                validator = colls[0]['options'].get('validator', {})
                json_schema = validator.get('$jsonSchema', {})
                props = json_schema.get('properties', {})
                for prop_name, prop_def in props.items():
                    if prop_name not in keys_with_types:
                        btype = prop_def.get('bsonType', 'string')
                        if isinstance(btype, list):
                            btype = btype[0]
                        keys_with_types[prop_name] = self._normalize_bson_type(btype)
        except Exception as e:
            print(f"Advertencia al leer $jsonSchema de Mongo: {e}")

        if not keys_with_types:
            return []

        schema = []
        for key in sorted(list(keys_with_types.keys())):
            dtype = keys_with_types.get(key, 'string')
            is_pk = (key == '_id')
            nullable = not is_pk
            schema.append(ColumnInfo(name=key, dtype=dtype, nullable=nullable, is_pk=is_pk))
        return schema

    def _normalize_bson_type(self, btype: str) -> str:
        btype = str(btype).lower()
        if btype in ['int', 'long']: return 'int'
        if btype in ['double', 'decimal']: return 'float'
        if btype == 'bool': return 'bool'
        if btype == 'date': return 'datetime'
        if btype == 'objectid': return 'string'
        return 'string'

    def _infer_type(self, value) -> str:
        if isinstance(value, ObjectId): return 'objectid'
        if isinstance(value, bool): return 'bool'
        if isinstance(value, int): return 'int'
        if isinstance(value, float): return 'float'
        if isinstance(value, dict): return 'object' # Documento anidado
        if isinstance(value, list): return 'array'
        # Intentar detectar fecha ISO string
        if isinstance(value, str):
            # Heurística simple para fechas ISO
            if len(value) >= 19 and value[4] == '-' and value[7] == '-' and 'T' in value:
                return 'datetime'
        return 'string'

    def extract_data(self, source_name: str, limit: int = 100) -> pd.DataFrame:
        """Extrae documentos de una colección de MongoDB y los convierte en DataFrame."""
        collection = self.db[source_name]
        documents = list(collection.find().limit(limit))

        if not documents:
            return pd.DataFrame()

        # Convertir ObjectId de Mongo a string para evitar problemas con Pandas
        for doc in documents:
            if '_id' in doc:
                doc['_id'] = str(doc['_id'])

        return pd.DataFrame(documents)

    def load_data(self, df: pd.DataFrame, target_name: str):
        """Carga un DataFrame como documentos dentro de una colección de MongoDB."""
        collection = self.db[target_name]

        records = df.to_dict(orient='records')

        cleaned_records = []
        for doc in records:
            clean_doc = {}
            for k, v in doc.items():
                if pd.isna(v):
                    clean_doc[k] = None
                elif isinstance(v, pd.Timestamp):
                    clean_doc[k] = v.to_pydatetime()
                elif type(v) is datetime.date:
                    # Convertir date a datetime para que MongoDB lo acepte
                    clean_doc[k] = datetime.datetime.combine(v, datetime.time.min)
                else:
                    clean_doc[k] = v
            cleaned_records.append(clean_doc)

        if cleaned_records:
            collection.insert_many(cleaned_records)
        return True
