# Re:Cycle All Figma 디자인 파일 사용 가이드

## 1. Figma에 바로 복사·붙여넣기 (SVG 키트)
`.fig`는 Figma 전용 비공개 바이너리 포맷이므로, Figma에서 모든 레이어(프레임, 카드, 버튼, 텍스트)가 그대로 편집 가능한 벡터로 변환되는 **`recycle_all_figma_kit.svg`** 파일을 생성했습니다.

- **방법 A (드래그 앤 드롭)**: `docs/design/recycle_all_figma_kit.svg` 파일을 열린 Figma 캔버스로 그대로 끌어다 놓으면 디자인 시스템 팔레트와 4개 주요 화면(온보딩, 홈·AI 채팅, 상세검색·수거함 지도, 성능 현황)이 편집 가능한 벡터 레이어로 불러와집니다.
- **방법 B (복사·붙여넣기)**: `recycle_all_figma_kit.svg`를 텍스트 에디터로 열어 전체 복사(`Ctrl+A`, `Ctrl+C`)한 뒤, Figma 캔버스에서 `Ctrl+V`를 누르면 즉시 붙여넣기 됩니다.

## 2. Figma 디자인 토큰 가져오기
`docs/design/figma_tokens.json`은 **Tokens Studio for Figma** 플러그인(W3C Design Tokens 포맷)과 호환됩니다.
- Figma에서 `Tokens Studio` 플러그인 실행 → **Load / Import JSON** → `figma_tokens.json` 선택 시 전체 컬러·라운드·간격 토큰이 자동 등록됩니다.

## 3. Flutter 웹 & 앱 빌드 명령어
프로젝트의 `frontend` 폴더에서 아래 명령어로 테스트 및 빌드를 실행할 수 있습니다.

```powershell
cd C:\Users\playdata2\SKN_3RD_Project\frontend
flutter pub get
flutter test
flutter build web --release
flutter build apk --release
```
