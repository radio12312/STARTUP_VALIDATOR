"""Vector store using ChromaDB for semantic search and knowledge retrieval."""

import os
import json
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime
from uuid import uuid4

import chromadb
from chromadb.config import Settings as ChromaSettings

# Try to import sentence_transformers, fallback to chromadb's built-in embedding
try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False
    SentenceTransformer = None

from .schemas import (
    VectorDocument, SearchResult, CollectionStats, SessionManifest,
    AgentRecord, TaskRecord, ValidationCheckpoint, CrossValidationRecord
)


class VectorStore:
    """ChromaDB vector store for semantic search across sessions."""
    
    # Collection names
    RESEARCH_FINDINGS = "research_findings"
    AGENT_MEMORIES = "agent_memories"
    WEB_SEARCH_CACHE = "web_search_cache"
    FINANCIAL_DATA = "financial_data"
    SESSION_CONTEXTS = "session_contexts"
    VALIDATION_RESULTS = "validation_results"
    
    DEFAULT_COLLECTIONS = [
        RESEARCH_FINDINGS,
        AGENT_MEMORIES,
        WEB_SEARCH_CACHE,
        FINANCIAL_DATA,
        SESSION_CONTEXTS,
        VALIDATION_RESULTS
    ]
    
    def __init__(
        self,
        persist_path: str = "./workspace/chroma_db",
        embedding_model: str = "all-MiniLM-L6-v2"
    ):
        self.persist_path = Path(persist_path)
        self.persist_path.mkdir(parents=True, exist_ok=True)
        self.embedding_model_name = embedding_model
        
        # Initialize ChromaDB client
        self.client = chromadb.PersistentClient(
            path=str(self.persist_path),
            settings=ChromaSettings(
                anonymized_telemetry=False,
                allow_reset=True
            )
        )
        
        # Initialize embedding model if available
        self.embedding_model = None
        if SENTENCE_TRANSFORMERS_AVAILABLE:
            try:
                self.embedding_model = SentenceTransformer(embedding_model)
            except Exception:
                self.embedding_model = None
        
        # Initialize collections
        self.collections: Dict[str, chromadb.Collection] = {}
        self._init_collections()
    
    def _init_collections(self) -> None:
        """Initialize all default collections."""
        for collection_name in self.DEFAULT_COLLECTIONS:
            self.collections[collection_name] = self.client.get_or_create_collection(
                name=collection_name,
                metadata={"description": f"Collection for {collection_name}"}
            )
    
    def _get_collection(self, collection_name: str) -> chromadb.Collection:
        """Get or create a collection."""
        if collection_name not in self.collections:
            self.collections[collection_name] = self.client.get_or_create_collection(
                name=collection_name,
                metadata={"description": f"Collection for {collection_name}"}
            )
        return self.collections[collection_name]
    
    def _embed(self, text: str) -> List[float]:
        """Generate embedding for text using sentence-transformers."""
        if self.embedding_model is not None:
            return self.embedding_model.encode(text).tolist()
        # Fallback: return empty list, let chromadb handle it
        return []
    
    def _embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts."""
        if self.embedding_model is not None:
            return self.embedding_model.encode(texts).tolist()
        return []
    
    # ==================== Core Vector Operations ====================
    
    def _clean_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Clean metadata by removing None values (chromadb 1.x doesn't accept None)."""
        return {k: v for k, v in metadata.items() if v is not None}
    
    def add_document(
        self,
        collection: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        doc_id: Optional[str] = None,
        session_id: Optional[str] = None,
        agent_id: Optional[str] = None
    ) -> str:
        """Add a document to a collection with automatic embedding."""
        coll = self._get_collection(collection)
        
        if doc_id is None:
            doc_id = str(uuid4())
        
        if metadata is None:
            metadata = {}
        
        # Add system metadata
        metadata.update({
            "session_id": session_id or "",
            "agent_id": agent_id or "",
            "created_at": datetime.utcnow().isoformat(),
            "content_length": len(content)
        })
        
        # Clean metadata - remove None values
        metadata = self._clean_metadata(metadata)
        
        # Generate embedding if we have the model
        embedding = self._embed(content)
        
        # Add to collection - chromadb 1.x API
        if embedding:
            coll.add(
                ids=[doc_id],
                documents=[content],
                embeddings=[embedding],
                metadatas=[metadata]
            )
        else:
            # Let chromadb handle embedding with its default embedding function
            coll.add(
                ids=[doc_id],
                documents=[content],
                metadatas=[metadata]
            )
        
        return doc_id
    
    def add_documents_batch(
        self,
        collection: str,
        documents: List[Dict[str, Any]]
    ) -> List[str]:
        """Add multiple documents in batch."""
        coll = self._get_collection(collection)
        
        ids = []
        contents = []
        metadatas = []
        
        for doc in documents:
            doc_id = doc.get("id", str(uuid4()))
            content = doc["content"]
            metadata = doc.get("metadata", {})
            
            metadata.update({
                "session_id": doc.get("session_id", ""),
                "agent_id": doc.get("agent_id", ""),
                "created_at": datetime.utcnow().isoformat(),
                "content_length": len(content)
            })
            
            # Clean metadata
            metadata = self._clean_metadata(metadata)
            
            ids.append(doc_id)
            contents.append(content)
            metadatas.append(metadata)
        
        # Generate embeddings in batch if we have the model
        embeddings = self._embed_batch(contents) if self.embedding_model else None
        
        # Add to collection
        if embeddings:
            coll.add(
                ids=ids,
                documents=contents,
                embeddings=embeddings,
                metadatas=metadatas
            )
        else:
            coll.add(
                ids=ids,
                documents=contents,
                metadatas=metadatas
            )
        
        return ids
    
    def search(
        self,
        collection: str,
        query: str,
        n_results: int = 10,
        filter_metadata: Optional[Dict[str, Any]] = None,
        session_id: Optional[str] = None
    ) -> List[SearchResult]:
        """Semantic search in a collection."""
        coll = self._get_collection(collection)
        
        # Build filter
        where = filter_metadata or {}
        if session_id:
            where["session_id"] = session_id
        
        # Generate query embedding if we have the model
        query_embedding = self._embed(query) if self.embedding_model else None
        
        # Search - chromadb 1.x API
        if query_embedding:
            results = coll.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                where=where if where else None,
                include=["documents", "metadatas", "distances"]
            )
        else:
            # Use chromadb's built-in embedding function
            results = coll.query(
                query_texts=[query],
                n_results=n_results,
                where=where if where else None,
                include=["documents", "metadatas", "distances"]
            )
        
        # Format results
        search_results = []
        if results["ids"] and results["ids"][0]:
            for i, doc_id in enumerate(results["ids"][0]):
                metadata = results["metadatas"][0][i] if results["metadatas"] else {}
                distance = results["distances"][0][i] if results["distances"] else 0.0
                
                search_results.append(SearchResult(
                    id=doc_id,
                    collection=collection,
                    content=results["documents"][0][i],
                    metadata=metadata,
                    score=1.0 - distance,  # Convert distance to similarity
                    distance=distance,
                    session_id=metadata.get("session_id") or None,
                    agent_id=metadata.get("agent_id") or None
                ))
        
        return search_results
    
    def search_across_collections(
        self,
        query: str,
        collections: Optional[List[str]] = None,
        n_results_per_collection: int = 5,
        session_id: Optional[str] = None
    ) -> Dict[str, List[SearchResult]]:
        """Search across multiple collections."""
        if collections is None:
            collections = self.DEFAULT_COLLECTIONS
        
        results = {}
        for collection in collections:
            results[collection] = self.search(
                collection=collection,
                query=query,
                n_results=n_results_per_collection,
                session_id=session_id
            )
        
        return results
    
    def get_document(self, collection: str, doc_id: str) -> Optional[VectorDocument]:
        """Get a document by ID."""
        coll = self._get_collection(collection)
        
        results = coll.get(ids=[doc_id], include=["documents", "metadatas", "embeddings"])
        
        if not results["ids"]:
            return None
        
        metadata = results["metadatas"][0] if results["metadatas"] else {}
        
        # Handle embeddings - could be numpy array or list
        embedding = None
        if results["embeddings"] is not None:
            emb = results["embeddings"]
            if isinstance(emb, list) and len(emb) > 0:
                embedding = emb[0]
            elif hasattr(emb, '__len__') and len(emb) > 0:
                embedding = emb[0]
            if embedding is not None and hasattr(embedding, 'tolist'):
                embedding = embedding.tolist()
        
        return VectorDocument(
            id=results["ids"][0],
            collection=collection,
            content=results["documents"][0],
            metadata=metadata,
            embedding=embedding,
            session_id=metadata.get("session_id") or None,
            agent_id=metadata.get("agent_id") or None
        )
    
    def update_document(
        self,
        collection: str,
        doc_id: str,
        content: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Update a document."""
        coll = self._get_collection(collection)
        
        # Get existing document
        existing = coll.get(ids=[doc_id], include=["documents", "metadatas"])
        if not existing["ids"]:
            return False
        
        new_content = content if content is not None else existing["documents"][0]
        new_metadata = existing["metadatas"][0].copy() if existing["metadatas"] else {}
        if metadata:
            new_metadata.update(metadata)
        new_metadata["updated_at"] = datetime.utcnow().isoformat()
        
        # Clean metadata
        new_metadata = self._clean_metadata(new_metadata)
        
        # Generate new embedding if content changed
        embedding = self._embed(new_content) if content is not None and self.embedding_model else None
        
        # Update in collection
        if embedding:
            coll.update(
                ids=[doc_id],
                documents=[new_content],
                embeddings=[embedding],
                metadatas=[new_metadata]
            )
        else:
            coll.update(
                ids=[doc_id],
                documents=[new_content] if content is not None else None,
                metadatas=[new_metadata]
            )
        
        return True
    
    def delete_document(self, collection: str, doc_id: str) -> bool:
        """Delete a document by ID."""
        coll = self._get_collection(collection)
        
        try:
            coll.delete(ids=[doc_id])
            return True
        except Exception:
            return False
    
    def delete_by_session(self, session_id: str) -> Dict[str, int]:
        """Delete all documents for a session across all collections."""
        deleted_counts = {}
        
        for collection_name in self.DEFAULT_COLLECTIONS:
            coll = self._get_collection(collection_name)
            
            # Find documents for this session
            results = coll.get(
                where={"session_id": session_id},
                include=["documents"]
            )
            
            if results["ids"]:
                coll.delete(ids=results["ids"])
                deleted_counts[collection_name] = len(results["ids"])
            else:
                deleted_counts[collection_name] = 0
        
        return deleted_counts
    
    # ==================== Specialized Methods for Agent System ====================
    
    def save_research_finding(
        self,
        session_id: str,
        agent_id: str,
        finding: str,
        source: str,
        topic: str,
        confidence: float = 1.0,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Save a research finding."""
        meta = metadata or {}
        meta.update({
            "source": source,
            "topic": topic,
            "confidence": confidence,
            "type": "research_finding"
        })
        
        return self.add_document(
            collection=self.RESEARCH_FINDINGS,
            content=finding,
            metadata=meta,
            session_id=session_id,
            agent_id=agent_id
        )
    
    def save_agent_memory(
        self,
        session_id: str,
        agent_id: str,
        memory: str,
        memory_type: str = "general",
        importance: float = 1.0,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Save an agent memory."""
        meta = metadata or {}
        meta.update({
            "memory_type": memory_type,
            "importance": importance,
            "type": "agent_memory"
        })
        
        return self.add_document(
            collection=self.AGENT_MEMORIES,
            content=memory,
            metadata=meta,
            session_id=session_id,
            agent_id=agent_id
        )
    
    def save_web_search_result(
        self,
        query: str,
        results: List[Dict[str, Any]],
        session_id: Optional[str] = None,
        agent_id: Optional[str] = None
    ) -> str:
        """Cache web search results."""
        content = json.dumps({
            "query": query,
            "results": results
        })
        
        metadata = {
            "type": "web_search_cache",
            "query": query,
            "result_count": len(results)
        }
        
        return self.add_document(
            collection=self.WEB_SEARCH_CACHE,
            content=content,
            metadata=metadata,
            session_id=session_id,
            agent_id=agent_id
        )
    
    def get_cached_web_search(self, query: str, similarity_threshold: float = 0.85) -> Optional[List[Dict[str, Any]]]:
        """Get cached web search results if similar query exists."""
        results = self.search(
            collection=self.WEB_SEARCH_CACHE,
            query=query,
            n_results=1
        )
        
        if results and results[0].score >= similarity_threshold:
            cached = json.loads(results[0].content)
            return cached.get("results")
        
        return None
    
    def save_financial_data(
        self,
        session_id: str,
        agent_id: str,
        data: Dict[str, Any],
        data_type: str,
        source: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Save financial data."""
        content = json.dumps(data)
        
        meta = metadata or {}
        meta.update({
            "data_type": data_type,
            "source": source,
            "type": "financial_data"
        })
        
        return self.add_document(
            collection=self.FINANCIAL_DATA,
            content=content,
            metadata=meta,
            session_id=session_id,
            agent_id=agent_id
        )
    
    def save_session_context(
        self,
        session_id: str,
        context: str,
        context_type: str = "summary",
        agent_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Save session context for cross-session retrieval."""
        meta = metadata or {}
        meta.update({
            "context_type": context_type,
            "type": "session_context"
        })
        
        return self.add_document(
            collection=self.SESSION_CONTEXTS,
            content=context,
            metadata=meta,
            session_id=session_id,
            agent_id=agent_id
        )
    
    def save_validation_result(
        self,
        session_id: str,
        agent_id: str,
        validation_name: str,
        result: Dict[str, Any],
        status: str,
        score: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Save validation result for retrieval."""
        content = json.dumps({
            "validation_name": validation_name,
            "result": result,
            "status": status,
            "score": score
        })
        
        meta = metadata or {}
        meta.update({
            "validation_name": validation_name,
            "status": status,
            "score": score,
            "type": "validation_result"
        })
        
        return self.add_document(
            collection=self.VALIDATION_RESULTS,
            content=content,
            metadata=meta,
            session_id=session_id,
            agent_id=agent_id
        )
    
    # ==================== Collection Management ====================
    
    def get_collection_stats(self, collection: str) -> CollectionStats:
        """Get statistics for a collection."""
        coll = self._get_collection(collection)
        count = coll.count()
        
        # Get sample to estimate total characters
        sample = coll.get(limit=min(100, count), include=["documents"])
        total_chars = sum(len(doc) for doc in sample.get("documents", []))
        avg_chars = total_chars / len(sample.get("documents", [])) if sample.get("documents") else 0
        estimated_total = int(avg_chars * count)
        
        return CollectionStats(
            collection_name=collection,
            document_count=count,
            total_characters=estimated_total,
            last_updated=datetime.utcnow()
        )
    
    def list_collections(self) -> List[str]:
        """List all collection names."""
        return [c.name for c in self.client.list_collections()]
    
    def reset_collection(self, collection: str) -> None:
        """Reset (delete and recreate) a collection."""
        try:
            self.client.delete_collection(collection)
        except Exception:
            pass
        
        self.collections[collection] = self.client.create_collection(
            name=collection,
            metadata={"description": f"Collection for {collection}"}
        )
    
    def reset_all(self) -> None:
        """Reset all collections."""
        for collection in self.DEFAULT_COLLECTIONS:
            self.reset_collection(collection)
    
    # ==================== Deduplication ====================
    
    def find_similar(
        self,
        collection: str,
        content: str,
        threshold: float = 0.9,
        n_results: int = 5
    ) -> List[SearchResult]:
        """Find similar documents for deduplication."""
        return self.search(
            collection=collection,
            query=content,
            n_results=n_results
        )
    
    def add_if_unique(
        self,
        collection: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        similarity_threshold: float = 0.9,
        **kwargs
    ) -> tuple[str, bool]:
        """Add document only if no similar document exists.
        
        Returns:
            Tuple of (doc_id, is_new) where is_new is True if added, False if duplicate found.
        """
        similar = self.find_similar(collection, content, threshold=similarity_threshold, n_results=1)
        
        if similar and similar[0].score >= similarity_threshold:
            return similar[0].id, False
        
        doc_id = self.add_document(collection, content, metadata, **kwargs)
        return doc_id, True
    
    def close(self) -> None:
        """Close the vector store."""
        # ChromaDB persistent client doesn't need explicit close
        pass