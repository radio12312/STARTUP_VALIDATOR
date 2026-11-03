"""
Vector DB MCP Server

Provides vector database operations using ChromaDB.
Supports store, retrieve, get, delete, and count operations.
"""

import os
import uuid
from typing import Any, Dict, List, Optional, Union
from dataclasses import dataclass

import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer

from .base import MCPServer


@dataclass
class Document:
    id: str
    content: str
    metadata: Dict[str, Any]
    embedding: Optional[List[float]] = None


class VectorDBServer(MCPServer):
    """MCP Server for vector database operations with ChromaDB."""
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 8104,
        persist_directory: str = "./workspace/chroma_db",
        embedding_model: str = "all-MiniLM-L6-v2"
    ):
        self.persist_directory = persist_directory
        self.embedding_model_name = embedding_model
        
        # Initialize ChromaDB client
        self.client = chromadb.PersistentClient(
            path=persist_directory,
            settings=ChromaSettings(anonymized_telemetry=False)
        )
        
        # Initialize embedding model
        self.embedding_model = SentenceTransformer(embedding_model)
        
        super().__init__(
            name="vector_db",
            version="1.0.0",
            host=host,
            port=port,
            description=f"Vector database with ChromaDB ({embedding_model})"
        )
    
    def _get_or_create_collection(self, name: str):
        """Get or create a collection."""
        try:
            return self.client.get_collection(name)
        except Exception:
            return self.client.create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"}
            )
    
    def _embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for texts."""
        embeddings = self.embedding_model.encode(texts, convert_to_tensor=False)
        return embeddings.tolist()
    
    def setup_tools(self):
        """Register vector DB tools."""
        
        @self.register_tool(
            name="store",
            description="Store documents in a collection",
            input_schema={
                "type": "object",
                "properties": {
                    "collection": {"type": "string", "description": "Collection name"},
                    "documents": {"type": "array", "items": {"type": "string"}, "description": "Document contents"},
                    "metadatas": {"type": "array", "items": {"type": "object"}, "description": "Metadata for each document"},
                    "ids": {"type": "array", "items": {"type": "string"}, "description": "Optional custom IDs"}
                },
                "required": ["collection", "documents"]
            }
        )
        def store(collection: str, documents: List[str], metadatas: List[Dict[str, Any]] = None, ids: List[str] = None) -> Dict[str, Any]:
            return self._store(collection, documents, metadatas, ids)
        
        @self.register_tool(
            name="retrieve",
            description="Retrieve similar documents from a collection",
            input_schema={
                "type": "object",
                "properties": {
                    "collection": {"type": "string", "description": "Collection name"},
                    "query": {"type": "string", "description": "Query text"},
                    "k": {"type": "integer", "default": 5, "description": "Number of results"},
                    "filter": {"type": "object", "description": "Metadata filter (ChromaDB where clause)"}
                },
                "required": ["collection", "query"]
            }
        )
        def retrieve(collection: str, query: str, k: int = 5, filter: Dict[str, Any] = None) -> Dict[str, Any]:
            return self._retrieve(collection, query, k, filter)
        
        @self.register_tool(
            name="get",
            description="Get documents by IDs",
            input_schema={
                "type": "object",
                "properties": {
                    "collection": {"type": "string", "description": "Collection name"},
                    "ids": {"type": "array", "items": {"type": "string"}, "description": "Document IDs"}
                },
                "required": ["collection", "ids"]
            }
        )
        def get(collection: str, ids: List[str]) -> Dict[str, Any]:
            return self._get(collection, ids)
        
        @self.register_tool(
            name="delete",
            description="Delete documents from a collection",
            input_schema={
                "type": "object",
                "properties": {
                    "collection": {"type": "string", "description": "Collection name"},
                    "ids": {"type": "array", "items": {"type": "string"}, "description": "Document IDs to delete"},
                    "filter": {"type": "object", "description": "Metadata filter for deletion"}
                }
            }
        )
        def delete(collection: str, ids: List[str] = None, filter: Dict[str, Any] = None) -> Dict[str, Any]:
            return self._delete(collection, ids, filter)
        
        @self.register_tool(
            name="count",
            description="Count documents in a collection",
            input_schema={
                "type": "object",
                "properties": {
                    "collection": {"type": "string", "description": "Collection name"}
                },
                "required": ["collection"]
            }
        )
        def count(collection: str) -> Dict[str, Any]:
            return self._count(collection)
        
        @self.register_tool(
            name="list_collections",
            description="List all collections",
            input_schema={
                "type": "object",
                "properties": {}
            }
        )
        def list_collections() -> Dict[str, Any]:
            return self._list_collections()
        
        @self.register_tool(
            name="create_collection",
            description="Create a new collection",
            input_schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Collection name"},
                    "metadata": {"type": "object", "description": "Collection metadata"}
                },
                "required": ["name"]
            }
        )
        def create_collection(name: str, metadata: Dict[str, Any] = None) -> Dict[str, Any]:
            return self._create_collection(name, metadata)
        
        @self.register_tool(
            name="delete_collection",
            description="Delete a collection",
            input_schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Collection name"}
                },
                "required": ["name"]
            }
        )
        def delete_collection(name: str) -> Dict[str, Any]:
            return self._delete_collection(name)
    
    def setup_resources(self):
        """Register resources."""
        
        @self.register_resource(
            uri="vector-db://collections",
            name="Collections List",
            description="List all collections with stats",
            mime_type="application/json"
        )
        def collections_list() -> Dict[str, Any]:
            return self._list_collections()
        
        @self.register_resource(
            uri="vector-db://embedding-model",
            name="Embedding Model Info",
            description="Current embedding model information",
            mime_type="application/json"
        )
        def embedding_model_info() -> Dict[str, Any]:
            return {
                "model": self.embedding_model_name,
                "dimension": self.embedding_model.get_sentence_embedding_dimension()
            }
    
    def setup_prompts(self):
        """Register prompts."""
        
        @self.register_prompt(
            name="vector_search_strategy",
            description="Generate prompts for vector search strategies",
            arguments=[
                {"name": "use_case", "type": "string", "description": "Use case (RAG, similarity search, classification, etc.)"}
            ]
        )
        def vector_search_strategy(use_case: str) -> List[Dict[str, str]]:
            return [
                {"role": "user", "content": f"Design a vector search strategy for {use_case}"},
                {"role": "user", "content": f"What metadata filters would be useful for {use_case}?"},
                {"role": "user", "content": f"How to optimize retrieval for {use_case}?"}
            ]
    
    # Core vector DB methods
    def _store(
        self,
        collection: str,
        documents: List[str],
        metadatas: List[Dict[str, Any]] = None,
        ids: List[str] = None
    ) -> Dict[str, Any]:
        """Store documents in collection."""
        coll = self._get_or_create_collection(collection)
        
        # Generate IDs if not provided
        if ids is None:
            ids = [str(uuid.uuid4()) for _ in documents]
        elif len(ids) != len(documents):
            raise ValueError("Number of IDs must match number of documents")
        
        # Generate embeddings
        embeddings = self._embed_texts(documents)
        
        # Prepare metadatas - ensure non-empty dicts for ChromaDB
        if metadatas is None:
            metadatas = [{"_empty": True} for _ in documents]
        elif len(metadatas) != len(documents):
            raise ValueError("Number of metadatas must match number of documents")
        else:
            # Ensure no empty dicts - ChromaDB requires non-empty metadata
            metadatas = [
                meta if meta and len(meta) > 0 else {"_empty": True}
                for meta in metadatas
            ]
        
        # Add to collection
        coll.add(
            ids=ids,
            documents=documents,
            metadatas=metadatas,
            embeddings=embeddings
        )
        
        return {
            "collection": collection,
            "stored": len(documents),
            "ids": ids
        }
    
    def _retrieve(
        self,
        collection: str,
        query: str,
        k: int = 5,
        filter: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """Retrieve similar documents."""
        coll = self._get_or_create_collection(collection)
        
        # Generate query embedding
        query_embedding = self._embed_texts([query])[0]
        
        # Query collection
        results = coll.query(
            query_embeddings=[query_embedding],
            n_results=k,
            where=filter,
            include=["documents", "metadatas", "distances"]
        )
        
        # Format results
        matches = []
        if results["ids"] and results["ids"][0]:
            for i in range(len(results["ids"][0])):
                matches.append({
                    "id": results["ids"][0][i],
                    "content": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i],
                    "distance": results["distances"][0][i],
                    "similarity": 1 - results["distances"][0][i]  # Cosine similarity
                })
        
        return {
            "collection": collection,
            "query": query,
            "count": len(matches),
            "results": matches
        }
    
    def _get(self, collection: str, ids: List[str]) -> Dict[str, Any]:
        """Get documents by IDs."""
        coll = self._get_or_create_collection(collection)
        
        results = coll.get(
            ids=ids,
            include=["documents", "metadatas", "embeddings"]
        )
        
        documents = []
        # Handle numpy arrays from ChromaDB
        result_ids = results["ids"]
        result_embeddings = results["embeddings"]
        if hasattr(result_ids, '__len__') and len(result_ids) > 0:
            for i in range(len(result_ids)):
                # Check embeddings safely (numpy array truth value is ambiguous)
                embedding = None
                if result_embeddings is not None and hasattr(result_embeddings, '__len__') and len(result_embeddings) > i:
                    embedding = result_embeddings[i]
                documents.append({
                    "id": result_ids[i],
                    "content": results["documents"][i],
                    "metadata": results["metadatas"][i],
                    "embedding": embedding
                })
        
        return {
            "collection": collection,
            "count": len(documents),
            "documents": documents
        }
    
    def _delete(self, collection: str, ids: List[str] = None, filter: Dict[str, Any] = None) -> Dict[str, Any]:
        """Delete documents from collection."""
        coll = self._get_or_create_collection(collection)
        
        if ids is None and filter is None:
            raise ValueError("Either ids or filter must be provided")
        
        if ids:
            coll.delete(ids=ids)
            deleted_count = len(ids)
        else:
            # Delete by filter - get matching IDs first
            results = coll.get(where=filter, include=[])
            result_ids = results["ids"]
            if hasattr(result_ids, '__len__') and len(result_ids) > 0:
                coll.delete(ids=result_ids)
                deleted_count = len(result_ids)
            else:
                deleted_count = 0
        
        return {
            "collection": collection,
            "deleted": deleted_count,
            "message": f"Deleted {deleted_count} documents"
        }
    
    def _count(self, collection: str) -> Dict[str, Any]:
        """Count documents in collection."""
        coll = self._get_or_create_collection(collection)
        count = coll.count()
        
        return {
            "collection": collection,
            "count": count
        }
    
    def _list_collections(self) -> Dict[str, Any]:
        """List all collections."""
        collections = self.client.list_collections()
        
        result = []
        for coll in collections:
            try:
                count = coll.count()
            except Exception:
                count = 0
            result.append({
                "name": coll.name,
                "count": count,
                "metadata": coll.metadata
            })
        
        return {
            "collections": result,
            "total": len(result)
        }
    
    def _create_collection(self, name: str, metadata: Dict[str, Any] = None) -> Dict[str, Any]:
        """Create a new collection."""
        try:
            coll = self.client.create_collection(
                name=name,
                metadata=metadata or {"hnsw:space": "cosine"}
            )
            return {
                "name": name,
                "created": True,
                "message": f"Created collection: {name}"
            }
        except Exception as e:
            raise ValueError(f"Failed to create collection: {str(e)}")
    
    def _delete_collection(self, name: str) -> Dict[str, Any]:
        """Delete a collection."""
        try:
            self.client.delete_collection(name)
            return {
                "name": name,
                "deleted": True,
                "message": f"Deleted collection: {name}"
            }
        except Exception as e:
            raise ValueError(f"Failed to delete collection: {str(e)}")


# Module-level app for uvicorn module:app startup
vector_db_server = VectorDBServer()
app = vector_db_server.app