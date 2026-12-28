"""소스별 청크 샘플을 임베딩(TEI)해서 Qdrant에 적재한다.

예)
  docker compose run --rm app python ingest.py --per-source 2000
  docker compose run --rm app python ingest.py --sources pubmed ctgov --per-source 500
"""
import argparse
import json
from itertools import islice

from qdrant_client.models import Distance, PayloadSchemaType, PointStruct, VectorParams

import common


def read_chunks(source: str, path: str, limit: int):
    """JSONL을 한 줄씩 스트리밍으로 읽는다(파일 전체를 메모리에 올리지 않음)."""
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(islice(f, limit), start=1):
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if not rec.get("text"):
                continue
            rec.setdefault("chunk_id", f"{source}:{lineno}")
            rec.setdefault("source", source)
            yield rec


def embed_input(rec: dict) -> str:
    """header(제목 | 저널, 연도)를 본문 앞에 붙여서 임베딩한다."""
    return f"{rec.get('header') or ''}\n{rec['text']}".strip()


def to_point(rec: dict, vector: list[float]) -> PointStruct:
    payload = {k: rec[k] for k in common.PAYLOAD_FIELDS if k in rec}
    payload["text"] = rec["text"]
    return PointStruct(id=common.point_id(rec["chunk_id"]), vector=vector, payload=payload)


def ensure_collection(client):
    if client.collection_exists(common.COLLECTION):
        return
    client.create_collection(
        common.COLLECTION,
        vectors_config=VectorParams(size=common.VECTOR_SIZE, distance=Distance.COSINE),
    )
    # 필터 검색용 인덱스
    client.create_payload_index(common.COLLECTION, "source", PayloadSchemaType.KEYWORD)
    client.create_payload_index(common.COLLECTION, "language", PayloadSchemaType.KEYWORD)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources", nargs="+", default=list(common.SOURCES), choices=list(common.SOURCES))
    ap.add_argument("--per-source", type=int, default=2000, help="소스당 앞에서부터 읽을 청크 수")
    ap.add_argument("--batch-size", type=int, default=32, help="TEI 클라이언트 배치(최대 64)")
    ap.add_argument("--recreate", action="store_true", help="컬렉션을 지우고 새로 만든다")
    args = ap.parse_args()

    client = common.get_client()
    if args.recreate and client.collection_exists(common.COLLECTION):
        client.delete_collection(common.COLLECTION)
    ensure_collection(client)

    total = 0
    for source in args.sources:
        path = common.SOURCES[source]
        print(f"[{source}] {path}")
        batch, count = [], 0

        def flush():
            nonlocal batch, count
            if not batch:
                return
            vecs = common.embed([embed_input(r) for r in batch])
            client.upsert(common.COLLECTION, [to_point(r, v) for r, v in zip(batch, vecs)])
            count += len(batch)
            print(f"  {count}건 적재", end="\r", flush=True)
            batch = []

        for rec in read_chunks(source, path, args.per_source):
            batch.append(rec)
            if len(batch) >= args.batch_size:
                flush()
        flush()
        print(f"  {source}: {count}건 완료      ")
        total += count

    print(f"끝. 이번 실행 {total}건, 컬렉션 총 {client.count(common.COLLECTION).count}건")


if __name__ == "__main__":
    main()
