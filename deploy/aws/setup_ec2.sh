#!/usr/bin/env bash
set -euo pipefail

echo "=== [1/4] Docker & Docker Compose 설치 확인 ==="
if ! command -v docker >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y ca-certificates curl gnupg
  sudo install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  sudo chmod a+r /etc/apt/keyrings/docker.gpg
  echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
    $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
    sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  sudo usermod -aG docker "$USER"
  echo "Docker 설치 완료. 필요 시 재로그인 후 스크립트를 다시 실행하세요."
fi

echo "=== [2/4] 필수 파일 점검 (.env, data, frontend/build/web) ==="
if [ ! -f ".env" ]; then
  echo "[ERROR] 프로젝트 루트에 .env 파일이 없습니다. .env.example을 참고해 먼저 생성하세요."
  exit 1
fi
if [ ! -d "data/chroma_db_v2" ] || [ ! -f "data/recycle_all.db" ]; then
  echo "[WARN] data/chroma_db_v2 또는 data/recycle_all.db가 보이지 않습니다. 데이터 업로드를 확인하세요."
fi
if [ ! -d "frontend/build/web" ]; then
  echo "[WARN] frontend/build/web 폴더가 없습니다. 로컬에서 build_for_aws.ps1 실행 후 업로드하세요."
  mkdir -p frontend/build/web
fi

echo "=== [3/4] Docker Compose 빌드 및 기동 ==="
docker compose -f docker-compose.aws.yml up -d --build

echo "=== [4/4] 상태 확인 ==="
docker compose -f docker-compose.aws.yml ps
echo "완료! http://<EC2_PUBLIC_IP>/api/v1/health 로 헬스체크를 확인하세요."
