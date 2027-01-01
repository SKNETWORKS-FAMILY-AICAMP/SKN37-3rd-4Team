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

  Map<String, String>? _adminHeaders() {
    return adminApiKey.trim().isNotEmpty
        ? <String, String>{'X-Admin-Key': adminApiKey.trim()}
        : null;
  }

  Future<Map<String, dynamic>> _patchJson(
    String path,
    Map<String, dynamic> body, [
    Map<String, String>? extraHeaders,
  ]) async {
    final headers = <String, String>{'Content-Type': 'application/json'};
    if (extraHeaders != null) headers.addAll(extraHeaders);
    final resp = await _client
        .patch(
          _uri(path),
          headers: _headers(headers),
          body: jsonEncode(body),
        )
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode >= 400) {
      throw Exception(_extractErrorDetail(resp, 'PATCH $path 실패'));
    }
    return jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> _putJson(
    String path,
    Map<String, dynamic> body, [
    Map<String, String>? extraHeaders,
  ]) async {
    final headers = <String, String>{'Content-Type': 'application/json'};
    if (extraHeaders != null) headers.addAll(extraHeaders);
    final resp = await _client
        .put(
          _uri(path),
          headers: _headers(headers),
          body: jsonEncode(body),
        )
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode >= 400) {
      throw Exception(_extractErrorDetail(resp, 'PUT $path 실패'));
    }
    return jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>;
  }

  Future<void> _deleteRequest(
    String path, [
    Map<String, String>? extraHeaders,
  ]) async {
    final resp = await _client
        .delete(_uri(path), headers: _headers(extraHeaders))
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode >= 400) {
      throw Exception(_extractErrorDetail(resp, 'DELETE $path 실패'));
    }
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
    bool includeExternal = false,
    String lang = 'ko',
  }) async {
    final params = <String, String>{
      'radius_m': '$radiusM',
      'limit': '$limit',
      'include_external': includeExternal ? 'true' : 'false',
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
    return AdminMetrics.fromJson(
      await _getJson('/admin/metrics', null, _adminHeaders()),
    );
  }

  Future<EvaluationSummary> fetchEvaluationSummary() async {
    return EvaluationSummary.fromJson(await _getJson('/catalog/evaluation'));
  }

  // ────────────────────────────── 공유 공간 & 인증 ──────────────────────────────

  Future<List<SharedSpace>> fetchNearbySpaces({
    double? lat,
    double? lng,
    String query = '',
    String? province,
    String? district,
    int radiusM = 3000,
    bool verifiedFirst = true,
  }) async {
    final params = <String, String>{
      'radius_m': '$radiusM',
      'verified_first': verifiedFirst ? 'true' : 'false',
    };
    if (lat != null && lng != null) {
      params['lat'] = '$lat';
      params['lng'] = '$lng';
    }
    if (query.trim().isNotEmpty) params['q'] = query.trim();
    if (province != null && province.trim().isNotEmpty) {
      params['province'] = province.trim();
    }
    if (district != null && district.trim().isNotEmpty) {
      params['district'] = district.trim();
    }
    final data = await _getJson('/spaces/nearby', params);
    return ((data['items'] as List?) ?? const [])
        .whereType<Map>()
        .map((e) => SharedSpace.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<SharedSpace> fetchSpaceByQr(String qrToken) async {
    final token = Uri.encodeComponent(qrToken.trim());
    return SharedSpace.fromJson(await _getJson('/spaces/by-qr/$token'));
  }

  Future<SharedSpace> fetchSpaceDetail(int spaceId) async {
    return SharedSpace.fromJson(await _getJson('/spaces/$spaceId'));
  }

  Future<SharedSpace> createSharedSpace({
    required String name,
    required String spaceType,
    required String address,
    required String province,
    required String district,
    String? neighborhood,
    double? lat,
    double? lng,
    required List<String> rules,
  }) async {
    final data = await _postJson('/spaces', {
      'name': name.trim(),
      'space_type': spaceType,
      'address': address.trim(),
      'province': province.trim(),
      'district': district.trim(),
      if (neighborhood != null && neighborhood.trim().isNotEmpty)
        'neighborhood': neighborhood.trim(),
      'lat': ?lat,
      'lng': ?lng,
      'rules': rules,
    });
    return SharedSpace.fromJson(data);
  }

  Future<SharedSpace> updateSharedSpace(
    int spaceId, {
    String? name,
    String? spaceType,
    String? address,
    String? province,
    String? district,
    String? neighborhood,
    double? lat,
    double? lng,
    List<String>? rules,
  }) async {
    final body = <String, dynamic>{};
    if (name != null) body['name'] = name.trim();
    if (spaceType != null) body['space_type'] = spaceType;
    if (address != null) body['address'] = address.trim();
    if (province != null) body['province'] = province.trim();
    if (district != null) body['district'] = district.trim();
    if (neighborhood != null) body['neighborhood'] = neighborhood.trim();
    if (lat != null) body['lat'] = lat;
    if (lng != null) body['lng'] = lng;
    if (rules != null) body['rules'] = rules;
    return SharedSpace.fromJson(await _putJson('/spaces/$spaceId', body));
  }

  Future<void> deleteSharedSpace(int spaceId) async {
    await _deleteRequest('/spaces/$spaceId');
  }

  Future<PosterRuleExtractResult> extractRulesFromPoster({
    required Uint8List imageBytes,
    required String filename,
  }) async {
    final req = http.MultipartRequest('POST', _uri('/spaces/extract-rules'))
      ..headers.addAll(_headers());
    req.files.add(
      http.MultipartFile.fromBytes('image', imageBytes, filename: filename),
    );
    final streamed = await _client.send(req).timeout(const Duration(seconds: 60));
    final body = await streamed.stream.bytesToString();
    if (streamed.statusCode >= 400) {
      throw Exception('안내문 AI 추출 실패 (${streamed.statusCode}): $body');
    }
    return PosterRuleExtractResult.fromJson(
      jsonDecode(body) as Map<String, dynamic>,
    );
  }

  Future<EmailVerificationStart> requestSpaceEmailVerification(
    int spaceId,
    String email,
  ) async {
    final data = await _postJson(
      '/spaces/$spaceId/verify/email/request',
      {'email': email.trim()},
    );
    return EmailVerificationStart.fromJson(data);
  }

  Future<SharedSpace> confirmSpaceEmailVerification(
    int spaceId,
    String code,
  ) async {
    final data = await _postJson(
      '/spaces/$spaceId/verify/email/confirm',
      {'code': code.trim()},
    );
    return SharedSpace.fromJson(data);
  }

  Future<SharedSpace> submitSpaceEvidenceVerification(
    int spaceId, {
    required String evidenceNote,
    String? evidenceImageB64,
  }) async {
    final data = await _postJson('/spaces/$spaceId/verify/evidence', {
      'evidence_note': evidenceNote.trim(),
      if (evidenceImageB64 != null && evidenceImageB64.isNotEmpty)
        'evidence_image_b64': evidenceImageB64,
    });
    return SharedSpace.fromJson(data);
  }

  Future<List<SharedSpace>> fetchMyManagedSpaces() async {
    final data = await _getJson('/me/managed-spaces');
    return ((data['items'] as List?) ?? const [])
        .whereType<Map>()
        .map((e) => SharedSpace.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<SpaceReport> submitSpaceReport(int spaceId, String message) async {
    final data = await _postJson('/spaces/$spaceId/reports', {
      'message': message.trim(),
    });
    return SpaceReport.fromJson(data);
  }

  Future<List<SpaceReport>> fetchSpaceReports(int spaceId) async {
    final data = await _getJson('/spaces/$spaceId/reports');
    return ((data['items'] as List?) ?? const [])
        .whereType<Map>()
        .map((e) => SpaceReport.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<SpaceReport> resolveSpaceReport(
    int spaceId,
    int reportId, {
    String status = 'resolved',
    String? managerNote,
  }) async {
    final data = await _patchJson('/spaces/$spaceId/reports/$reportId', {
      'status': status,
      if (managerNote != null && managerNote.trim().isNotEmpty)
        'manager_note': managerNote.trim(),
    });
    return SpaceReport.fromJson(data);
  }

  // ────────────────────────────── 내 공간 & 설정 ──────────────────────────────

  Future<({int? activeUserSpaceId, List<UserSpace> items})> fetchMySpaces() async {
    final data = await _getJson('/me/spaces');
    return (
      activeUserSpaceId: (data['active_user_space_id'] as num?)?.toInt(),
      items: ((data['items'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => UserSpace.fromJson(Map<String, dynamic>.from(e)))
          .toList(),
    );
  }

  Future<UserSpace> addMySpace({
    required String label,
    int? spaceId,
    String? customSpaceName,
    List<String> customRules = const [],
    String? province,
    String? district,
    String? neighborhood,
    double? lat,
    double? lng,
    bool activate = true,
  }) async {
    final data = await _postJson('/me/spaces', {
      'label': label.trim(),
      'space_id': ?spaceId,
      if (customSpaceName != null && customSpaceName.trim().isNotEmpty)
        'custom_space_name': customSpaceName.trim(),
      'custom_rules': customRules,
      if (province != null && province.trim().isNotEmpty)
        'province': province.trim(),
      if (district != null && district.trim().isNotEmpty)
        'district': district.trim(),
      if (neighborhood != null && neighborhood.trim().isNotEmpty)
        'neighborhood': neighborhood.trim(),
      'lat': ?lat,
      'lng': ?lng,
      'activate': activate,
    });
    return UserSpace.fromJson(data);
  }

  Future<UserSpace> updateMySpace(
    int userSpaceId, {
    String? label,
    String? customSpaceName,
    List<String>? customRules,
    String? province,
    String? district,
    String? neighborhood,
  }) async {
    final body = <String, dynamic>{};
    if (label != null) body['label'] = label.trim();
    if (customSpaceName != null) body['custom_space_name'] = customSpaceName.trim();
    if (customRules != null) body['custom_rules'] = customRules;
    if (province != null) body['province'] = province.trim();
    if (district != null) body['district'] = district.trim();
    if (neighborhood != null) body['neighborhood'] = neighborhood.trim();
    return UserSpace.fromJson(await _patchJson('/me/spaces/$userSpaceId', body));
  }

  Future<UserSpace> activateMySpace(int userSpaceId) async {
    final data = await _postJson('/me/spaces/$userSpaceId/activate', const {});
    return UserSpace.fromJson(data);
  }

  Future<void> deleteMySpace(int userSpaceId) async {
    await _deleteRequest('/me/spaces/$userSpaceId');
  }

  Future<SessionActiveSpaceResult> setSessionActiveSpace(
    String sessionId,
    int? spaceId,
  ) async {
    final data = await _postJson('/sessions/$sessionId/active-space', {
      'space_id': spaceId,
    });
    return SessionActiveSpaceResult.fromJson(data);
  }

  Future<UserAppSettings> fetchUserSettings() async {
    return UserAppSettings.fromJson(await _getJson('/me/settings'));
  }

  Future<UserAppSettings> updateUserSettings({
    bool? scheduleNotifyEnabled,
    String? scheduleNotifyTime,
    List<String>? scheduleNotifyItems,
    bool? spaceUpdateNotifyEnabled,
    bool? gpsAutoSwitchSuggest,
    bool? managerNotifyEnabled,
    String? defaultLanguage,
  }) async {
    final body = <String, dynamic>{};
    if (scheduleNotifyEnabled != null) {
      body['schedule_notify_enabled'] = scheduleNotifyEnabled;
    }
    if (scheduleNotifyTime != null) {
      body['schedule_notify_time'] = scheduleNotifyTime;
    }
    if (scheduleNotifyItems != null) {
      body['schedule_notify_items'] = scheduleNotifyItems;
    }
    if (spaceUpdateNotifyEnabled != null) {
      body['space_update_notify_enabled'] = spaceUpdateNotifyEnabled;
    }
    if (gpsAutoSwitchSuggest != null) {
      body['gps_auto_switch_suggest'] = gpsAutoSwitchSuggest;
    }
    if (managerNotifyEnabled != null) {
      body['manager_notify_enabled'] = managerNotifyEnabled;
    }
    if (defaultLanguage != null) {
      body['default_language'] = defaultLanguage;
    }
    return UserAppSettings.fromJson(await _putJson('/me/settings', body));
  }

  // ────────────────────────────── 분리수거 팁 ──────────────────────────────

  Future<RecyclingTip> fetchRandomTip({
    String spaceType = 'common',
    List<int> excludeIds = const [],
  }) async {
    final params = <String, String>{'space_type': spaceType};
    if (excludeIds.isNotEmpty) {
      params['exclude_ids'] = excludeIds.join(',');
    }
    return RecyclingTip.fromJson(await _getJson('/tips/random', params));
  }

  Future<List<RecyclingTip>> adminListTips({
    String? category,
    bool includeInactive = true,
  }) async {
    final params = <String, String>{
      'include_inactive': includeInactive ? 'true' : 'false',
    };
    if (category != null && category.isNotEmpty) params['category'] = category;
    final data = await _getJson('/admin/tips', params, _adminHeaders());
    return ((data['items'] as List?) ?? const [])
        .whereType<Map>()
        .map((e) => RecyclingTip.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }

  Future<RecyclingTip> adminCreateTip({
    required String category,
    required String title,
    required String body,
    String? tag,
    bool isActive = true,
  }) async {
    final headers = <String, String>{'Content-Type': 'application/json'};
    final admin = _adminHeaders();
    if (admin != null) headers.addAll(admin);
    final resp = await _client
        .post(
          _uri('/admin/tips'),
          headers: _headers(headers),
          body: jsonEncode({
            'category': category,
            'title': title.trim(),
            'body': body.trim(),
            if (tag != null && tag.trim().isNotEmpty) 'tag': tag.trim(),
            'is_active': isActive,
          }),
        )
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode >= 400) {
      throw Exception(_extractErrorDetail(resp, '팁 등록 실패'));
    }
    return RecyclingTip.fromJson(
      jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>,
    );
  }

  Future<RecyclingTip> adminUpdateTip(
    int tipId, {
    String? category,
    String? title,
    String? body,
    String? tag,
    bool? isActive,
  }) async {
    final payload = <String, dynamic>{};
    if (category != null) payload['category'] = category;
    if (title != null) payload['title'] = title.trim();
    if (body != null) payload['body'] = body.trim();
    if (tag != null) payload['tag'] = tag.trim();
    if (isActive != null) payload['is_active'] = isActive;
    return RecyclingTip.fromJson(
      await _putJson('/admin/tips/$tipId', payload, _adminHeaders()),
    );
  }

  Future<void> adminDeleteTip(int tipId) async {
    await _deleteRequest('/admin/tips/$tipId', _adminHeaders());
  }

  // ────────────────────────────── 고객문의 ──────────────────────────────

  Future<CustomerInquiry> submitInquiry({
    required String category,
    required String title,
    required String content,
    String? appVersion,
    String? deviceInfo,
  }) async {
    final data = await _postJson('/inquiries', {
      'category': category,
      'title': title.trim(),
      'content': content.trim(),
      if (appVersion != null && appVersion.trim().isNotEmpty)
        'app_version': appVersion.trim(),
      if (deviceInfo != null && deviceInfo.trim().isNotEmpty)
        'device_info': deviceInfo.trim(),
    });
    return CustomerInquiry.fromJson(data);
  }

  Future<InquiryListResult> fetchMyInquiries() async {
    return InquiryListResult.fromJson(await _getJson('/me/inquiries'));
  }

  Future<InquiryListResult> adminListInquiries({String? status}) async {
    final params = <String, String>{};
    if (status != null && status.isNotEmpty) params['status'] = status;
    return InquiryListResult.fromJson(
      await _getJson('/admin/inquiries', params, _adminHeaders()),
    );
  }

  Future<CustomerInquiry> adminUpdateInquiry(
    int inquiryId, {
    String? status,
    String? adminReply,
  }) async {
    final body = <String, dynamic>{};
    if (status != null) body['status'] = status;
    if (adminReply != null) body['admin_reply'] = adminReply.trim();
    return CustomerInquiry.fromJson(
      await _patchJson('/admin/inquiries/$inquiryId', body, _adminHeaders()),
    );
  }

  // ────────────────────────────── 관리자 공간 인증 심사 ──────────────────────────────

  Future<AdminVerificationListResult> adminListSpaceVerifications({
    String? status,
  }) async {
    final params = <String, String>{};
    if (status != null && status.isNotEmpty) params['status'] = status;
    return AdminVerificationListResult.fromJson(
      await _getJson('/admin/spaces/verifications', params, _adminHeaders()),
    );
  }

  Future<SharedSpace> adminReviewSpaceVerification(
    int spaceId, {
    required bool approve,
    String? rejectionReason,
  }) async {
    final headers = <String, String>{'Content-Type': 'application/json'};
    final admin = _adminHeaders();
    if (admin != null) headers.addAll(admin);
    final resp = await _client
        .post(
          _uri('/admin/spaces/$spaceId/verify'),
          headers: _headers(headers),
          body: jsonEncode({
            'approve': approve,
            if (rejectionReason != null && rejectionReason.trim().isNotEmpty)
              'rejection_reason': rejectionReason.trim(),
          }),
        )
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode >= 400) {
      throw Exception(_extractErrorDetail(resp, '공간 인증 심사 실패'));
    }
    return SharedSpace.fromJson(
      jsonDecode(utf8.decode(resp.bodyBytes)) as Map<String, dynamic>,
    );
  }

  // ────────────────────────────── 인앱 알림 센터 ──────────────────────────────

  Future<NotificationListResult> fetchMyNotifications({int limit = 50}) async {
    return NotificationListResult.fromJson(
      await _getJson('/me/notifications', {'limit': '$limit'}),
    );
  }

  Future<AppNotification> markNotificationRead(int notificationId) async {
    return AppNotification.fromJson(
      await _patchJson('/me/notifications/$notificationId/read', const {}),
    );
  }

  Future<int> markAllNotificationsRead() async {
    final data = await _postJson('/me/notifications/read-all', const {});
    return (data['updated_count'] as num?)?.toInt() ?? 0;
  }

  Future<void> deleteNotification(int notificationId) async {
    await _deleteRequest('/me/notifications/$notificationId');
  }
}
