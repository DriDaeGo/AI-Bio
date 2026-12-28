"""질문을 임베딩해서 Qdrant에서 가까운 청크를 찾는다.

예)
  docker compose run --rm app python search.py "임상 3상 항불안제 효과"
  docker compose run --rm app python search.py "metformin type 2 diabetes" --source pubmed -k 5
"""
import argparse

from qdrant_client.models import FieldCondition, Filter, MatchValue

import common


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--source", choices=list(common.SOURCES), help="소스로 필터")
    args = ap.parse_args()

    qvec = common.embed([args.query])[0]
    flt = None
    if args.source:
        flt = Filter(must=[FieldCondition(key="source", match=MatchValue(value=args.source))])

    client = common.get_client()
    res = client.query_points(
        common.COLLECTION, query=qvec, limit=args.k, query_filter=flt, with_payload=True
    )
    for i, p in enumerate(res.points, start=1):
        pl = p.payload
        snippet = " ".join((pl.get("text") or "").split())[:200]
        print(f"{i}. [{p.score:.3f}] ({pl.get('source')}) {pl.get('title') or pl.get('chunk_id')}")
        print(f"   {pl.get('chunk_id')} | {pl.get('year')} | {pl.get('journal')}")
        print(f"   {snippet}\n")


if __name__ == "__main__":
    main()
