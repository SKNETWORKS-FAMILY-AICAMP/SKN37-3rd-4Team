# Re:Cycle All — 4교과목 단위 프로젝트 README

> **LLM + RAG 기반 분리배출 · 폐기물 처리 비용 안내 웹/모바일 Q&A 실서비스**  
> 3차 프로젝트에서 구축한 RAG·구조화 가격 조회 엔진을 기반으로, **3차 회고에서 도출한 4대 향후 개선과제를 모두 구현**하고 **Flutter 크로스플랫폼 UI 전면 개편 · 관리자 앱 분리 및 보안 강화 · AWS EC2 HTTPS 실서비스 배포**까지 완성한 4차 단위 프로젝트입니다.

---

## 1. 실서비스 클라우드 배포 주소 (AWS EC2 + HTTPS)

| 구분 | 접속 주소 (HTTPS) | 비고 |
|---|---|---|
| **사용자 웹 앱** | `recycle-all.duckdns.org/` | 분리배출 AI 채팅(텍스트·사진·다국어), 오늘의 배출일정, 상세검색, GPS 수거장소 |
| **관리자 웹 앱** | `recycle-all.duckdns.org/admin/` | 요청 지표·지연시간·폴백률·최근 질의 모니터링 *(우측 상단 열쇠 아이콘에서 `X-Admin-Key` 입력)* |
| **백엔드 헬스체크** | `recycle-all.duckdns.org/api/v1/health` | FastAPI + ChromaDB(`waste_rules_v2`, 1,403건) 정상 상태 확인 |
| **Android APK (2종)** | `frontend/build/app/outputs/flutter-apk/` | `app-user-release.apk`(사용자) · `app-admin-release.apk`(관리자) 동일 기기 동시 설치 지원 |

---

## 2. 3차 프로젝트 → 4차 프로젝트 핵심 진화 (향후 개선과제 100% 구현)

3차 프로젝트 README의 **「향후 개선방향」 4개 항목을 이번 프로젝트에서 전부 실제 기능으로 구현·배포**했습니다.

| 3차 프로젝트 향후 개선과제 | 4차 프로젝트 구현 결과 | 상태 |
|---|---|---|
| **1. 내 건물·아파트 전용 배출 규칙 저장 기능** | SQLite(`recycle_all.db`) 영속 저장 + 이메일/카카오 로그인 연동 + **`기록·규칙` 바텀시트**에서 사용자 커스텀 규칙 영구 저장·수정·삭제 및 이전 대화 세션 복원, RAG 답변에 자동 반영 | **구현 완료** |
| **2. 사진 기반 폐기물 분류 및 질의 자동 변환** | **Vision 모델(`gpt-6-luna`) 연동** + 채팅 입력 바 사진 첨부(최대 20MB) → 품목·재질·오염 여부 자동 식별 후 기존 RAG·지자체 규정 파이프라인과 자동 연계 | **구현 완료** |
| **3. API·공공데이터 기반 주변 폐기물 처리장소 안내** | `data/raw/collection_points/` 공공데이터 기반 **주변 수거 장소 조회 API(`/api/v1/collection-points/nearby`)** 구현 및 사용자 앱 하단 3번째 독립 탭(**`수거 장소`**)으로 승격 | **구현 완료** |
| **4. GPS 기반 자동 지역 설정** | HTTPS 환경 웹/모바일 **GPS 위치 권한 연동**으로 현재 위치 기준 지역 설정 및 폐의약품·폐건전지·의류수거함 등 주변 수거함 거리순 안내 지원 | **구현 완료** |

### 4차 프로젝트 추가 고도화 핵심 내용
- **프론트엔드 전면 전환 (Streamlit → Flutter Web & Android)**: 당근(Karrot) 스타일의 화이트 캔버스 + 눈 편한 세이지 그린(`#2D7A5E`) 디자인 시스템 적용, 균일 높이 3열 배출일정 카드(`HomeScheduleCard`), 긴 품목명 가독성을 높인 세로 배치 답변 카드(`AssistantResponseCard`), Figma 디자인 키트(`docs/design/recycle_all_figma_kit.svg`) 제작
- **사용자 / 관리자 앱 완전 분리 및 보안 강화**: 일반 사용자 앱에서 성능 탭을 분리해 독립 관리자 앱(`lib/admin_main.dart`, `/admin/` 웹 + `admin` Flavor APK)으로 구축하고, `/api/v1/admin/metrics`에 `X-Admin-Key`(`hmac.compare_digest`, 운영 환경 Fail-Closed) 인증 적용 *(관리자 Web 정적 JS에는 키 미내장)*
- **AWS EC2 프로덕션 클라우드 배포 & 자동화**: Ubuntu 24.04 LTS + Docker Compose(`backend` + `nginx:1.27-alpine`) + DuckDNS(`recycle-all.duckdns.org`) + Let's Encrypt TLS 1.2/1.3 HTTPS 적용(카카오 로그인 보안 경고 및 웹 GPS 제한 해소) + EC2 부팅(`@reboot`)·5분 주기 DuckDNS IP 자동 갱신

---

## 3. 기반 시스템 요약 (3차 프로젝트 핵심 엔진)

3차 프로젝트에서 검증을 마친 데이터·RAG·가격 조회 코어를 그대로 계승해 안정적인 응답 품질을 유지합니다.

