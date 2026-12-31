import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

import 'api_config.dart';
import 'models.dart';

export 'models.dart';

class RecycleApiClient {
  RecycleApiClient({
    http.Client? client,
    String? baseUrl,
    String? adminApiKey,
  })  : _client = client ?? http.Client(),
        baseUrl = (baseUrl ?? resolveApiBaseUrl()).replaceAll(RegExp(r'/+$'), ''),
        adminApiKey = (adminApiKey ?? resolveAdminApiKey()).trim();

  final http.Client _client;
  final String baseUrl;
  String? authToken;
  String adminApiKey;

  Map<String, String> _headers([Map<String, String>? extra]) {
    final headers = <String, String>{};
    if (authToken != null && authToken!.trim().isNotEmpty) {
      headers['Authorization'] = 'Bearer ${authToken!.trim()}';
    }
    if (extra != null) headers.addAll(extra);
    return headers;
  }

  String _extractErrorDetail(http.Response resp, String fallback) {
    try {
      final decoded = jsonDecode(utf8.decode(resp.bodyBytes));
      if (decoded is Map && decoded['detail'] != null) {
        return decoded['detail'].toString();
      }
    } catch (_) {}
    return '$fallback (${resp.statusCode})';
  }

  Uri _uri(String path, [Map<String, String>? queryParams]) {
    final raw = Uri.parse('$baseUrl$path');
    if (queryParams == null || queryParams.isEmpty) return raw;
    return raw.replace(queryParameters: queryParams);
  }

