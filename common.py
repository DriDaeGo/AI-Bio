"""공통 설정과 헬퍼 (컨테이너 안에서 실행하는 것을 전제로 한다)."""
import os
import time
import uuid

import requests
from qdrant_client import QdrantClient

TEI_URL = os.environ.get("TEI_URL", "http://localhost:18081")
QDRANT_URL = os.environ.get("QDRANT_URL", "http://localhost:16333")
PROCESSED = os.environ.get("DATA_PROCESSED", "/data/processed")

SOURCES = {
    "pubmed": os.path.join(PROCESSED, "pubmed", "pubmed_chunks.jsonl"),
    "pmc": os.path.join(PROCESSED, "pmc", "pmc_chunks.jsonl"),
    "ctgov": os.path.join(PROCESSED, "ctgov", "ctgov_chunks.jsonl"),
    "openfda": os.path.join(PROCESSED, "openfda", "openfda_label_chunks.dedup.jsonl"),
}

COLLECTION = "bio_chunks"
VECTOR_SIZE = 1024  # bge-m3
# 테스트용: 너무 긴 청크는 앞부분만 임베딩한다(속도/메모리 보호)
EMBED_MAX_CHARS = int(os.environ.get("EMBED_MAX_CHARS", "4000"))

# payload에 저장할 필드(청크에 있는 것만 저장). 긴 필드(authors 등)는 제외.
PAYLOAD_FIELDS = [
    "chunk_id", "source", "doc_id", "title", "journal", "year", "language",
    "pub_types", "mesh", "nct_ids", "doi", "pmc", "section",
    "chunk_index", "chunk_total",
]


def get_client() -> QdrantClient:
    return QdrantClient(url=QDRANT_URL)


def point_id(chunk_id: str) -> str:
    """chunk_id -> 고정 UUID. 같은 청크를 다시 넣으면 덮어쓴다(중복 없음)."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))


def embed(texts: list[str], retries: int = 3) -> list[list[float]]:
    """TEI 서버에 텍스트 리스트를 보내 벡터를 받는다."""
    texts = [t[:EMBED_MAX_CHARS] for t in texts]
    for attempt in range(retries):
        try:
            r = requests.post(
                f"{TEI_URL}/embed",
                json={"inputs": texts, "truncate": True, "normalize": True},
                timeout=120,
            )
            r.raise_for_status()
            return r.json()
        except requests.RequestException:
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))
