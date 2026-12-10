# SKN37-3rd-4Team | 분리배출 RAG 및 폐기물 처리 비용 안내 챗봇

LLM을 연동한 **내·외부 문서 기반 분리배출 질의응답 + 지자체 종량제봉투·납부필증·대형폐기물 수수료 조회** 시스템입니다.

---

## 1. 주요 기능 및 설계 특징
- **환각 방지 RAG 파이프라인**: LangGraph(`parse_query → retrieve_docs → mcp_tools → evidence_guard → generate_answer / fallback_answer`)를 통해 검색 근거(`doc_id`) 기반 인용만 허용하고, 근거 부족·OOD 질의는 안전 폴백으로 차단합니다.
- **내·외부 7종 지식 통합 (`1,403건`)**: 범용 주거·생활 공간 및 시설 규정(`18건` — `공동주택_아파트`, `단독주택_원룸`, `사무실_공유오피스`, `소상공인_매장`, `공통_방문수거` 등), 전국 지자체 배출 규칙(`222건`), 환경부 가이드라인(`66건`), 앱 Q&A(`100건`), 분리배출 표시 마크(`25건`), 특수폐기물 처리기준(`86건`), 분리배출 품목 사전(`886건`)을 ChromaDB(`waste_rules_v2`)에 통합했습니다.
- **정형 가격·수수료 조회 분리 (`price_lookup.py`)**: 종량제봉투(`667원본행 → 607후보행`), 납부필증(`342원본행 → 309후보행`), 대형폐기물 수수료(`23,499원본행 → 22,100후보행`)는 벡터 검색 대신 무결성 검증을 통과한 구조화 CSV에서 정확히 조회하며, 가격 충돌·미확정 지역은 임의 추정 없이 안내합니다.
- **프론트엔드 연동·범용 커스텀 공간 규칙 지원**: CORS, 지역·시설 메타 API(`/api/v1/meta/*`), 전용 가격 API(`/api/v1/price/*`), 멀티턴 세션(`session_id`/`history`), SSE 실시간 스트리밍(`/api/v1/chat/stream`), 사용자 커스텀 공간 규칙(`/api/v1/sessions/{id}/custom-rules`)을 제공합니다.
- **MCP 도구 연동**: 지역·공간별 거점/수거함 정보 및 가격 조회 도구를 MCP 서버(`mcp_server/server.py`)로 제공합니다.

---

## 2. 디렉터리 구조

```text
SKN37-3rd-4Team/
├── configs/                 # settings.py(환경 설정), prompts.yaml(시스템 프롬프트)
├── data/
│   ├── raw/                 # 원천 데이터 (internal, external, price — 절대 수정 금지)
│   ├── processed/           # 전처리 JSON/CSV 및 검증 보고서 (.gitignore 대상)
│   └── eval/                # 검색·Q&A·마크 평가셋
├── docs/
│   ├── 데이터_수집_및_전처리.md
│   ├── 시스템 아키텍쳐.md
│   ├── 테스트_계획_및_결과_보고서.md
│   └── 시연_시나리오_및_데모가이드.md
├── mcp_server/              # MCP 서버 및 지역·시설·가격 조회 도구
├── scripts/                 # 데이터 정제·복구, 검증, Chroma 적재, CLI·레이턴시·평가 스크립트
├── src/
│   ├── api/                 # FastAPI 라우터 (/health, /chat, /chat/stream, /meta/*, /price/*, /sessions/*)
│   ├── graph/               # LangGraph 워크플로우, 상태, 조건부 라우팅, 노드
│   ├── rag/                 # Chroma 검색·지역 매칭·리랭킹·마크 표
│   ├── schemas/             # Pydantic 입출력 계약 및 프론트엔드 API 스키마 (frontend.py 등)
│   └── services/            # 정형 가격 조회, 세션·커스텀 규칙(session_store.py), 메타(ui_metadata.py)
├── tests/                   # pytest 단위·통합 테스트 (80건)
└── ui/                      # 서비스 UI (별도 개발 진행 중)
```

---

## 3. 설치 및 환경 설정

> 권장 런타임: **Python 3.12** (최소 `>=3.11`)

```powershell
# 1) 의존성 설치
pip install -r requirements.txt
# 또는 editable 설치: pip install -e .[dev]

# 2) 환경 변수 설정 (.env 파일은 Git 제외 대상)
copy .env.example .env
# .env 내 OPENAI_API_KEY 값을 본인의 키로 설정
```

---

## 4. 데이터 전처리·검증 및 Chroma DB 구축

`*.sqlite3`와 `data/processed/`는 `.gitignore`로 제외되어 있으므로 최초 실행 전 로컬에서 아래 순서로 DB를 빌드해야 합니다.

```powershell
# 1) RAG용 정제 문서 생성 (data/processed/*.json)
python scripts/build_sigungu_docs.py
python scripts/build_env_guide_docs.py
python scripts/build_qa_docs.py
python scripts/build_mark_docs.py
python scripts/build_special_waste_docs.py
python scripts/build_recycling_dict_docs.py

# 2) Chroma DB(waste_rules_v2, 1,403건) 적재
python scripts/ingest_chroma.py --chroma-dir data/chroma_db_v2 --collection waste_rules_v2 --reset --inputs `
  data/processed/sigungu_waste_rules.json `
  data/processed/env_guide_docs.json `
  data/processed/qa_docs.json `
  data/processed/mark_docs.json `
  data/processed/special_waste_docs.json `
  data/processed/recycling_dict_docs.json

# 3) 종량제봉투·납부필증·대형폐기물 가격 검토본 생성 및 검증
#    종량제봉투는 중복 분류 → 재분류 결과를 먼저 만들어야 검토본을 생성할 수 있음
python scripts/classify_price_duplicates.py
python scripts/reclassify_garbage_bag_duplicates.py
python scripts/build_garbage_bag_price_review.py
python scripts/validate_garbage_bag_price_review.py
python scripts/build_payment_certificate_price_review.py
python scripts/validate_payment_certificate_price_review.py
python scripts/build_large_waste_fee_review.py
python scripts/validate_large_waste_fee_review.py
```

---

## 5. 실행 및 테스트

```powershell
# FastAPI 서버 실행
uvicorn src.main:app --reload

# 대화형 CLI 실행 (서버 기동 후 별도 터미널)
python scripts/chat_cli.py

# 전체 단위·통합 테스트 실행 (80 passed)
python -m pytest tests -v

# 노드별 응답 속도 프로파일링
python scripts/profile_latency.py
```

---

## 6. 상세 산출물 문서
- [데이터 수집 및 전처리 문서](docs/데이터_수집_및_전처리.md)
- [시스템 아키텍처 문서](docs/시스템%20아키텍쳐.md)
- [테스트 계획 및 결과 보고서](docs/테스트_계획_및_결과_보고서.md)
- [시연 시나리오 및 발표 데모 가이드](docs/시연_시나리오_및_데모가이드.md)
