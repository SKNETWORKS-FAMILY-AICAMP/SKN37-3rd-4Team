FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_ENV=production

WORKDIR /app

# 시스템 의존성 (SQLite/ChromaDB/Pillow/curl 헬스체크)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    libsqlite3-0 \
    && rm -rf /var/lib/apt/lists/*

# 파이썬 의존성 먼저 설치 (레이어 캐시 활용)
COPY requirements.txt pyproject.toml ./
RUN pip install --upgrade pip && pip install -r requirements.txt

# 애플리케이션 소스 복사 (데이터는 볼륨 마운트 권장)
COPY configs ./configs
COPY mcp_server ./mcp_server
COPY src ./src

# 패키지 인식용 설치 (의존성 재설치 생략)
RUN pip install --no-deps --no-build-isolation .

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=25s --retries=3 \
    CMD curl -fsS localhost:8000/api/v1/health || exit 1

# SQLite + ChromaDB 파일 락 안정성을 위해 단일 워커 권장 (RDS/PostgreSQL 전환 시 --workers 확장)
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
