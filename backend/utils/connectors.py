import pandas as pd
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from sqlalchemy import create_engine, MetaData, Table, inspect, text
import pymongo
import duckdb
import os

class BaseConnector(ABC):
    @abstractmethod
    def get_schema(self) -> Dict[str, Any]:
        """Returns the structure of the data source."""
        pass

    @abstractmethod
    def get_sample(self, n: int = 5) -> List[Dict[str, Any]]:
        """Returns a small sample of the data."""
        pass

    @abstractmethod
    def execute_plan(self, plan: Dict[str, Any]) -> pd.DataFrame:
        """Executes a JSON Query Plan and returns a DataFrame."""
        pass

class DuckDBConnector(BaseConnector):
    def __init__(self, table_name: str, file_path: str):
        self.con = duckdb.connect(":memory:")
        self.table_name = table_name
        self.con.execute(f"CREATE TABLE {table_name} AS SELECT * FROM read_csv_auto('{file_path}')")

    def get_schema(self) -> Dict[str, Any]:
        df = self.con.execute(f"DESCRIBE {self.table_name}").fetchdf()
        return df.to_dict(orient="records")

    def get_sample(self, n: int = 5) -> List[Dict[str, Any]]:
        df = self.con.execute(f"SELECT * FROM {self.table_name} LIMIT {n}").fetchdf()
        return df.to_dict(orient="records")

    def execute_plan(self, plan: Dict[str, Any]) -> pd.DataFrame:
        df = self.con.execute(f"SELECT * FROM {self.table_name}").fetchdf()
        from backend.utils.db_utils import PlanExecutor
        return PlanExecutor.execute(df, plan)

class SQLConnector(BaseConnector):
    def __init__(self, connection_string: str, table_name: Optional[str] = None):
        # Extract and strip our custom 'table' parameter
        clean_conn_str = connection_string
        if '?' in connection_string:
            base, params_part = connection_string.split('?', 1)
            other_params = []
            for p in params_part.split('&'):
                if p.startswith('table='):
                    if not table_name:
                        table_name = p.split('=')[1]
                else:
                    other_params.append(p)
            
            clean_conn_str = base + ('?' + '&'.join(other_params) if other_params else '')

        clean_conn_str = clean_conn_str.replace('postgres://', 'postgresql://')
        self.engine = create_engine(clean_conn_str)
        self.table_name = table_name

    def get_schema(self) -> Dict[str, Any]:
        try:
            # First, check if the table actually exists using SQLAlchemy 2.0+ text()
            with self.engine.connect() as conn:
                try:
                    conn.execute(text(f"SELECT 1 FROM {self.table_name} LIMIT 1"))
                except Exception as e:
                    if "does not exist" in str(e).lower() or "undefinedtable" in str(e).lower():
                        raise Exception(f"Table '{self.table_name}' not found in database.")
                    raise e

            # Attempt standard inspection
            try:
                inspector = inspect(self.engine)
                columns = inspector.get_columns(self.table_name)
                if columns: return columns
            except Exception as e:
                print(f"Standard inspection failed: {e}. Falling back to sample-based discovery.")
            
            # Fallback for restricted public databases
            with self.engine.connect() as conn:
                df = pd.read_sql(text(f"SELECT * FROM {self.table_name} LIMIT 1"), conn)
                cols = []
                for col_name, dtype in df.dtypes.items():
                    cols.append({
                        "name": str(col_name),
                        "type": str(dtype)
                    })
                return cols
        except Exception as e:
            if "not found in database" in str(e):
                raise e
            raise Exception(f"Schema discovery failed for '{self.table_name}': {str(e)}")

    def get_sample(self, n: int = 5) -> List[Dict[str, Any]]:
        with self.engine.connect() as conn:
            df = pd.read_sql(text(f"SELECT * FROM {self.table_name} LIMIT {n}"), conn)
            return df.to_dict(orient="records")

    def execute_plan(self, plan: Dict[str, Any]) -> pd.DataFrame:
        with self.engine.connect() as conn:
            df = pd.read_sql(text(f"SELECT * FROM {self.table_name}"), conn)
            from backend.utils.db_utils import PlanExecutor
            return PlanExecutor.execute(df, plan)

class MongoConnector(BaseConnector):
    def __init__(self, connection_string: str, database: Optional[str] = None, collection: Optional[str] = None):
        clean_conn_str = connection_string
        if '?' in connection_string:
            base, params_part = connection_string.split('?', 1)
            other_params = []
            for p in params_part.split('&'):
                if p.startswith('collection='):
                    if not collection:
                        collection = p.split('=')[1]
                else:
                    other_params.append(p)
            clean_conn_str = base + ('?' + '&'.join(other_params) if other_params else '')

        try:
            path_part = clean_conn_str.split('://')[1].split('?')[0]
            if '/' in path_part and not database:
                database = path_part.split('/')[-1]
        except:
            pass

        self.client = pymongo.MongoClient(clean_conn_str, serverSelectionTimeoutMS=5000)
        self.db = self.client[database]
        self.coll = self.db[collection]

    def get_schema(self) -> Dict[str, Any]:
        # Test connection first
        try:
            self.client.admin.command('ping')
        except Exception as e:
            raise Exception(f"MongoDB connection failed: {str(e)}")

        doc = self.coll.find_one()
        if not doc: return []
        return [{"column_name": k, "data_type": type(v).__name__} for k, v in doc.items()]

    def get_sample(self, n: int = 5) -> List[Dict[str, Any]]:
        docs = list(self.coll.find().limit(n))
        for d in docs: d['_id'] = str(d['_id'])
        return docs

    def execute_plan(self, plan: Dict[str, Any]) -> pd.DataFrame:
        docs = list(self.coll.find())
        for d in docs: d['_id'] = str(d['_id'])
        df = pd.DataFrame(docs)
        if df.empty:
            return pd.DataFrame()
        from backend.utils.db_utils import PlanExecutor
        return PlanExecutor.execute(df, plan)
