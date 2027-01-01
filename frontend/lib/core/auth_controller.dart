import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';

import 'recycle_api_client.dart';

typedef UrlOpener = Future<bool> Function(Uri url);

/// 로그인 상태(게스트 / 이메일 / 카카오 OAuth), JWT 영속화, 사용자 환경(동네·커스텀 규칙) 동기화 컨트롤러.
class AuthController extends ChangeNotifier {
  AuthController({
    required this.apiClient,
    this.enablePersistence = true,
    this.urlOpener,
  });

  static const _prefsTokenKey = 'recycle_all_jwt_token';

  final RecycleApiClient apiClient;
  final bool enablePersistence;
  final UrlOpener? urlOpener;

  AuthUser? user;
  bool initializing = false;
  bool busy = false;
  String? kakaoPendingState;
  bool _kakaoCancelled = false;
  bool _disposed = false;

  bool get isLoggedIn => user != null;

  void _notifyIfAlive() {
    if (!_disposed) {
      notifyListeners();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }

  Future<void> _saveToken(String? token) async {
    apiClient.authToken = token;
    if (!enablePersistence) return;
    try {
      final prefs = await SharedPreferences.getInstance();
      if (token == null || token.trim().isEmpty) {
        await prefs.remove(_prefsTokenKey);
      } else {
        await prefs.setString(_prefsTokenKey, token.trim());
      }
    } catch (_) {}
  }

  Future<void> init() async {
    if (!enablePersistence) return;
    initializing = true;
    _notifyIfAlive();
    try {
      final prefs = await SharedPreferences.getInstance()
          .timeout(const Duration(seconds: 2));
      final savedToken = prefs.getString(_prefsTokenKey);
      if (savedToken != null && savedToken.trim().isNotEmpty) {
        apiClient.authToken = savedToken.trim();
        user = await apiClient.fetchCurrentUser();
      }
    } catch (_) {
      user = null;
      await _saveToken(null);
    } finally {
      initializing = false;
      _notifyIfAlive();
    }
  }

  Future<AuthUser> register({
    required String email,
    required String password,
    String nickname = '',
    String? guestSessionId,
  }) async {
    busy = true;
    _notifyIfAlive();
    try {
      final res = await apiClient.registerLocal(
        email: email,
        password: password,
        nickname: nickname,
      );
      await _applyAuthResult(res, guestSessionId: guestSessionId);
      return res.user;
    } finally {
      busy = false;
      _notifyIfAlive();
    }
  }

  Future<AuthUser> login({
    required String email,
    required String password,
    String? guestSessionId,
  }) async {
    busy = true;
    _notifyIfAlive();
    try {
      final res = await apiClient.loginLocal(email: email, password: password);
      await _applyAuthResult(res, guestSessionId: guestSessionId);
      return res.user;
    } finally {
      busy = false;
      _notifyIfAlive();
    }
  }

  Future<AuthUser?> _runKakaoOAuthFlow({
    required Future<KakaoLoginStartResult> Function() starter,
    String? guestSessionId,
    Duration pollInterval = const Duration(milliseconds: 1500),
    int maxPolls = 80,
  }) async {
    busy = true;
    _kakaoCancelled = false;
    _notifyIfAlive();
    try {
      final started = await starter();
      kakaoPendingState = started.state;
      _notifyIfAlive();

      final opener = urlOpener ??
          (Uri uri) => launchUrl(uri, mode: LaunchMode.externalApplication);
      await opener(Uri.parse(started.authorizeUrl));

      for (var i = 0; i < maxPolls; i++) {
        if (_disposed || _kakaoCancelled) {
          return null;
        }
        await Future<void>.delayed(pollInterval);
        if (_disposed || _kakaoCancelled) {
          return null;
        }
        final status = await apiClient.checkKakaoLoginStatus(started.state);
        if (status.status == 'completed' &&
            status.accessToken != null &&
            status.user != null) {
          await _applyAuthResult(
            AuthTokenResult(
              accessToken: status.accessToken!,
              user: status.user!,
            ),
            guestSessionId: guestSessionId,
          );
          return status.user;
        }
        if (status.status == 'error' || status.status == 'expired') {
          throw Exception(status.errorMessage ?? '카카오 인증에 실패했습니다.');
        }
      }
      throw Exception('카카오 인증 대기 시간이 초과되었습니다.');
    } finally {
      kakaoPendingState = null;
      busy = false;
      _notifyIfAlive();
    }
  }

  Future<AuthUser?> loginWithKakao({
    String? guestSessionId,
    Duration pollInterval = const Duration(milliseconds: 1500),
    int maxPolls = 80,
  }) {
    return _runKakaoOAuthFlow(
      starter: apiClient.startKakaoLogin,
      guestSessionId: guestSessionId,
      pollInterval: pollInterval,
      maxPolls: maxPolls,
    );
  }

  Future<AuthUser?> linkKakaoAccount({
    Duration pollInterval = const Duration(milliseconds: 1500),
    int maxPolls = 80,
  }) {
    return _runKakaoOAuthFlow(
      starter: apiClient.startKakaoLink,
      pollInterval: pollInterval,
      maxPolls: maxPolls,
    );
  }

  Future<AuthUser> unlinkKakaoAccount() async {
    busy = true;
    _notifyIfAlive();
    try {
      user = await apiClient.unlinkKakaoAccount();
      _notifyIfAlive();
      return user!;
    } finally {
      busy = false;
      _notifyIfAlive();
    }
  }

  void cancelKakaoLogin() {
    _kakaoCancelled = true;
    kakaoPendingState = null;
    busy = false;
    _notifyIfAlive();
  }

  Future<void> _applyAuthResult(
    AuthTokenResult res, {
    String? guestSessionId,
  }) async {
    await _saveToken(res.accessToken);
    user = res.user;
    if (guestSessionId != null && guestSessionId.trim().isNotEmpty) {
      try {
        await apiClient.claimGuestSessions([guestSessionId.trim()]);
      } catch (_) {}
    }
    _notifyIfAlive();
  }

  Future<void> syncRegion(RegionSelection region) async {
    if (user == null) return;
    try {
      user = await apiClient.updateUserPreferences(
        province: region.province,
        district: region.district,
        neighborhood: region.neighborhood,
      );
      _notifyIfAlive();
    } catch (_) {}
  }

  Future<AuthUser> updateNickname(String nickname) async {
    final cleaned = nickname.trim();
    if (cleaned.length < 2 || cleaned.length > 20) {
      throw Exception('닉네임은 2~20자 사이로 입력해 주세요.');
    }
    busy = true;
    _notifyIfAlive();
    try {
      user = await apiClient.updateUserPreferences(nickname: cleaned);
      _notifyIfAlive();
      return user!;
    } finally {
      busy = false;
      _notifyIfAlive();
    }
  }

  Future<void> refreshProfile() async {
    if (apiClient.authToken == null || apiClient.authToken!.isEmpty) return;
    try {
      user = await apiClient.fetchCurrentUser();
      _notifyIfAlive();
    } catch (_) {}
  }

  Future<void> logout() async {
    user = null;
    await _saveToken(null);
    _notifyIfAlive();
  }
}
