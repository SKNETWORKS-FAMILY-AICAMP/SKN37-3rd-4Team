param(
    [Parameter(Mandatory = $true)]
    [string]$ApiBaseUrl,

    [Parameter(Mandatory = $false)]
    [string]$AdminApiKey = ""
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$FrontendDir = Join-Path $ProjectRoot "frontend"

Write-Host "=== Re:Cycle All AWS 배포용 Flutter 빌드 시작 ===" -ForegroundColor Green
Write-Host "API_BASE_URL : $ApiBaseUrl" -ForegroundColor Cyan
if ($AdminApiKey -ne "") {
    Write-Host "ADMIN_API_KEY: 설정됨 (관리자 APK에만 주입, 관리자 Web은 보안상 실행 시 직접 입력)" -ForegroundColor Cyan
} else {
    Write-Host "ADMIN_API_KEY: 미지정 (관리자 앱/웹 상단 열쇠 아이콘으로 직접 입력 가능)" -ForegroundColor Yellow
}

$adminApkDefines = @("--dart-define=API_BASE_URL=$ApiBaseUrl")
if ($AdminApiKey -ne "") {
    $adminApkDefines += "--dart-define=ADMIN_API_KEY=$AdminApiKey"
}

Push-Location $FrontendDir
try {
    flutter pub get
    flutter test

    Write-Host "`n[1/4] 사용자 앱 Flutter Web 릴리즈 빌드 중..." -ForegroundColor Yellow
    flutter build web --release --dart-define="API_BASE_URL=$ApiBaseUrl"

    Write-Host "`n[2/4] 사용자 앱 Android APK (user flavor) 빌드 중..." -ForegroundColor Yellow
    flutter build apk --release --flavor user -t lib/main.dart --dart-define="API_BASE_URL=$ApiBaseUrl"

    Write-Host "`n[3/4] 관리자 앱 Flutter Web 릴리즈 빌드 중 (/admin/ 경로, 키 미내장)..." -ForegroundColor Yellow
    flutter build web --release -t lib/admin_main.dart --base-href /admin/ -o build/admin_web --dart-define="API_BASE_URL=$ApiBaseUrl"

    Write-Host "`n[4/4] 관리자 앱 Android APK (admin flavor) 빌드 중..." -ForegroundColor Yellow
    flutter build apk --release --flavor admin -t lib/admin_main.dart @adminApkDefines

    Write-Host "`n=== 전체 빌드 완료! ===" -ForegroundColor Green
    Write-Host "사용자 Web : $FrontendDir\build\web"
    Write-Host "사용자 APK : $FrontendDir\build\app\outputs\flutter-apk\app-user-release.apk"
    Write-Host "관리자 Web : $FrontendDir\build\admin_web"
    Write-Host "관리자 APK : $FrontendDir\build\app\outputs\flutter-apk\app-admin-release.apk"
}
finally {
    Pop-Location
}
