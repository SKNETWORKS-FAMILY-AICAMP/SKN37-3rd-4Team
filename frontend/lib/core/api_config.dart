import 'package:flutter/foundation.dart';

const String _apiBaseUrlOverride = String.fromEnvironment('API_BASE_URL');
const String _adminApiKeyOverride = String.fromEnvironment('ADMIN_API_KEY');

/// 실행 플랫폼(Web / Android 에뮬레이터)에 맞는 FastAPI `/api/v1` 기본 주소를 반환합니다.
String resolveApiBaseUrl() {
  final trimmed = _apiBaseUrlOverride.trim();
  if (trimmed.isNotEmpty) {
    return trimmed.replaceAll(RegExp(r'/+$'), '');
  }
  if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
    return 'http://10.0.2.2:8000/api/v1';
  }
  return 'http://localhost:8000/api/v1';
}

/// 관리자 전용 앱 빌드 시 `--dart-define=ADMIN_API_KEY=...`로 주입된 키를 반환합니다.
String resolveAdminApiKey() {
  return _adminApiKeyOverride.trim();
}
