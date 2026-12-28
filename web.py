"""간단한 검색 웹 서버. 실행: uvicorn web:app --host 0.0.0.0 --port 8000"""
import os
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from qdrant_client.models import FieldCondition, Filter, MatchValue

import common

app = FastAPI(title="신약 바이오 검색")
client = common.get_client()
INDEX_HTML = os.path.join(os.path.dirname(__file__), "static", "index.html")


def source_url(source: Optional[str], chunk_id: str, payload: dict) -> Optional[str]:
    """원문 링크. chunk_id 형식에서 ID를 뽑는다(없으면 None)."""
    cid = chunk_id or ""
    if cid.startswith("pmid:"):
        return f"https://pubmed.ncbi.nlm.nih.gov/{cid.split(':')[1]}/"
    if cid.startswith("pmc:"):
        return f"https://pmc.ncbi.nlm.nih.gov/articles/{cid.split(':')[1]}/"
    if cid.startswith("NCT"):
        return f"https://clinicaltrials.gov/study/{cid.split(':')[0]}"
    return None


@app.get("/")
def index():
    return FileResponse(INDEX_HTML)


@app.get("/api/search")
def search(
    q: str = Query(..., min_length=1, max_length=500),
    k: int = Query(10, ge=1, le=50),
    source: Optional[str] = None,
):
    if source and source not in common.SOURCES:
        raise HTTPException(400, "알 수 없는 source")
    try:
        qvec = common.embed([q])[0]
    except Exception as e:  # TEI 다운 등
        raise HTTPException(503, f"임베딩 서버 오류: {e}")

    flt = None
    if source:
        flt = Filter(must=[FieldCondition(key="source", match=MatchValue(value=source))])

    res = client.query_points(
        common.COLLECTION, query=qvec, limit=k, query_filter=flt, with_payload=True
    )
    items = []
    for p in res.points:
        pl = p.payload or {}
        items.append(
            {
                "score": round(p.score, 4),
                "source": pl.get("source"),
                "chunk_id": pl.get("chunk_id"),
                "title": pl.get("title"),
                "year": pl.get("year"),
                "journal": pl.get("journal"),
                "section": pl.get("section"),
                "text": (pl.get("text") or "")[:1500],
                "url": source_url(pl.get("source"), pl.get("chunk_id"), pl),
            }
        )
    return {"query": q, "count": len(items), "results": items}


@app.get("/api/stats")
def stats():
    return {"collection": common.COLLECTION, "points": client.count(common.COLLECTION).count}
