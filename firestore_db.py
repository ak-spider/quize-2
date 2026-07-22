"""Firebase Firestore client bootstrap with a local JSON fallback.

Replaces the old sqlite3 connection helper. All models now talk to
Firestore collections instead of SQL tables.

Credentials resolution order:
  1. FIREBASE_CREDENTIALS env var -> path to a service-account JSON key.
  2. firebase_key.json sitting next to this file (not committed to git).
  3. Application Default Credentials (e.g. GOOGLE_APPLICATION_CREDENTIALS
     env var, or a GCP-hosted environment that provides them automatically).
  4. Local Mock Firestore fallback (saves to database/local_db.json).
"""
import os
import json
import uuid
import firebase_admin
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_KEY_PATH = os.path.join(BASE_DIR, "firebase_key.json")

_client = None
_use_mock = False


def datetime_parser(dct):
    for k, v in dct.items():
        if isinstance(v, str):
            # Parse ISO datetime string to datetime object
            if len(v) >= 19 and '-' in v and 'T' in v and ':' in v:
                try:
                    dct[k] = datetime.fromisoformat(v)
                except ValueError:
                    pass
    return dct


class MockFirestore:
    def __init__(self, filepath=None):
        if filepath is None:
            filepath = os.path.join(BASE_DIR, "database", "local_db.json")
        self.filepath = filepath
        self._load()

    def _load(self):
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    self.data = json.load(f, object_hook=datetime_parser)
            except Exception:
                self.data = {}
        else:
            self.data = {}
        os.makedirs(os.path.dirname(self.filepath), exist_ok=True)

    def _save(self):
        with open(self.filepath, "w", encoding="utf-8") as f:
            json.dump(self.data, f, default=lambda x: x.isoformat() if isinstance(x, datetime) else str(x), indent=2)

    def collection(self, name):
        return MockCollectionReference(self, name)

    def batch(self):
        return MockWriteBatch(self)


class MockCollectionReference:
    def __init__(self, client, name):
        self.client = client
        self.name = name
        if name not in self.client.data:
            self.client.data[name] = {}

    def document(self, doc_id=None):
        if doc_id is None:
            doc_id = str(uuid.uuid4())
        else:
            doc_id = str(doc_id)
        return MockDocumentReference(self.client, self.name, doc_id)

    def stream(self):
        col_data = self.client.data.get(self.name, {})
        return [MockDocumentSnapshot(self.client, self.name, doc_id, data) for doc_id, data in col_data.items()]

    def where(self, field, op, value):
        return MockQuery(self, field, op, value)


class MockQuery:
    def __init__(self, collection_ref, field, op, value):
        self.collection_ref = collection_ref
        self.filters = [(field, op, value)]
        self._limit = None

    def where(self, field, op, value):
        self.filters.append((field, op, value))
        return self

    def limit(self, count):
        self._limit = count
        return self

    def stream(self):
        docs = self.collection_ref.stream()
        filtered_docs = []
        for doc in docs:
            match = True
            doc_dict = doc.to_dict() or {}
            for field, op, value in self.filters:
                val = doc_dict.get(field)
                if op == "==":
                    if val != value:
                        match = False
                elif op == "!=":
                    if val == value:
                        match = False
                elif op == ">":
                    if val is None or val <= value:
                        match = False
                elif op == "<":
                    if val is None or val >= value:
                        match = False
            if match:
                filtered_docs.append(doc)
        if self._limit is not None:
            filtered_docs = filtered_docs[:self._limit]
        return filtered_docs


class MockDocumentReference:
    def __init__(self, client, collection_name, doc_id):
        self.client = client
        self.collection_name = collection_name
        self.id = doc_id

    def get(self):
        col_data = self.client.data.get(self.collection_name, {})
        if self.id in col_data:
            return MockDocumentSnapshot(self.client, self.collection_name, self.id, col_data[self.id])
        return MockDocumentSnapshot(self.client, self.collection_name, self.id, None)

    def set(self, data, merge=False):
        if self.collection_name not in self.client.data:
            self.client.data[self.collection_name] = {}
        
        serialized_data = self._serialize_dict(data)
        
        if merge:
            existing = self.client.data[self.collection_name].get(self.id, {})
            existing.update(serialized_data)
            self.client.data[self.collection_name][self.id] = existing
        else:
            self.client.data[self.collection_name][self.id] = serialized_data
        self.client._save()

    def update(self, data):
        if self.collection_name not in self.client.data:
            self.client.data[self.collection_name] = {}
        
        serialized_data = self._serialize_dict(data)
        existing = self.client.data[self.collection_name].get(self.id, {})
        existing.update(serialized_data)
        self.client.data[self.collection_name][self.id] = existing
        self.client._save()

    def delete(self):
        if self.collection_name in self.client.data and self.id in self.client.data[self.collection_name]:
            del self.client.data[self.collection_name][self.id]
            self.client._save()

    def _serialize_dict(self, d):
        res = {}
        for k, v in d.items():
            if isinstance(v, datetime):
                res[k] = v
            else:
                res[k] = v
        return res


class MockDocumentSnapshot:
    def __init__(self, client, collection_name, doc_id, data):
        self.client = client
        self.collection_name = collection_name
        self.id = doc_id
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return self._data

    @property
    def reference(self):
        return MockDocumentReference(self.client, self.collection_name, self.id)


class MockWriteBatch:
    def __init__(self, client):
        self.client = client
        self.ops = []

    def set(self, ref, data, merge=False):
        self.ops.append(('set', ref, data, merge))

    def commit(self):
        for op_type, ref, data, merge in self.ops:
            if op_type == 'set':
                ref.set(data, merge=merge)
        self.ops = []


def get_firestore():
    global _client, _use_mock
    if _client is not None:
        return _client

    # --- Option 1: raw JSON string in env var (preferred on Render / cloud) ---
    cred_json_str = os.environ.get("FIREBASE_CREDENTIALS_JSON", "")
    if cred_json_str:
        try:
            if not firebase_admin._apps:
                from firebase_admin import credentials
                cred_dict = json.loads(cred_json_str)
                cred = credentials.Certificate(cred_dict)
                firebase_admin.initialize_app(cred)
            from firebase_admin import firestore
            _client = firestore.client()
            return _client
        except Exception as e:
            print(f"Warning: Failed to initialize Firebase from FIREBASE_CREDENTIALS_JSON: {e}")

    # --- Option 2: path to a service-account JSON file ---
    cred_path = os.environ.get("FIREBASE_CREDENTIALS", DEFAULT_KEY_PATH)
    if os.path.exists(cred_path):
        try:
            if not firebase_admin._apps:
                from firebase_admin import credentials
                cred = credentials.Certificate(cred_path)
                firebase_admin.initialize_app(cred)
            from firebase_admin import firestore
            _client = firestore.client()
            return _client
        except Exception as e:
            print(f"Warning: Failed to load Firebase certificate from {cred_path}: {e}")

    # --- Option 3: Application Default Credentials (GCP hosted env) ---
    try:
        if not firebase_admin._apps:
            firebase_admin.initialize_app()
        from firebase_admin import firestore
        _client = firestore.client()
        return _client
    except Exception:
        pass

    # --- Fallback: local Mock Firestore ---
    print("Warning: Firebase credentials not found. Utilizing local Mock Firestore database at database/local_db.json")
    _use_mock = True
    _client = MockFirestore()
    return _client
