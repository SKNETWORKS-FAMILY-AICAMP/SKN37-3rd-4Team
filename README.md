# SKN37-3-4팀 | 분리배출 RAG 기반 폐기물 처리 안내 챗봇

공공데이터와 공식 문서를 통합해 **품목별 분리배출 방법, 지자체·시설별 배출 규칙, 폐기물 처리 비용**을 안내하는 RAG 기반 질의응답 시스템입니다.

사용자 질문은 LangGraph 워크플로우로 처리하며, 분리배출 규칙은 ChromaDB에서 근거 문서를 검색합니다. 가격처럼 정확성이 중요한 정보는 검증된 구조화 CSV에서 직접 조회합니다.

> **프로젝트 핵심 데이터:** RAG 문서 1,403건 · 가격 데이터 원본 24,508행 · 검증 후 서비스 후보 23,016행

---

## 목차

1. [팀원 소개 및 역할](#1-팀원-소개-및-역할)
2. [프로젝트 배경 및 목표](#2-프로젝트-배경-및-목표)
3. [주요 기능](#3-주요-기능)
4. [시연 시나리오](#4-시연-시나리오)
5. [시스템 아키텍처](#5-시스템-아키텍처)
6. [데이터 수집 및 전처리](#6-데이터-수집-및-전처리)
7. [기술 스택 및 디렉터리 구조](#7-기술-스택-및-디렉터리-구조)
8. [설치 및 환경 설정](#8-설치-및-환경-설정)
9. [데이터 전처리 및 DB 구축](#9-데이터-전처리-및-db-구축)
10. [서버 실행 및 API](#10-서버-실행-및-api)
11. [테스트 결과 및 개선방향](#11-테스트-결과-및-개선방향)
12. [프로젝트 회고 및 상세 문서](#12-프로젝트-회고-및-상세-문서)

---

## 1. 팀원 소개 및 역할

| 이름 | 구분 | 담당 역할 |
|---|---|---|
| **이재현** | 팀장 | 아키텍처·FastAPI 백엔드 API 설계, MCP 응답 최적화, GitHub 관리 |
| **이승훈** | 팀원 | 데이터 수집·전처리, 리드미 작성 |
| **국경민** | 팀원 | UI 담당 (Streamlit 모바일형 시안) |
| **강유나** | 팀원 | 분리배출 마크·Q&A 사례집 데이터 수집·전처리·적재, 마크 재질 되묻기 구현 |
| **김성환** | 팀원 | UI 담당 및 백엔드·프론트엔드 연결 |

---

## 2. 프로젝트 배경 및 목표

분리배출 기준은 폐기물의 종류와 재질뿐 아니라 거주 지역, 시설 유형, 배출 조건에 따라 달라집니다. 사용자는 환경부 가이드라인, 지자체 안내, 품목별 자료를 각각 찾아야 하고 종량제봉투 가격과 대형폐기물 수수료도 별도로 확인해야 합니다.

본 프로젝트는 여러 출처에 흩어진 정보를 통합해 한 곳에서 질문할 수 있도록 **데이터 수집·전처리, RAG 질의응답, 구조화 가격 조회**를 결합했습니다.

**개발 목표**
- 전국 공통 분리배출 기준과 지자체·시설별 규칙 통합
- 검색 문서의 `doc_id`를 활용한 근거 중심 답변
- 가격·수수료의 구조화 데이터 직접 조회
- 조건이 모호한 질문에 대한 추가 정보 요청
- 사용자 공간 규칙의 세션별 반영

---

## 3. 주요 기능

| 기능 | 설명 |
|---|---|
| RAG 기반 질의응답 | 자연어 질문에서 품목·재질·조건을 파악하고 ChromaDB에서 관련 근거 검색 |
| 지자체별 배출 안내 | 시·군·구별 배출 방법, 요일, 시간, 미수거일 및 배출장소 안내 |
| 시설별 규칙·수거 거점 | 공동주택·단독주택·사무실·매장 등 공간 규칙과 수거함 정보 결합 |
| 가격·수수료 조회 | 종량제봉투·납부필증·대형폐기물 가격을 구조화 CSV에서 직접 조회 |
| 재질 마크 되묻기 | `OTHER` 등 여러 분류에 쓰이는 재질 코드는 분류를 먼저 확인 |
| 멀티턴·커스텀 규칙 | 세션별 대화 맥락과 사용자 공간 규칙 등록·조회·갱신·삭제 |
| 안전 응답 | 근거 부족, 가격 충돌, 모호한 조건, 도메인 외(OOD) 질문에 임의 답변 방지 |

가격 데이터는 총 24,508개 원본 행 중 검토를 거친 23,016개 후보 행을 서비스 조회 대상으로 사용합니다.

**구현 상태:** FastAPI 백엔드(`/api/v1/*`), 대화형 CLI(`scripts/chat_cli.py`), Streamlit 기반 모바일형 웹 UI(`ui/app.py`, `Re:Cycle All`)가 모두 구현·연동되어 있습니다.

---

## 4. 시연 시나리오

### 시연 영상

https://github.com/user-attachments/assets/e34408eb-3b40-4adb-9102-bf6ef2555e07



아래 예시는 `docs/시연_시나리오_및_데모가이드.md`에 기록된 시나리오입니다.

| 질문 예시 | 기대 동작 |
|---|---|
| `창문 뽁뽁이 어떻게 버려?` | 은박 여부, PE/PVC 재질, 포장용 여부 등 조건 확인 |
| `OTHER 표시는 뭐야?` | 플라스틱 OTHER 용기인지 비닐류 OTHER 포장지인지 되묻기 |
| `전남광주통합특별시 동구 음식물쓰레기 배출 요일이랑 시간 알려줘` | 지역별 배출 요일·시간 및 미수거일 안내 |
| `서울특별시 강남구 가정용 규격봉투 소각용 생활쓰레기 20리터 가격 얼마야?` | 문서에 기록된 시연 결과 490원 및 기준일·담당부서 안내 |
| `오늘 강남역 맛집 추천해줘` | 폐기물 안내 범위 밖 질문으로 판단해 폴백 응답 |

※ 가격·배출 시간은 프로젝트 데이터 및 시연 문서에 기록된 기준 결과이며, 최신 지자체 고시를 실시간으로 보장하는 정보는 아닙니다.

---

## 5. 시스템 아키텍처

**LLM을 연동한 내·외부 문서 기반 분리배출 질의응답 시스템 아키텍처**

본 문서는 분리수거 품목별 배출 기준, 지자체·시설 특화 규정, 환각 방지 가드레일 및 구조화 가격 조회를 결합한 **내·외부 문서 기반 RAG 질의응답 시스템**의 전체 아키텍처, 기술 스택(확정 버전), 구성 요소를 정리한 문서입니다.

---

### 5.1 시스템 개요 및 설계 목표

* **목적:** 사용자의 자연어 분리배출·폐기물 처리 비용 질의에 대해 내부 시설 규정(`FAC-*`), 시·군·구 지자체 규정(`SIGUNGU_*`), 환경부 가이드라인(`ENV_PDF_*`), Q&A 사례(`QA_*`), 분리배출 마크(`MARK_*`), 특수폐기물(`SPECIAL_*`), 품목 사전(`DICT_*`) 및 정제된 가격 CSV(`PRICE_GB_*`, `PRICE_PC_*`)를 바탕으로 정확하고 검증된 답변과 출처를 제공합니다.
* **핵심 설계 원칙 및 전략:**
  1. **환각 방지 및 출처 기반 응답:** 검색된 문서(`doc_id`) 기반 화이트리스트 인용을 강제하고, 근거가 부족하거나 도메인 외(OOD) 질의인 경우 추측 대신 명시적 폴백(`is_fallback=True`, `citations=[]`)을 반환합니다.
  2. **비정형 RAG와 정형 가격 조회의 이원화:** 배출 요령은 벡터 DB(`ChromaDB`)로 의미 검색하고, 종량제봉투·납부필증 가격은 1원 단위 정확성과 충돌 제외 규칙을 지키기 위해 벡터 검색이 아닌 구조화 CSV 직접 조회(`src/services/price_lookup.py`)로 분기합니다.
  3. **지역·시설 컨텍스트 결합:** `region`과 `facility`를 반영해 일반 품목 규칙 위에 지자체 요일·시간·미수거일 및 시설별 수거함 안내를 결합합니다.
  4. **레이턴시·안정성 균형:** OOD 선차단, 고신뢰 유사도 빠른 통과(`evidence_guard`), 예외 입력(`422`)·내부 오류(`500`) 차단 및 `.env` 기반 키 격리를 유지합니다.

---

### 5.2 전체 시스템 아키텍처 다이어그램

#### 5.2.1 엔드투엔드 시스템 구성도

```mermaid
%%{init: {'themeVariables': {'fontSize': '16px'}, 'flowchart': {'nodeSpacing': 30, 'rankSpacing': 42}}}%%
flowchart TB
    subgraph Client["1. 클라이언트 계층"]
        direction LR
        UI["Streamlit 웹 UI\n(ui/app.py)"]
        CLI["대화형 CLI\n(scripts/chat_cli.py)"]
        HTTP["HTTP / Swagger\n(curl / TestClient)"]
    end

    subgraph API["2. FastAPI 서비스 계층"]
        direction LR
        APP["FastAPI 앱\n(src/main.py)"]
        ROUTES["라우터 & 스키마 검증\n(routes.py · schemas/)"]
    end

    subgraph Workflow["3. LangGraph 실행 엔진 (src/graph/)"]
        direction TB
        ENTRY{"route_entry_intent\n가격 · 되묻기 · 일반 분기"}
        PRICE["price_lookup\n종량제·필증·대형폐기물 조회"]
        CLARIFY["ask_clarify\n모호 재질코드 즉시 되묻기"]
        PQ["1. parse_query\n품목·지역·시설 파싱"]
        RD["2. retrieve_docs\n내·외부 규정 검색"]
        MCPN["3. mcp_tools\n지역/시설 규정 조회"]
        GUARD["4. evidence_guard\nOOD 차단 & 근거 검증"]
        GEN["5. generate_answer\nFinalAnswer 생성"]
        FB["6. fallback_answer\n안전 폴백 응답"]

        ENTRY -->|"가격 전용"| PRICE
        ENTRY -->|"모호 마크"| CLARIFY
        ENTRY -->|"일반 · 복합"| PQ --> RD
        RD -->|"지역·시설 지정"| MCPN --> GUARD
        RD -->|"전국 · 공통"| GUARD
        GUARD -->|"근거 충분"| GEN
        GUARD -->|"재시도"| RD
        GUARD -->|"OOD · 초과"| FB
    end

    subgraph Data["4. 데이터 및 외부 연동 계층"]
        direction LR
        PRICECSV[("검증 가격 CSV\n23,016행")]
        CHROMA[("ChromaDB\nwaste_rules_v2 (1,403건)")]
        MCPSRV["MCP 서버\n(인프로세스 / stdio)"]
        OPENAI["OpenAI API\nGPT-6 Luna · 임베딩"]
    end

    UI --> ROUTES
    CLI --> ROUTES
    HTTP --> ROUTES
    APP --> ROUTES
    ROUTES --> ENTRY

    PRICE <-->|"조건·용량 매칭"| PRICECSV
    CLARIFY -.->|"마크 표 캐시"| CHROMA
    RD <-->|"유사도 검색"| CHROMA
    MCPN <-->|"거점·규칙"| MCPSRV
    MCPSRV -.->|"가격 래퍼"| PRICECSV
    GEN -.->|"복합 가격"| PRICECSV

    PQ -.->|"파싱"| OPENAI
    RD -.->|"임베딩"| OPENAI
    GUARD -.->|"판정"| OPENAI
    GEN -.->|"생성"| OPENAI
```

#### 5.2.2 LangGraph 상태 전이 및 가드 흐름

```mermaid
%%{init: {'themeVariables': {'fontSize': '16px'}}}%%
stateDiagram-v2
    [*] --> route_entry_intent : 초기 입력
    route_entry_intent --> price_lookup : 가격 전용 질의
    route_entry_intent --> ask_clarify : 모호 재질코드
    route_entry_intent --> parse_query : 일반·복합 질의

    price_lookup --> [*] : 확정 가격 / 추가 요청
    ask_clarify --> [*] : 분류 재질문

    parse_query --> retrieve_docs : 검색 쿼리 생성
    retrieve_docs --> mcp_tools : 지역·시설 지정
    retrieve_docs --> evidence_guard : 전국·공통
    mcp_tools --> evidence_guard : 거점·규칙 반영

    state evidence_guard {
        [*] --> OODCheck : OOD 키워드 검사
        OODCheck --> GuardResult : OOD 감지(부족)
        OODCheck --> ScoreCheck : 유사도 점수 비교
        ScoreCheck --> GuardResult : 고신뢰(즉시 통과)
        ScoreCheck --> LLMGuard : 중간 유사도
        LLMGuard --> GuardResult : LLM 근거 판정
    }

    GuardResult --> generate_answer : 근거 충분
    GuardResult --> retrieve_docs : 재시도 가능
    GuardResult --> fallback_answer : OOD / 한도 초과

    generate_answer --> [*] : 근거 답변
    fallback_answer --> [*] : 안전 폴백
```

---

### 5.3 기술 스택 및 개발 환경 버전

[pyproject.toml](pyproject.toml) (`requires-python >= 3.11`) 및 [requirements.txt](requirements.txt) 기준, 실제 개발·검증 환경에서 사용한 런타임 및 라이브러리 확정 버전은 아래와 같습니다.

| 구분 | 기술 / 라이브러리 | 확정 버전 (검증 환경) | 역할 |
|---|---|---|---|
| **언어** | Python | `3.12.14` | 전체 백엔드·전처리·평가 스크립트 실행 |
| **웹 API / 서버** | `fastapi` / `uvicorn` | `0.165.2` / `0.52.4` | REST API(`GET /health`, `POST /chat`) 서빙 |
| **데이터 검증 / 설정** | `pydantic` / `pydantic-settings` | `2.14.3` / `2.16.3` | 입출력 계약 스키마 및 `.env` 환경변수 로드 |
| **오케스트레이션** | `langgraph` / `langchain-core` | `1.2.21` / `1.8.0` | 상태 그래프 라우팅·재검색·가드 워크플로우 |
| **LLM / 임베딩** | `openai` | `3.59.0` | `gpt-6-luna` (`reasoning_effort="none"`) 생성·파싱·가드 및 `text-embedding-3-small` 비동기 배치 임베딩 |
| **벡터 DB** | `chromadb` | `1.5.9` | 코사인 유사도 기반 벡터 저장 및 메타데이터 조회 |
| **외부 도구 연동** | `mcp` | `2.3.0` | 지역·시설 규정 및 가격 조회 MCP 서버(`stdio`) |
| **전처리 / 파싱** | `pymupdf` / `pypdf` / `pandas` | `2.1` / `6.21.4` / `2.3.3` | PDF 텍스트·좌표 추출 및 CSV 데이터 정제 |
| **설정 / 유틸** | `pyyaml` / `python-dotenv` | `6.0.3` / `1.2.4` | 프롬프트 YAML 관리 및 `.env` 시크릿 로드 |
| **테스트** | `pytest` / `pytest-asyncio` / `httpx` | `9.2.0` / `1.5.0` / `0.28.1` | 단위·통합·비동기 API 테스트 |

---

### 5.4 계층별 상세 구성 요소

#### 5.4.1 클라이언트 및 UI 계층 (`ui/`, `scripts/chat_cli.py`)
* **Streamlit 웹 UI (`ui/app.py`):** 모바일형 화면(`Re:Cycle All`)으로 구성되며, `ui/backend_adapter.py`와 `ui/data_loader.py`를 통해 LangGraph 워크플로우 및 구조화 데이터와 연동합니다.
  * **홈 · 일정 (`home.py`, `location.py`):** 시·도 / 시·군·구 / 읍·면·동 선택 팝오버 및 오늘 날짜·시간대 기준 실시간 배출 일정 카드 제공
  * **AI 상담 (`chatbot.py`):** 멀티턴 대화 문맥 유지, `POST /api/v1/chat/stream` 기반 실시간 진행 단계(SSE) 표시 및 근거 출처 접기 패널 제공
  * **상세검색 (`item_search.py`, `recycle_marks.py`, `faq.py`):** 정제 품목 사전 886건, 분리배출 마크 25종 카드, 환경부 FAQ·Q&A 100선 검색 지원
  * **성능 대시보드 (`dashboard.py`):** 평가셋 통과 현황, 경로별 예시 응답 속도 및 현재 세션 실행 통계 표시
* **대화형 CLI (`scripts/chat_cli.py`):** 터미널 환경에서 `/status`, `/region`, `/facility`, `/exit` 명령으로 질의·지역·생활공간 설정 테스트를 지원합니다.

#### 5.4.2 FastAPI 및 세션 API 계층 (`src/main.py`, `src/api/routes.py`, `src/services/session_store.py`, `src/services/ui_metadata.py`)
* **`GET /api/v1/health`:** 서버 기동 및 가용성 확인용 `{"status": "ok"}` 반환
* **`POST /api/v1/chat` & `POST /api/v1/chat/stream`:** `ChatRequest`를 받아 워크플로우를 실행하고 `FinalAnswer` 또는 SSE 진행 이벤트(`status` → `answer` → `done`) 스트리밍 반환
  * 공백 문자열 등 유효하지 않은 `query`는 `422 Unprocessable Entity`로 차단하고, 내부 오류 시 스택을 노출하지 않는 정해진 한국어 메시지로 응답
  * `CORSMiddleware`, `lifespan` 프리워밍(`warmup_resources()`), `WeakKeyDictionary` 기반 실행 루프별 `AsyncOpenAI` 클라이언트 캐싱 적용
* **UI 메타 · 직접 가격 · 세션 관리 API:**
  * `GET /api/v1/meta/{regions,facilities,options}`: UI 드롭다운용 지역·생활공간·옵션 목록 제공
  * `GET /api/v1/price/filters` & `POST /api/v1/price/lookup`: LLM을 거치지 않는 구조화 가격 직접 조회 API
  * `GET/DELETE /api/v1/sessions/{session_id}` 및 `POST/PUT/GET/DELETE /api/v1/sessions/{session_id}/custom-rules`: 세션별 대화 히스토리 및 백엔드 확장용 규칙 API 관리

#### 5.4.3 LangGraph 워크플로우 · 마크 되묻기 계층 (`src/graph/`, `src/rag/mark_table.py`)
* **상태 그래프 오케스트레이션 (`workflow.py`, `edges.py`):** `build_workflow()`가 8개 노드를 연결하고 3개 조건부 분기로 실행 흐름을 제어합니다.
  * **`route_entry_intent`:** ① 가격 전용 질의(`price_lookup`) ② 재질 코드만 있고 품목·분류가 없는 모호 마크 질의(`ask_clarify`) ③ 일반·복합 질의(`parse_query`)로 진입 분기
  * **`route_after_retrieve`:** 파싱 결과에 구체적 `region` 또는 `facility`가 있으면 `mcp_tools`를 실행하고, 전국·공통 질의는 MCP를 생략해 `evidence_guard`로 직행
  * **`route_after_guard`:** OOD 키워드 감지 시 재검색 없이 즉시 `fallback_answer`로 보내고, 근거 부족 시 `refined_query`로 1회(`MAX_RETRIES=1`) 재검색 후에도 부족하면 폴백 반환
* **마크 되묻기 분리 (`mark_table.py`, `clarify_node.py`):**
  * `get_mark_table()`이 `waste_rules_v2`의 `external_mark` 메타데이터에서 재질별 분류표를 `lru_cache`로 1회 캐싱하며, `NON_MATERIAL_LABELS = {"종량제 배출"}` 등 비재질 라벨은 제외합니다.
  * `parse_query` 이전에 규칙 기반으로 판정하므로 LLM 호출 없이 즉시 `disposal_category="추가 정보 필요"`로 되묻습니다.

#### 5.4.4 벡터 DB · MCP · 가격 조회 계층 (`src/rag/`, `src/mcp_client/`, `mcp_server/`, `src/services/price_lookup.py`)
* **RAG 검색 및 성능 최적화 (`vector_store.py`, `retriever.py`, `retrieve_node.py`, `guard_node.py`):**
  * **배치 임베딩 & 이중 검색 병합:** 재작성 `search_query`와 원문 `user_query`가 다를 때 `aembed_query_texts`로 일괄 임베딩 후 동시 검색해 `doc_id` 최고 점수 기준으로 병합하고, `PP`/`PS`/`OTHER` 등 재질 코드 질의에는 Chroma `material` 메타 필터를 적용합니다.
  * **캐싱 & 빠른 가드 통과:** `(모델, 질의)` 기준 최대 256건 임베딩 캐시를 유지하고, 최고 유사도가 `fast_guard_pass_score`(0.60) 이상이면 LLM 판정 없이 통과, `min_relevance_score`(0.20) 미만이면 즉시 부족 처리합니다.
* **MCP 도구 연동 (`src/mcp_client/client.py`, `mcp_server/server.py`):**
  * `_collect_mcp_outputs()`가 `get_local_disposal_rule`(지자체 요일·시간) 및 `get_collection_point_info`(생활공간 거점)를 호출합니다.
  * 기본은 프로세스 생성 비용이 없는 **인프로세스 호출(`mcp_use_inprocess=True`)**을 사용하며 `stdio` 모드 전환도 지원합니다.
* **정형 가격 조회 (`price_lookup.py`, `price_node.py`):**
  * 종량제(607행)·납부필증(309행)·대형폐기물(22,100행) 3종 서비스 후보 CSV를 직접 조회하며, 범위 규격(`3인용 소파` → `3~4인용`, `2인용 이상`)·붙여쓰기·동의어 매칭을 지원합니다.
  * 가격 충돌 그룹, 용량 미확정 그룹, 데이터셋 미등록 시·군·구는 자동 확정이나 타 지역 오추천을 차단합니다.

#### 5.4.5 스키마 · 저장소 및 보안 관리 (`src/schemas/`, `configs/settings.py`, `.env.example`, `.gitignore`)
* **계약 스키마 (`src/schemas/`):** `query.py`(`ChatRequest`, `ChatTurn`, `ParsedQuery`), `frontend.py`(UI 메타·가격·세션 응답), `retrieval.py`(`RetrievedChunk`, `EvidenceCheckResult`), `response.py`(`FinalAnswer`, `Citation`)로 계층 간 입출력을 엄격히 검증합니다.
* **활성 RAG 컬렉션 (`waste_rules_v2`):** `./data/chroma_db_v2`에 내·외부 7종 지식 **총 1,403건**(`external_local_rule` 222, `external_guide` 66, `internal` 18, `external_qa` 100, `external_mark` 25, `external_special_waste` 86, `external_recycling_dict` 886)을 적재합니다.
* **시크릿 & 저장소 보안:** `.env`의 `OPENAI_API_KEY`는 `pydantic-settings`로 분리 로드하며 `_resolve_openai_api_key()`로 미설정·예시 키 호출을 사전 차단합니다. `.gitignore`로 `.env`, `*.sqlite3`, `data/processed/`, `data/chroma_db*` 커밋을 차단합니다.

---

### 5.5 검증 및 성능 현황 요약 (세부 내용은 `docs/테스트_계획_및_결과_보고서.md` 참조)

| 검증 항목 | 대상 / 명령 | 최신 결과 | 비고 |
|---|---|---|---|
| **RAG 벡터 DB 구성** | `waste_rules_v2` | **1,403건 적재 완료** | 내·외부 7종 문서 통합 (`internal` 범용 공간 6건 추가) |
| **단위·통합 테스트** | `pytest tests -v` | **100/100 통과 (100%)** | API(6), 프론트엔드·커스텀규칙(7), 스키마(4), 시군구(3), 가격(10), 외부사전·특수폐기물(4), RAG·라우팅·재질필터(8), 대형폐기물(5), MCP·속도(6), 마크 되묻기(27), 그래프 구조(2), UI 통합·SSE(18) |
| **핵심 평가 스위트** | `python scripts/run_eval.py` (`eval_cases` / `qa_mark_eval_cases`) | **15/15 및 27/27 통과 (100%)** | `EVAL-01~EVAL-15` + `QA-EVAL-01~20` + `MARK-EVAL-01~06` + `CLARIFY-EVAL-01` 전부 통과 |
| **가격 데이터 무결성** | `validate_*_review.py` | **종량제 9/9, 납부필증 8/8, 대형폐기물 8/8 PASS** | 원본 24,508행 무변경 보존, 충돌 제외 검증 |
| **경로별 실측 레이턴시** | `gpt-6-luna`(`reasoning_effort="none"`) + 인프로세스 MCP + 프리워밍 | **가격·마크 되묻기 0.009\~0.043s / 일반 RAG 3.10\~3.39s / 콜드 OOD 5.60s** | UI(`ui/backend_adapter.py`) 실측 기준, `warmup_resources()`·배치 임베딩 적용 |
| **실전 E2E 및 4대 이슈** | 13시나리오 + 4대 목표 이슈 + 범용 공간·커스텀 규칙 검증 | **도출 이슈 해소 확인** | 복합품목·`자료 검토 필요`·업소구분·복합가격·재질필터(`OTHER`)·겹치는품목(`창문 뽁뽁이`) 되묻기·커스텀 공간 규칙 반영 |


## 6. 데이터 수집 및 전처리

### RAG 지식 데이터: 총 1,403건

| 데이터 유형 | 건수 | 활용 |
|---|---:|---|
| 내부 시설 규정 | 18건 | 생활공간·시설별 규칙 및 회수 거점 보완 |
| 지자체 배출 규칙 | 222건 | 시·군·구별 배출 요일·시간·미수거일 |
| 환경부 가이드라인 | 66건 | 공통 배출 기준, FAQ 및 처리 기준 |
| 분리배출 앱 Q&A | 100건 | 생활 밀착형 질의응답 사례 |
| 분리배출 표시 마크 | 25건 | 마크·재질 코드별 배출 요령 |
| 특수폐기물 처리 기준 | 86건 | 특수봉투·특수규격마대 사용 기준 |
| 분리배출 품목 사전 | 886건 | 세부 생활 품목별 처리 방법 |
| **합계** | **1,403건** | |

### 가격 데이터: 원본 24,508행 → 서비스 후보 23,016행

| 데이터 유형 | 원본 | 서비스 후보 |
|---|---:|---:|
| 종량제봉투 가격 | 667행 | 607행 |
| 납부필증 가격 | 342행 | 309행 |
| 대형폐기물 수수료 | 23,499행 | 22,100행 |

### 전처리·품질 관리 원칙

- `data/raw/` 원본은 보존하고 `data/processed/`에 정제본 생성
- 행정안전부 관리구역 원본 20,321행을 시·군·구 기준 222개 문서로 그룹화
- PDF 텍스트 및 Q&A 구조 추출, 마크·재질별 정보 매핑
- 품목 사전의 69개 컬럼 밀림 오류 복구
- 가격 중복·충돌 및 미확정 데이터를 검토해 서비스 후보에서 분리
- 기준일자·제공기관·출처 식별 정보 보존

자연어 의미 검색이 적합한 배출 규칙은 ChromaDB에 저장하고, 금액 정확도가 중요한 가격 데이터는 구조화 CSV로 분리했습니다. 사용자 커스텀 규칙은 공용 벡터 DB에 넣지 않고 세션별로 관리합니다.

---

## 7.디렉터리 구조

```text
SKN37-3-4Team/
├── configs/       # 환경 설정 및 프롬프트
├── data/          # raw 원천 데이터, processed 정제 데이터, eval 평가셋
├── docs/          # 데이터·아키텍처·테스트·시연 문서 및 시연 영상(assets/)
├── mcp_server/    # MCP 서버 및 조회 도구
├── scripts/       # 전처리·검증·DB 적재·평가·CLI 스크립트
├── src/
│   ├── api/       # FastAPI 라우터
│   ├── graph/     # LangGraph 상태·노드·엣지·워크플로우
│   ├── mcp_client/# MCP 클라이언트
│   ├── rag/       # Chroma 검색·리트리버·마크 처리
│   ├── schemas/   # Pydantic 스키마
│   ├── services/  # 가격 조회·세션·메타데이터
│   └── utils/     # LLM·프롬프트·로그 유틸리티
├── tests/         # pytest 테스트
├── ui/            # Streamlit 웹 UI (Re:Cycle All — 홈·상담·상세검색·성능 대시보드, 백엔드 연동)
├── .env.example
├── pyproject.toml
└── requirements.txt
```

---

## 8. 설치 및 환경 설정

**개발 환경:** Python 3.11 이상 (프로젝트 검증 환경 Python 3.12.14)

```bash
git clone https://github.com/SKNETWORKS-FAMILY-AICAMP/SKN37-3rd-4Team.git
cd SKN37-3rd-4Team
python -m venv .venv
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

macOS / Linux:

```bash
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

`.env` 파일에서 OpenAI API Key를 설정합니다.

```env
OPENAI_API_KEY=your-openai-api-key
```

주요 기본 설정은 다음과 같습니다.

- ChromaDB 경로: `./data/chroma_db_v2`
- 컬렉션: `waste_rules_v2`
- MCP 전송 방식: `stdio`
- MCP 실행 모드: 인프로세스 우선

---

## 9. 데이터 전처리 및 DB 구축

`data/processed/`와 ChromaDB는 Git 추적 대상에서 제외되어 있으므로, 필요한 원천 데이터가 로컬에 준비된 환경에서 실행해야 합니다.

### RAG 문서 생성

```bash
python scripts/build_sigungu_docs.py
python scripts/build_env_guide_docs.py
python scripts/build_qa_docs.py
python scripts/build_mark_docs.py
python scripts/build_special_waste_docs.py
python scripts/build_recycling_dict_docs.py
```

내부 시설 규정(`data/raw/internal/facility_recycling_rules.json`)은 적재 스크립트에서 자동 포함되는 구성으로 문서에 설명되어 있습니다.

### ChromaDB 적재 (Windows PowerShell)

```powershell
python scripts/ingest_chroma.py --chroma-dir data/chroma_db_v2 --collection waste_rules_v2 --reset --inputs `
  data/processed/sigungu_waste_rules.json `
  data/processed/env_guide_docs.json `
  data/processed/qa_docs.json `
  data/processed/mark_docs.json `
  data/processed/special_waste_docs.json `
  data/processed/recycling_dict_docs.json
```

### 가격 데이터 검토본 생성 및 검증

```bash
python scripts/classify_price_duplicates.py
python scripts/reclassify_garbage_bag_duplicates.py
python scripts/build_garbage_bag_price_review.py
python scripts/validate_garbage_bag_price_review.py
python scripts/build_payment_certificate_price_review.py
python scripts/validate_payment_certificate_price_review.py
python scripts/build_large_waste_fee_review.py
python scripts/validate_large_waste_fee_review.py
```

> 원천 파일과 로컬 전처리 산출물이 준비되어 있어야 전체 빌드가 가능합니다. 저장소에서 제외된 파일은 별도 준비가 필요할 수 있습니다.

---

## 10. 서버 실행 및 API

### 서버, UI 및 CLI 실행

```bash
# FastAPI 백엔드 서버 실행
uvicorn src.main:app --reload

# Streamlit 웹 UI 실행 (별도 터미널)
streamlit run ui/app.py
```

별도 터미널에서 CLI 실행:

```bash
python scripts/chat_cli.py
```

### 주요 API

기본 경로는 `/api/v1`입니다.

| Method | Endpoint | 기능 |
|---|---|---|
| GET | `/api/v1/health` | 서버 상태 확인 |
| POST | `/api/v1/chat` | 질의응답 |
| POST | `/api/v1/chat/stream` | SSE 스트리밍 응답 |
| GET | `/api/v1/meta/regions` | 지역 메타데이터 |
| GET | `/api/v1/meta/facilities` | 시설 메타데이터 |
| GET | `/api/v1/meta/options` | 선택 옵션 |
| GET | `/api/v1/price/filters` | 가격 조회 필터 |
| POST | `/api/v1/price/lookup` | 구조화 가격 조회 |
| GET / DELETE | `/api/v1/sessions/{session_id}` | 세션 조회·삭제 |
| POST / PUT / GET / DELETE | `/api/v1/sessions/{session_id}/custom-rules` | 커스텀 규칙 등록·갱신·조회·삭제 |

### 질의 API 호출 예시

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/chat" \
  -H "Content-Type: application/json" \
  -d '{"query":"OTHER 표시는 뭐야?","region":"서울특별시 강남구","facility":"공동주택_아파트"}'
```

응답은 `FinalAnswer` 스키마를 사용하며 `item`, `disposal_category`, `steps`, `warnings`, `local_or_facility_note`, `citations`, `is_fallback` 필드를 포함합니다.

---

## 11. 테스트 결과 및 개선방향

### 테스트 및 검증 결과

아래 수치는 저장소의 테스트 보고서에 기록된 결과이며, 이 README 작성 시점에 새로 실행한 결과는 아닙니다.

| 검증 항목 | 보고서 기록 결과 |
|---|---:|
| 전체 Pytest | **100/100 PASS** |
| 핵심 평가 스위트 | **15/15 PASS** |
| 마크 및 관련 평가 | **27/27 PASS** |
| 종량제봉투 데이터 검증 | **9/9 PASS** |
| 납부필증 데이터 검증 | **8/8 PASS** |
| 대형폐기물 데이터 검증 | **8/8 PASS** |

UI 연동 실측 기준 주요 응답 시간(`gpt-6-luna`, `reasoning_effort="none"`):

- 마크 재질 되묻기(`OTHER`): 약 0.043초
- 일반·중의적 품목 RAG(강남구 투명 페트병 / 창문 뽁뽁이): 3.102~3.393초
- 첫 호출 콜드 스타트 OOD 차단(`강남역 맛집 추천`): 약 5.597초
- 가격·일정 직접 조회(CSV): 0.009\~0.303초 (백엔드 단독 기준 0.016\~0.025초)

측정 경로와 워밍업 여부에 따라 차이가 있을 수 있습니다. 응답 시간은 성능 참고값이며 보장된 처리 시간이 아닙니다.

### 향후 개선방향

- **내 건물·아파트 전용 배출 규칙 저장 기능**: 사용자가 우리 아파트·건물만의 분리배출 규칙을 한 번 등록해 두면, 다음에 다시 접속해도 등록한 규칙과 이전 대화 내용이 그대로 유지되어 맞춤 안내를 받을 수 있도록 개선
- **사진 기반 폐기물 분류 및 질의 자동 변환**: 사용자가 업로드한 폐기물 사진에서 품목·재질·오염 여부 등을 분류해 자연어 질의로 자동 변환하고, 기존 RAG·가격 조회 파이프라인과 연결
- **API·공공데이터 기반 주변 폐기물 처리장소 안내**: 위치·지역 정보를 바탕으로 폐건전지·의류수거함·폐의약품 등 주변 전용 수거함 및 폐기물 처리 장소 위치 안내 확장
- **GPS 기반 자동 지역 설정**: 사용자가 매번 시·군·구를 직접 고르지 않아도, 현재 위치(GPS)를 바탕으로 내 지역을 자동으로 찾아 바로 맞춤 배출 안내를 받을 수 있도록 개선

---

## 12. 프로젝트 회고 및 상세 문서

### 프로젝트 회고

#### 이재현 (팀장)
앞선 두 번의 프로젝트에서 가장 개선해야 할 부분이 소통이라고 느꼈기에, 이번에는 그 부분을 채우고자 팀원들과 더 자주 의견을 나누고 맞춰가려 노력했습니다. 팀장을 맡아 업무를 나누고 파트별로 조율하는 과정이 쉽지만은 않았지만, 끝까지 호흡을 맞춰 프로젝트를 잘 마무리할 수 있어 정말 다행이었습니다. 백엔드 작업을 맡아 수업 시간에 배웠던 내용들을 실제로 활용해 볼 수 있어서 좋았고, 직접 구현하고 고도화해 나가는 과정에서 전체 구조와 흐름이 머릿속에 그려지면서 개념에 대한 이해도도 훨씬 높아졌습니다. 특히 이번에는 브랜치와 PR 중심으로 GitHub 관리 흐름을 잡았는데, 예전 프로젝트들보다 훨씬 매끄럽게 돌아가서 개발하고 합치는 과정 자체가 꽤 재미있었습니다.

#### 이승훈
프로젝트를 시작하기 전에 어떤 공공데이터가 이미 존재하는지, 어떤 기관에서 관련 정보를 제공하는지 충분히 조사하지 못했다. 그 결과 기존에 활용할 수 있는 데이터를 먼저 확보하기보다 직접 수집하고 정리하는데 신경썻다. 파일을 생성하고 행의 개수가 일치하는 것을 확인하는 데 집중했지만, 실제 데이터 내용이 정확한지, 누락된 정보는 없는지, 출처가 신뢰할 수 있는지까지 확인하는것이 부족했다. 그리고 아직은 어려운 단어들 익숙하지않은 정보들로 인해 일단 프로젝트 자체를 이해하는게 1번이였고, 프로젝트를할때 뭘 활용을 하는지 체크를 하며 공부하는 프로젝트가 되었다고 생각한다.

#### 국경민
사용자가 가장 궁금한 것은 "오늘 우리 동네에서 무엇을 버릴 수 있는가"라고 생각해, 첫 화면에 그 답을 먼저 보여 주는 구성을 시도했습니다. 가장 아쉬운 점은 지도를 구현하면서 서울의 일부 구에 자료가 없어 수집에 어려움을 겪었고, 이로 인해 제가 만든 UI가 최종안으로 채택되기 어려웠던 것입니다. 지자체 파일 등을 추가로 찾아 일부를 보완했지만, 모든 지역을 고르게 채우지는 못했습니다. 이번 경험을 통해 다음에는 데이터 범위를 팀과 함께 점검한 뒤, 구현 범위를 먼저 정하고 UI를 개발해야 한다는 것을 배웠습니다.

#### 강유나
데이터 수집부터 DB 적재, 분기 추가까지 RAG의 흐름을 직접 경험할 수 있어 많은 도움이 되었습니다. 특히 PDF를 직접 전처리해 보면서 데이터가 어떻게 정리되어 있는지에 따라 검색 결과와 답변 품질이 크게 달라진다는 것을 체감할 수 있었습니다.
또, 여러 분류에 쓰이는 애매한 질문에는 추측하지 않고 되묻도록 만들고, 조건을 바꿀 때마다 같은 질문으로 다시 테스트하며 결과를 확인하는 과정이 재미있었습니다. 이번 프로젝트를 통해 팀원들과 함께 서비스를 만들어 가면서 다른 사람의 코드를 읽고 이해한 뒤 그 위에 기능을 더하는 협업 방식도 배울 수 있었습니다.

#### 김성환
처음 진행할 때는 전체적으로 한 번 만들어 보고, 팀과 협업을 통해 진행할 때는 담당 업무에 집중하여 진행해 보았습니다. UI를 담당하다 보니 사용자(일반인)가 가장 쉽고 편하게 접근할 수 있는 방법을 고민하지 않을 수 없었고, 덕분에 그 방향으로 조금 더 생각할 수 있었습니다. 또한 화면에 기능을 연결하면서 개발 초기부터 연동을 염두에 두고 개발해야 한다는 것도 자연스럽게 알게 되었습니다.



### 상세 문서

- [데이터 수집 및 전처리](docs/데이터_수집_및_전처리.md)
- [시스템 아키텍처](docs/시스템%20아키텍쳐.md)
- [테스트 계획 및 결과 보고서](docs/테스트_계획_및_결과_보고서.md)
- [시연 시나리오 및 데모 가이드](docs/시연_시나리오_및_데모가이드.md)

---

**SKN37-3-4팀 | 분리배출 RAG 기반 폐기물 처리 안내 챗봇**
