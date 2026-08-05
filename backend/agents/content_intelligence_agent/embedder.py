from datetime import datetime
from typing import Optional

import tiktoken
from chromadb import Client, Collection
from chromadb.utils import embedding_functions
from pydantic import BaseModel

from config.settings import get_settings
from observability.logging import get_logger, log_cost

settings = get_settings()
logger = get_logger(__name__)


class EmbedResult(BaseModel):
    """Result of embedding and storage operation."""
    chunks_stored: int
    collection_name: str
    duplicate_detected: bool
    error_message: str


class ContentEmbedder:
    """Embedder for generating and storing embeddings in ChromaDB."""
    
    def __init__(self, tenant_id: str):
        """
        Initialize the embedder for a specific tenant.

        Args:
            tenant_id: Tenant ID for collection isolation
        """
        self.tenant_id = tenant_id
        self.collection_name = f"hospital_{tenant_id}"

        # Connect to ChromaDB
        self.chroma_client = Client(
            host=settings.CHROMADB_HOST,
            port=settings.CHROMADB_PORT,
        )

        # Use ChromaDB built-in embedding function (CPU-only, no GPU needed)
        # This uses all-MiniLM-L6-v2 model (80MB download, runs on CPU)
        self.embedding_function = embedding_functions.DefaultEmbeddingFunction()

        # Get or create collection for this tenant with embedding function
        self.collection = self.chroma_client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self.embedding_function,
            metadata={"tenant_id": tenant_id}
        )

        # Initialize tiktoken encoder
        self.encoding = tiktoken.get_encoding("cl100k_base")

        logger.info(
            f"ContentEmbedder initialized for tenant {tenant_id} with CPU embeddings",
            extra={"tenant_id": tenant_id, "collection_name": self.collection_name},
        )
    
    def embed_and_store(
        self,
        text: str,
        file_id: str,
        file_name: str,
        file_type: str,
        topic_tags: list[str],
        sha256_hash: str,
    ) -> EmbedResult:
        """
        Generate embeddings for text and store in ChromaDB.
        
        Args:
            text: Text to embed
            file_id: File ID
            file_name: File name
            file_type: File type
            topic_tags: Topic tags for the content
            sha256_hash: SHA256 hash of the file
            
        Returns:
            EmbedResult with operation details
        """
        try:
            # Verify collection belongs to this tenant
            if self.collection.name != self.collection_name:
                logger.error(
                    f"Collection name mismatch: expected {self.collection_name}, got {self.collection.name}",
                    extra={"tenant_id": self.tenant_id},
                )
                return EmbedResult(
                    chunks_stored=0,
                    collection_name=self.collection_name,
                    duplicate_detected=False,
                    error_message="Collection name mismatch - tenant isolation violation",
                )
            
            # Check for duplicate by sha256_hash
            existing = self.collection.get(
                where={"sha256_hash": sha256_hash},
                limit=1,
            )
            
            if existing and existing["ids"]:
                logger.info(
                    f"Duplicate content detected for sha256_hash {sha256_hash}",
                    extra={"tenant_id": self.tenant_id, "sha256_hash": sha256_hash},
                )
                return EmbedResult(
                    chunks_stored=0,
                    collection_name=self.collection_name,
                    duplicate_detected=True,
                    error_message="",
                )
            
            # Split text into chunks
            chunks = self._split_text(text)
            total_chunks = len(chunks)

            # Generate IDs and metadata (ChromaDB handles embeddings automatically)
            ids = []
            documents = []
            metadatas = []

            for idx, chunk in enumerate(chunks):
                # Generate ID
                chunk_id = f"{file_id}_chunk_{idx}"
                ids.append(chunk_id)
                documents.append(chunk)

                # Metadata
                metadata = {
                    "tenant_id": self.tenant_id,
                    "file_id": file_id,
                    "file_name": file_name,
                    "file_type": file_type,
                    "upload_date": datetime.utcnow().isoformat(),
                    "topic_tags": topic_tags,
                    "chunk_index": idx,
                    "total_chunks": total_chunks,
                    "sha256_hash": sha256_hash,
                }
                metadatas.append(metadata)

            # Store in ChromaDB (embedding function handles embeddings automatically)
            self.collection.add(
                ids=ids,
                documents=documents,
                metadatas=metadatas,
            )

            # No cost tracking needed for CPU embeddings (free)
            logger.info(
                f"Stored {total_chunks} chunks in ChromaDB using CPU embeddings",
                extra={
                    "tenant_id": self.tenant_id,
                    "file_id": file_id,
                    "chunks_stored": total_chunks,
                },
            )
            
            return EmbedResult(
                chunks_stored=total_chunks,
                collection_name=self.collection_name,
                duplicate_detected=False,
                error_message="",
            )
            
        except Exception as e:
            logger.error(
                f"Error embedding and storing content: {str(e)}",
                extra={"tenant_id": self.tenant_id, "file_id": file_id},
            )
            return EmbedResult(
                chunks_stored=0,
                collection_name=self.collection_name,
                duplicate_detected=False,
                error_message=str(e),
            )
    
    def _split_text(self, text: str, chunk_size: int = 512, overlap: int = 50) -> list[str]:
        """
        Split text into chunks using tiktoken.
        
        Args:
            text: Text to split
            chunk_size: Maximum tokens per chunk
            overlap: Token overlap between chunks
            
        Returns:
            List of text chunks
        """
        # Encode text to tokens
        tokens = self.encoding.encode(text)
        
        chunks = []
        start = 0
        
        while start < len(tokens):
            # Get chunk
            end = min(start + chunk_size, len(tokens))
            chunk_tokens = tokens[start:end]
            chunk_text = self.encoding.decode(chunk_tokens)
            chunks.append(chunk_text)
            
            # Move start with overlap
            start = end - overlap
            
            # Ensure we make progress
            if start >= end:
                start = end
        
        return chunks
    
    def search(
        self,
        query: str,
        n_results: int = 5,
        where: Optional[dict] = None,
    ) -> dict:
        """
        Search for similar content in ChromaDB.

        Args:
            query: Query text
            n_results: Number of results to return
            where: Optional filter for metadata

        Returns:
            Search results from ChromaDB
        """
        try:
            # Verify collection belongs to this tenant
            if self.collection.name != self.collection_name:
                logger.error(
                    f"Collection name mismatch: expected {self.collection_name}, got {self.collection.name}",
                    extra={"tenant_id": self.tenant_id},
                )
                return {}

            # Search in ChromaDB (embedding function handles query embedding automatically)
            results = self.collection.query(
                query_texts=[query],
                n_results=n_results,
                where=where,
            )

            return results

        except Exception as e:
            logger.error(
                f"Error searching ChromaDB: {str(e)}",
                extra={"tenant_id": self.tenant_id},
            )
            return {}