  Future<Map<String, dynamic>> _getJson(
    String path, [
    Map<String, String>? queryParams,
    Map<String, String>? extraHeaders,
  ]) async {
    final resp = await _client
        .get(_uri(path, queryParams), headers: _headers(extraHeaders))
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode >= 400) {
      throw Exception(_extractErrorDetail(resp, 'GET $path 실패'));
    }
    return jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> _postJson(
    String path,
    Map<String, dynamic> body,
  ) async {
    final resp = await _client
        .post(
          _uri(path),
          headers: _headers({'Content-Type': 'application/json'}),
          body: jsonEncode(body),
        )
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode >= 400) {
      throw Exception(_extractErrorDetail(resp, 'POST $path 실패'));
    }
    return jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> _patchJson(
    String path,
    Map<String, dynamic> body,
  ) async {
    final resp = await _client
        .patch(
          _uri(path),
          headers: _headers({'Content-Type': 'application/json'}),
          body: jsonEncode(body),
        )
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode >= 400) {
      throw Exception(_extractErrorDetail(resp, 'PATCH $path 실패'));
    }
    return jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>;
  }

  Future<BackendHealth> checkHealth() async {
    try {
      final healthResp = await _client
          .get(_uri('/health'))
          .timeout(const Duration(seconds: 5));
      if (healthResp.statusCode != 200) {
        return BackendHealth(
          isHealthy: false,
          databaseOk: false,
          chromaOk: false,
          collectionCount: 0,
          errorMessage: 'HTTP ${healthResp.statusCode}',
        );
      }

      final readyResp = await _client
          .get(_uri('/ready'))
          .timeout(const Duration(seconds: 5));
      if (readyResp.statusCode == 200) {
        final data = jsonDecode(utf8.decode(readyResp.bodyBytes)) as Map<String, dynamic>;
        final checks = (data['checks'] as Map?)?.cast<String, dynamic>() ?? const {};
        final dbCheck = (checks['database'] as Map?)?.cast<String, dynamic>() ?? const {};
        final chromaCheck = (checks['chroma'] as Map?)?.cast<String, dynamic>() ?? const {};
        final chromaCount = chromaCheck['doc_count'] ?? data['chroma_count'];
        return BackendHealth(
          isHealthy: data['status'] == 'ready',
          databaseOk: dbCheck['ok'] == true || data['database_ok'] == true,
          chromaOk: chromaCheck['ok'] == true || data['chroma_ok'] == true,
          collectionCount: chromaCount is num ? chromaCount.toInt() : 0,
        );
      }

      return const BackendHealth(
        isHealthy: true,
        databaseOk: false,
        chromaOk: false,
        collectionCount: 0,
      );
    } catch (error) {
      return BackendHealth(
        isHealthy: false,
        databaseOk: false,
        chromaOk: false,
        collectionCount: 0,
        errorMessage: error.toString(),
      );
    }
  }

  Future<RegionMeta> fetchRegions() async {
    return RegionMeta.fromJson(await _getJson('/meta/regions'));
  }

  Future<List<String>> fetchNeighborhoods(String province, String district) async {
    final data = await _getJson('/meta/neighborhoods', {
      'province': province,
      'district': district,
    });
    return ((data['neighborhoods'] as List?) ?? const [])
        .map((e) => e.toString())
        .toList();
  }

  Future<ReverseGeocodeResult> reverseGeocode(double lat, double lng) async {
    final data = await _getJson('/meta/reverse-geocode', {
      'lat': lat.toString(),
      'lng': lng.toString(),
    });
    return ReverseGeocodeResult.fromJson(data);
  }

  Future<RegionSchedule> fetchSchedule(RegionSelection region) async {
    final params = <String, String>{};
    if (region.province.isNotEmpty) params['province'] = region.province;
    if (region.district.isNotEmpty) params['district'] = region.district;
    if (region.neighborhood.isNotEmpty && region.neighborhood != '전체') {
      params['neighborhood'] = region.neighborhood;
    }
    return RegionSchedule.fromJson(await _getJson('/schedule', params));
  }

  Stream<SseChatEvent> _parseSseResponse(http.StreamedResponse streamed) async* {
    if (streamed.statusCode >= 400) {
      final errBody = await streamed.stream.bytesToString();
      throw Exception('API 요청 실패 (${streamed.statusCode}): $errBody');
    }

    var currentEvent = '';
    final lines = streamed.stream
        .transform(utf8.decoder)
        .transform(const LineSplitter());

    await for (final rawLine in lines) {
      final line = rawLine.trim();
      if (line.isEmpty) {
        currentEvent = '';
        continue;
      }
      if (line.startsWith('event:')) {
        currentEvent = line.substring(6).trim();
      } else if (line.startsWith('data:')) {
        final payloadText = line.substring(5).trim();
        if (payloadText.isEmpty) continue;
        final payload = jsonDecode(payloadText) as Map<String, dynamic>;
        if (currentEvent == 'status') {
          var label = (payload['label'] ?? '').toString().trim();
          if (payload['node'] == 'retrieve_docs' && payload['doc_count'] != null) {
            label = '$label (${payload['doc_count']}건)';
          }
          if (label.isNotEmpty) {
            yield SseChatEvent(statusLabel: label);
          }
        } else if (currentEvent == 'answer') {
          yield SseChatEvent(answer: DisposalAnswer.fromJson(payload));
        } else if (currentEvent == 'error') {
          yield SseChatEvent(
            errorDetail: (payload['detail'] ?? '스트리밍 오류가 발생했습니다.').toString(),
          );
        }
      }
    }
  }

  Stream<SseChatEvent> streamChat({
    required String query,
    String? region,
    String? sessionId,
    String lang = 'auto',
    List<Map<String, String>> history = const [],
  }) async* {
    final request = http.Request('POST', _uri('/chat/stream'))
      ..headers.addAll(
        _headers({
          'Content-Type': 'application/json',
          'Accept': 'text/event-stream',
        }),
      )
      ..body = jsonEncode({
        'query': query,
        if (region != null && region.trim().isNotEmpty) 'region': region.trim(),
        if (sessionId != null && sessionId.trim().isNotEmpty) 'session_id': sessionId.trim(),
        'lang': lang,
        'history': history,
      });

    final streamed = await _client.send(request).timeout(const Duration(seconds: 60));
    yield* _parseSseResponse(streamed);
  }

  Stream<SseChatEvent> streamVisionChat({
    required String query,
    required Uint8List imageBytes,
    required String filename,
    String? region,
    String? sessionId,
    String lang = 'auto',
    List<Map<String, String>> history = const [],
  }) async* {
    final req = http.MultipartRequest('POST', _uri('/chat/vision/stream'))
      ..headers.addAll(_headers())
      ..fields['query'] = query
      ..fields['lang'] = lang;
    if (region != null && region.trim().isNotEmpty) {
      req.fields['region'] = region.trim();
    }
    if (sessionId != null && sessionId.trim().isNotEmpty) {
      req.fields['session_id'] = sessionId.trim();
    }
    if (history.isNotEmpty) {
      req.fields['history'] = jsonEncode(history);
    }
    req.files.add(
      http.MultipartFile.fromBytes('file', imageBytes, filename: filename),
    );
    final streamed = await _client.send(req).timeout(const Duration(seconds: 75));
    yield* _parseSseResponse(streamed);
  }

  Future<void> submitFeedback({
    required String query,
    required String rating,
    String? sessionId,
    String answerSummary = '',
    String? region,
    bool isFallback = false,
  }) async {
    final resp = await _client
        .post(
          _uri('/feedback'),
          headers: _headers({'Content-Type': 'application/json'}),
          body: jsonEncode({
            'query': query,
            'rating': rating,
            'session_id': ?sessionId,
            'answer_summary': answerSummary,
            if (region != null && region.isNotEmpty) 'region': region,
            'is_fallback': isFallback,
          }),
        )
        .timeout(const Duration(seconds: 10));
    if (resp.statusCode >= 400) {
      throw Exception('피드백 저장 실패 (${resp.statusCode})');
    }
  }

  Future<List<SessionSummary>> listSessions({String query = ''}) async {
    final params = <String, String>{'limit': '25'};
    if (query.trim().isNotEmpty) params['query'] = query.trim();
    final data = await _getJson('/sessions', params);
    return ((data['items'] as List?) ?? const [])
        .whereType<Map>()
        .map((e) => SessionSummary.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<List<ChatHistoryEntry>> listSessionHistory(String sessionId) async {
    final data = await _getJson('/history', {
      'session_id': sessionId,
      'limit': '100',
    });
    final items = ((data['items'] as List?) ?? const [])
        .whereType<Map>()
        .map((e) => ChatHistoryEntry.fromJson(Map<String, dynamic>.from(e)))
        .toList();
    return items.reversed.toList();
  }

  Future<void> renameSession(String sessionId, String title) async {
    final resp = await _client
        .patch(
          _uri('/sessions/$sessionId'),
          headers: _headers({'Content-Type': 'application/json'}),
          body: jsonEncode({'title': title}),
        )
        .timeout(const Duration(seconds: 10));
    if (resp.statusCode >= 400) {
      throw Exception('대화 제목 수정 실패 (${resp.statusCode})');
    }
  }

  Future<void> deleteSession(String sessionId) async {
    final resp = await _client
        .delete(_uri('/sessions/$sessionId'), headers: _headers())
        .timeout(const Duration(seconds: 10));
    if (resp.statusCode >= 400) {
      throw Exception('세션 삭제 실패 (${resp.statusCode})');
    }
  }

  Future<CustomRulesData> getCustomRules(String sessionId) async {
    return CustomRulesData.fromJson(await _getJson('/sessions/$sessionId/custom-rules'));
  }

  Future<CustomRulesData> saveCustomRules({
    required String sessionId,
    required String rawText,
    String? spaceName,
  }) async {
    final resp = await _client
        .post(
          _uri('/sessions/$sessionId/custom-rules'),
          headers: _headers({'Content-Type': 'application/json'}),
          body: jsonEncode({
            if (spaceName != null && spaceName.trim().isNotEmpty) 'space_name': spaceName.trim(),
            'raw_text': rawText,
          }),
        )
        .timeout(const Duration(seconds: 10));
    if (resp.statusCode >= 400) {
      throw Exception('커스텀 규칙 저장 실패 (${resp.statusCode})');
    }
    return CustomRulesData.fromJson(jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>);
  }

  Future<void> clearCustomRules(String sessionId) async {
    await _client
        .delete(_uri('/sessions/$sessionId/custom-rules'), headers: _headers())
        .timeout(const Duration(seconds: 10));
  }

  Future<AuthTokenResult> registerLocal({
    required String email,
    required String password,
    String nickname = '',
  }) async {
    final data = await _postJson('/auth/register', {
      'email': email.trim(),
      'password': password,
      'nickname': nickname.trim(),
    });
    return AuthTokenResult.fromJson(data);
  }

  Future<AuthTokenResult> loginLocal({
    required String email,
    required String password,
  }) async {
    final data = await _postJson('/auth/login', {
      'email': email.trim(),
      'password': password,
    });
    return AuthTokenResult.fromJson(data);
  }

  Future<AuthUser> fetchCurrentUser() async {
    return AuthUser.fromJson(await _getJson('/auth/me'));
  }

  Future<AuthUser> updateUserPreferences({
    String? nickname,
    String? province,
    String? district,
    String? neighborhood,
    String? customSpaceName,
    List<String>? customRules,
  }) async {
    final body = <String, dynamic>{};
    if (nickname != null) body['nickname'] = nickname;
    if (province != null) body['province'] = province;
    if (district != null) body['district'] = district;
    if (neighborhood != null) body['neighborhood'] = neighborhood;
    if (customSpaceName != null) body['custom_space_name'] = customSpaceName;
    if (customRules != null) body['custom_rules'] = customRules;
    return AuthUser.fromJson(await _patchJson('/auth/me/preferences', body));
  }

  Future<int> claimGuestSessions(List<String> sessionIds) async {
    final data = await _postJson('/auth/sessions/claim', {'session_ids': sessionIds});
    return (data['claimed_count'] as num?)?.toInt() ?? 0;
  }

  Future<KakaoLoginStartResult> startKakaoLogin() async {
    return KakaoLoginStartResult.fromJson(await _postJson('/auth/kakao/start', const {}));
  }

  Future<KakaoLoginStartResult> startKakaoLink() async {
    return KakaoLoginStartResult.fromJson(await _postJson('/auth/kakao/link/start', const {}));
  }

  Future<AuthUser> unlinkKakaoAccount() async {
    final resp = await _client
        .delete(_uri('/auth/kakao/link'), headers: _headers())
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode >= 400) {
      throw Exception(_extractErrorDetail(resp, '카카오 연동 해제 실패'));
    }
    return AuthUser.fromJson(jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>);
  }

  Future<KakaoLoginStatusResult> checkKakaoLoginStatus(String state) async {
    return KakaoLoginStatusResult.fromJson(await _getJson('/auth/kakao/status/$state'));
  }

  Future<NearbyCollectionResult> fetchNearbyCollectionPoints({
    String? category,
    double? lat,
    double? lng,
    String? region,
    String? dong,
    int radiusM = 2000,
    int limit = 50,
    String lang = 'ko',
  }) async {
    final params = <String, String>{
      'radius_m': '$radiusM',
      'limit': '$limit',
      'lang': lang,
    };
    if (category != null && category != '전체' && category.isNotEmpty) {
      params['category'] = category;
    }
    if (lat != null && lng != null) {
      params['lat'] = '$lat';
      params['lng'] = '$lng';
    }
    if (region != null && region.isNotEmpty) params['region'] = region;
    if (dong != null && dong.isNotEmpty && dong != '전체') params['dong'] = dong;

    return NearbyCollectionResult.fromJson(await _getJson('/collection-points/nearby', params));
  }

  Future<int> importCollectionPointsCsv({
    required Uint8List bytes,
    required String filename,
    String? defaultCategory,
  }) async {
    final req = http.MultipartRequest('POST', _uri('/collection-points/import'));
    if (defaultCategory != null && defaultCategory != '전체') {
      req.fields['default_category'] = defaultCategory;
    }
    req.files.add(http.MultipartFile.fromBytes('file', bytes, filename: filename));
    final streamed = await _client.send(req).timeout(const Duration(seconds: 30));
    final body = await streamed.stream.bytesToString();
    if (streamed.statusCode >= 400) {
      throw Exception('CSV 임포트 실패 (${streamed.statusCode}): $body');
    }
    final data = jsonDecode(body) as Map<String, dynamic>;
    return (data['imported_count'] as num?)?.toInt() ?? 0;
  }

  Future<({List<String> categories, List<CatalogItem> items})> fetchCatalogItems({
    String? category,
    String query = '',
    int limit = 250,
  }) async {
    final params = <String, String>{'limit': '$limit'};
    if (category != null && category.isNotEmpty) params['category'] = category;
    if (query.isNotEmpty) params['query'] = query;
    final data = await _getJson('/catalog/items', params);
    return (
      categories: ((data['categories'] as List?) ?? const []).map((e) => e.toString()).toList(),
      items: ((data['items'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => CatalogItem.fromJson(Map<String, dynamic>.from(e)))
          .toList(),
    );
  }

  Future<({List<String> groups, List<RecycleMark> marks})> fetchRecycleMarks() async {
    final data = await _getJson('/catalog/marks');
    return (
      groups: ((data['groups'] as List?) ?? const []).map((e) => e.toString()).toList(),
      marks: ((data['marks'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => RecycleMark.fromJson(Map<String, dynamic>.from(e)))
          .toList(),
    );
  }

  Future<List<FaqItem>> fetchFaqs({String query = ''}) async {
    final params = <String, String>{'limit': '100'};
    if (query.trim().isNotEmpty) params['query'] = query.trim();
    final data = await _getJson('/catalog/faqs', params);
    return ((data['faqs'] as List?) ?? const [])
        .whereType<Map>()
        .map((e) => FaqItem.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<AdminMetrics> fetchAdminMetrics() async {
    final extra = adminApiKey.trim().isNotEmpty
        ? <String, String>{'X-Admin-Key': adminApiKey.trim()}
        : null;
    return AdminMetrics.fromJson(await _getJson('/admin/metrics', null, extra));
  }

  Future<EvaluationSummary> fetchEvaluationSummary() async {
    return EvaluationSummary.fromJson(await _getJson('/catalog/evaluation'));
  }
}