- **데이터 규모**: RAG 벡터 문서 **1,403건**(`ChromaDB waste_rules_v2`, 코사인 유사도) · 가격 데이터 원본 24,508행 중 검증 통과 **23,016행**(`data/processed/price/`) · 품목 사전 886건 · 분리배출 마크 25종 · Q&A 100선
- **LangGraph 하이브리드 워크플로우**:
  - `route_entry_intent`: 종량제·납부필증·대형폐기물 가격은 정제 CSV 직접 조회(`price_lookup`), 모호한 재질코드(`PP`, `OTHER` 등)는 규칙 기반 즉시 되묻기(`ask_clarify`)로 분기
  - 일반·사진·복합 질의: `parse_query → retrieve_docs → mcp_tools(인프로세스) → evidence_guard(OOD·유사도 검증) → generate_answer / fallback_answer`
- **환각 방지 원칙**: 검색 문서 `doc_id` 화이트리스트 인용 강제, 근거 부족·도메인 외(OOD) 질의는 추측 없이 안전 폴백(`is_fallback=True`, `citations=[]`) 반환
- **자동화 회귀 검증**: 백엔드 `pytest` **100/100 PASS**, 가격 데이터 무결성 **25/25 PASS**, 프론트엔드 `flutter test` **PASS**

---

## 4. 시스템 아키텍처 (AWS 프로덕션 배포 구조)

```mermaid
flowchart TB
    Client["사용자 Web (/) · 관리자 Web (/admin/)\n사용자 APK (user) · 관리자 APK (admin)"]
    Nginx["Nginx 1.27 (AWS EC2 · Port 80→443 HTTPS)\nLet's Encrypt SSL · DuckDNS 자동 갱신\nSSE 비버퍼링 · 정적 웹 서빙"]
    FastAPI["FastAPI 백엔드 컨테이너 (Internal Port 8000)\nLangGraph RAG · 인프로세스 MCP · Vision\nJWT/Kakao OAuth · X-Admin-Key 인증"]
    Data[("영속 볼륨 (./data → /app/data)\nChromaDB (1,403건) · SQLite · 정제 CSV/JSON · 수거함 데이터")]
    Ext["OpenAI API (GPT-6 Luna · text-embedding-3-small)\nKakao OAuth API"]

    Client -->|"HTTPS (443)"| Nginx -->|"Docker 내부망"| FastAPI
    FastAPI <--> Data
    FastAPI <--> Ext
```

---

## 5. 기술 스택

| 영역 | 기술 스택 |
|---|---|
| **Frontend** | Flutter (Web + Android Product Flavors `user` / `admin`), Dart `^3.14.3`, `material_ui`, SSE 스트리밍 |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, LangGraph, MCP(인프로세스) |
| **AI / Data** | OpenAI `gpt-6-luna` (텍스트/비전), `text-embedding-3-small`, ChromaDB(`waste_rules_v2`), SQLite(`recycle_all.db`) |
| **Infra / Deploy** | AWS EC2 (Ubuntu 24.04 LTS), Docker & Docker Compose, Nginx 1.27, Let's Encrypt(Certbot), DuckDNS |

---

## 6. 실행 및 배포 방법

### AWS EC2 운영 서버 실행
```bash
ssh -i "<키파일.pem>" ubuntu@recycle-all.duckdns.org
cd ~/SKN_3RD_Project
docker compose -f docker-compose.aws.yml up -d --build
```

### 로컬 PC에서 AWS용 프론트엔드 4종 일괄 빌드
```powershell
cd C:\Users\playdata2\SKN_3RD_Project
powershell -ExecutionPolicy Bypass -File .\deploy\aws\build_for_aws.ps1 `
  -ApiBaseUrl "<HTTPS_도메인>/api/v1" `
  -AdminApiKey "<ADMIN_API_KEY>"
```

### 로컬 개발 환경 실행
```powershell
# 백엔드
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload

# 사용자 Flutter Web / 관리자 Flutter Web
cd frontend
flutter run -d chrome -t lib/main.dart
flutter run -d chrome -t lib/admin_main.dart
```

---

## 7. 필수 산출물 목록 (`docs/4th_project/`)

| 번호 | 산출물 | 파일 |
|---|---|---|
| 0 | 배포 주소 및 실행 가이드 | [00_배포_주소_및_실행_가이드.md](00_배포_주소_및_실행_가이드.md) |
| 1 | 요구사항 정의서 | [01_요구사항_정의서.md](01_요구사항_정의서.md) |
| 2 | 화면설계서 *(+ Figma 키트)* | [02_화면설계서.md](02_화면설계서.md) · [recycle_all_figma_kit.svg](../design/recycle_all_figma_kit.svg) |
| 3 | 시스템 구성도 | [03_시스템_구성도.md](03_시스템_구성도.md) |
| 4 | 테스트 계획 및 결과 보고서 | [04_테스트_계획_및_결과_보고서.md](04_테스트_계획_및_결과_보고서.md) |

---

## 8. 현재 한계 및 향후 개선 과제
- **다국어 UI(i18n) 확장**: 현재 채팅 질의·응답은 다국어를 지원하며, 앱 메뉴·버튼 레이블은 한국어 기본 → 추후 Flutter `intl`/`.arb` 기반 전체 UI 현지화 확장
- **API 호출량 제어(Rate Limiting)**: 공개 HTTPS 채팅 API에 Nginx `limit_req_zone` 적용 및 OpenAI/AWS 월 예산 알림 설정
- **SSL 자동 갱신 & 확장성**: Let's Encrypt 90일 갱신 cron 등록 및 트래픽 증가 시 PostgreSQL(RDS) + 다중 워커 구조 전환
