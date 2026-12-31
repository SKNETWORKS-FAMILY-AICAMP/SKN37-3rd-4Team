# Re:Cycle All — AWS EC2 배포 가이드

FastAPI 백엔드(SQLite + ChromaDB + LangGraph)와 Flutter Web을 **단일 AWS EC2 + Docker Compose + Nginx**로 간단하고 안정적으로 배포하는 구성입니다.

## 1. AWS EC2 인스턴스 준비
- **OS**: Ubuntu Server 24.04 LTS (또는 22.04 LTS)
- **권장 사양**: `t3.small` (2 vCPU, 2GB RAM) 이상 — ChromaDB + FastAPI 메모리 여유 확보
- **스토리지**: EBS 20GB 이상
- **보안 그룹(Inbound Rules)**:
  - `SSH (22)`: 내 IP만 허용
  - `HTTP (80)`: `0.0.0.0/0` 허용
  - `HTTPS (443)`: `0.0.0.0/0` 허용 (도메인 + SSL 적용 시)

## 2. 로컬 PC에서 AWS용 Flutter Web & APK 빌드
EC2 공인 IP 또는 도메인이 준비되면 PowerShell에서 아래 스크립트를 실행합니다.

```powershell
cd C:\Users\playdata2\SKN_3RD_Project

# 도메인(HTTPS) 사용 시:
.\deploy\aws\build_for_aws.ps1 -ApiBaseUrl "https://<AWS_도메인>/api/v1"

# 도메인 없이 EC2 공인 IP로 먼저 테스트할 때:
.\deploy\aws\build_for_aws.ps1 -ApiBaseUrl "http://<EC2_PUBLIC_IP>/api/v1"
```

## 3. EC2로 프로젝트 및 데이터 전송
EC2에 Git으로 소스를 받은 뒤, Git에 포함되지 않은 `.env`, `data/`, `frontend/build/web/`, `frontend/build/admin_web/`을 `scp`로 업로드합니다.

```powershell
# EC2 접속 후 저장소 클론
ssh -i <키파일.pem> ubuntu@<EC2_PUBLIC_IP> "git clone <저장소_URL> SKN_3RD_Project"

# .env, DB/Chroma 데이터, 사용자·관리자 Flutter Web 빌드 결과물 업로드
scp -i <키파일.pem> .env ubuntu@<EC2_PUBLIC_IP>:~/SKN_3RD_Project/.env
scp -i <키파일.pem> -r data/recycle_all.db data/chroma_db_v2 data/raw ubuntu@<EC2_PUBLIC_IP>:~/SKN_3RD_Project/data/
scp -i <키파일.pem> -r frontend/build/web frontend/build/admin_web ubuntu@<EC2_PUBLIC_IP>:~/SKN_3RD_Project/frontend/build/
```

### EC2 `.env` 필수 확인 항목
- `OPENAI_API_KEY`: OpenAI API 키
- `AUTH_JWT_SECRET`: 안전한 랜덤 문자열(32자 이상)
- `ADMIN_API_KEY`: 관리자 통계 API(`/api/v1/admin/metrics`) 보호용 비밀 키 (`APP_ENV=production`에서는 미설정 시 차단됨)
- `APP_ENV=production`
- `CORS_ALLOW_ORIGINS`: 웹/앱 허용 오리진 목록 (모바일 앱 포함 시 `["*"]` 유지 가능)
- **카카오 로그인 사용 시**:
  - `KAKAO_REST_API_KEY`, `KAKAO_CLIENT_SECRET`
  - `KAKAO_REDIRECT_URI`: `https://<AWS_도메인>/api/v1/auth/kakao/callback` (카카오 개발자 콘솔 Redirect URI에도 동일하게 등록)

## 4. EC2에서 원클릭 배포 실행
```bash
ssh -i <키파일.pem> ubuntu@<EC2_PUBLIC_IP>
cd ~/SKN_3RD_Project
chmod +x deploy/aws/setup_ec2.sh
./deploy/aws/setup_ec2.sh
```

배포 후 확인:
- 사용자 웹 앱 접속: `http://<EC2_PUBLIC_IP>/`
- 관리자 웹 앱 접속: `http://<EC2_PUBLIC_IP>/admin/` (상단 열쇠 아이콘에서 `ADMIN_API_KEY` 입력)
- 백엔드 헬스체크: `http://<EC2_PUBLIC_IP>/api/v1/health`
- 로그 확인: `docker compose -f docker-compose.aws.yml logs -f backend`

## 5. (선택) 도메인 연결 후 HTTPS(SSL) 적용
도메인 A 레코드를 `<EC2_PUBLIC_IP>`로 연결한 뒤 EC2에서 Certbot으로 무료 인증서를 발급합니다.

```bash
sudo apt-get install -y certbot
sudo certbot certonly --webroot -w /var/www/certbot -d <AWS_도메인>
```
발급 후 `docker-compose.aws.yml`의 `443` 포트 및 `/etc/letsencrypt` 볼륨 주석을 해제하고 `deploy/aws/nginx.conf`에 SSL server 블록을 추가한 뒤 `docker compose -f docker-compose.aws.yml up -d`로 재시작하면 됩니다.
