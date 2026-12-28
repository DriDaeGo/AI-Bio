# AI-Bio — 생의학 청크 벡터 검색 (테스트 파이프라인)

서버에 준비된 생의학 문서 청크(JSONL)를 임베딩해 벡터DB에 적재하고, 웹 페이지에서 의미 검색을 해 보는 테스트용 프로젝트다.

- 목표: **가볍게 적재해서 검색까지 동작하는지 확인** (소스당 샘플 적재)
- 다음 목표: 검색 품질 평가(정답 질문 세트, Recall@k/MRR) 대시보드

## 구성

```
[청크 JSONL] --ingest.py--> [TEI: bge-m3, GPU] --벡터--> [Qdrant] <--검색-- [FastAPI web.py] <-- 브라우저
```

| 구성 요소 | 사용 기술 |
|---|---|
| 임베딩 모델 | `BAAI/bge-m3` (1024차원, 한국어·영어 교차 검색) |
| 임베딩 서빙 | [Text Embeddings Inference](https://github.com/huggingface/text-embeddings-inference) (Docker, GPU 1장 지정) |
| 벡터DB | [Qdrant](https://qdrant.tech/) (Docker, 코사인 거리) |
| 앱 | Python 3.11, FastAPI, qdrant-client |
| 실행 | Docker Compose |

## 폴더 구조

```
docker-compose.yml   tei · qdrant · web · app 서비스 정의
Dockerfile           app/web 이미지 (Python + 패키지)
requirements.txt
.env.example         GPU 번호, 포트, 데이터 경로 (복사해서 .env 로 사용)
common.py            설정, TEI 호출, chunk_id → 고정 UUID
ingest.py            JSONL → 임베딩 → Qdrant 적재
search.py            CLI 검색
web.py               FastAPI (/, /api/search, /api/stats)
static/index.html    검색 페이지
```

## 입력 데이터

서버의 청크 파일을 **읽기 전용**으로 마운트해 사용한다. 데이터 자체는 이 저장소에 없다.

| 소스 | 파일 (`$BIO_DATA_ROOT/processed/` 아래) |
|---|---|
| pubmed | `pubmed/pubmed_chunks.jsonl` |
| pmc | `pmc/pmc_chunks.jsonl` |
| ctgov | `ctgov/ctgov_chunks.jsonl` |
| openfda | `openfda/openfda_label_chunks.dedup.jsonl` |

- 한 줄 = 청크 하나. 주요 필드: `chunk_id`, `header`(`[제목 | 저널, 연도]`), `text`, 메타데이터.
- 임베딩 입력은 `header + "\n" + text` (길면 앞 4,000자, `EMBED_MAX_CHARS`로 조절).
- `chunk_id`를 고정 UUID로 바꿔 point ID로 쓰므로 **다시 적재해도 중복 없이 덮어쓴다.**

## 실행 (GPU 서버)

필요한 것: Docker + Docker Compose, NVIDIA GPU(드라이버/컨테이너 툴킷), 서버에서 허깅페이스 접근.

```bash
git clone <저장소 URL> && cd <폴더>
cp .env.example .env

# 공용 서버: 비어 있는 GPU 번호를 확인해 .env 의 GPU_ID 를 맞춘다
nvidia-smi

# 임베딩 서버 + Qdrant + 웹 (첫 실행은 이미지/모델 다운로드로 몇 분 소요)
docker compose up -d --build
docker compose logs -f tei        # "Ready" 가 나오면 Ctrl+C

# 샘플 적재: 소스당 앞에서 2,000건
docker compose run --rm app python ingest.py --per-source 2000

# CLI 검색
docker compose run --rm app python search.py "임상 3상 항불안제 효과"
docker compose run --rm app python search.py "metformin type 2 diabetes" --source pubmed -k 5
```

### 웹 검색 페이지

웹은 서버의 `127.0.0.1:${WEB_PORT}`(기본 18000)에만 열려 있다(로그인이 없어 외부 노출 금지). SSH 터널로 접속한다.

```bash
ssh -L 18000:localhost:18000 <계정>@<서버주소>
# 브라우저: http://localhost:18000
```

### 멈추기 / 다시 켜기

```bash
docker compose stop     # 정지 (GPU 메모리 반납, 데이터 유지)
docker compose start    # 재개
docker compose down     # 컨테이너 삭제 (qdrant_storage/ 데이터는 유지)
```

벡터는 `qdrant_storage/`, 모델 캐시는 `hf_cache/`에 저장되며 git에는 올라가지 않는다.

## 설정 (`.env`)

| 변수 | 기본값 | 설명 |
|---|---|---|
| `GPU_ID` | `3` | TEI가 사용할 GPU 번호. 띄우기 전에 `nvidia-smi`로 비어 있는지 확인 |
| `TEI_PORT` / `QDRANT_PORT` / `WEB_PORT` | `18081` / `16333` / `18000` | 호스트 포트(127.0.0.1에만 바인딩). 공용 서버라 겹치면 변경 |
| `BIO_DATA_ROOT` | `/hdd_2/bio-data` | `processed/` 가 있는 데이터 루트 |
| `TEI_IMAGE` | `...:89-1.8` | L40S(Ada) 용 TEI 이미지. 태그가 없으면 공식 문서에서 확인해 교체 |

## 브랜치 전략

| 브랜치 | 용도 |
|---|---|
| `main` | **최종(안정) 버전.** 공유·배포의 기준. 동작을 확인한 변경만 병합 |
| `dev` | **개발 기본 브랜치.** 모든 개발은 여기서 하거나 여기서 분기 |

```
기능 개발:  dev 에서 feature/<이름> 분기 → 작업 → dev 로 PR/병합
릴리스:     dev 가 안정적이면 main 으로 병합(PR) → main 이 최신 최종본
```

- `main`에는 직접 커밋하지 않는다. `dev`에서 검증한 뒤 병합한다.
- 커밋 메시지는 무엇을 왜 바꿨는지 한 줄로 쓴다.
- 서버에는 `main`을 받아 실행하는 것을 원칙으로 한다. 서버를 git 원격(`server`)으로 쓰는 경우 `git push server main`으로 반영한다.

## 알려진 한계

- 현재는 소스당 **앞부분 N건 샘플**만 적재한다(파일 편중 가능). 전체 적재(약 1,300만 청크)는 용량·시간 때문에 별도 계획이 필요하다.
- 본문에 HTML 태그가 섞인 청크가 있다(원본 데이터). 임베딩 전 제거를 검토 중.
- PMC 표(Table) 청크가 일반 질문에서 잡음으로 섞일 수 있다.
- 약물명·NCT 번호 같은 정확한 키워드 검색은 의미 검색만으로는 약하다(하이브리드 검색 예정).
- 웹 페이지에 인증이 없다. 반드시 SSH 터널로만 접근한다.

## 주의 (공용 서버)

- GPU는 여러 사람이 공유한다. 쓰지 않을 때는 `docker compose stop`으로 반납한다.
- 포트는 `127.0.0.1`에만 연다. 계정, IP, 비밀번호, `.env`는 저장소에 올리지 않는다.
