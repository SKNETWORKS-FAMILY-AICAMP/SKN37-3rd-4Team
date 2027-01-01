export 'space_models.dart';

class BackendHealth {
  const BackendHealth({
    required this.isHealthy,
    required this.databaseOk,
    required this.chromaOk,
    required this.collectionCount,
    this.errorMessage,
  });

  final bool isHealthy;
  final bool databaseOk;
  final bool chromaOk;
  final int collectionCount;
  final String? errorMessage;
}

class RegionSelection {
  const RegionSelection({
    this.province = '',
    this.district = '',
    this.neighborhood = '',
  });

  final String province;
  final String district;
  final String neighborhood;

  String get regionText =>
      [province, district].where((e) => e.trim().isNotEmpty).join(' ').trim();

  String get displayLabel {
    if (neighborhood.trim().isNotEmpty && neighborhood != '전체') {
      return neighborhood;
    }
    if (district.trim().isNotEmpty) return district;
    if (province.trim().isNotEmpty) return province;
    return '지역 설정';
  }
}

class RegionMeta {
  const RegionMeta({
    required this.sidoMap,
    required this.regions,
  });

  factory RegionMeta.fromJson(Map<String, dynamic> json) {
    final rawMap = (json['sido_map'] as Map?)?.cast<String, dynamic>() ?? const {};
    final parsed = <String, List<String>>{};
    for (final entry in rawMap.entries) {
      parsed[entry.key] =
          ((entry.value as List?) ?? const []).map((e) => e.toString()).toList();
    }
    return RegionMeta(
      sidoMap: parsed,
      regions: ((json['regions'] as List?) ?? const []).map((e) => e.toString()).toList(),
    );
  }

  final Map<String, List<String>> sidoMap;
  final List<String> regions;
}

class ScheduleCategory {
  const ScheduleCategory({
    required this.prefix,
    required this.label,
    required this.today,
    required this.activeNow,
    required this.known,
    this.days,
    this.time,
    this.next,
  });

  factory ScheduleCategory.fromJson(Map<String, dynamic> json) {
    return ScheduleCategory(
      prefix: (json['prefix'] ?? '').toString(),
      label: (json['label'] ?? '').toString(),
      days: json['days']?.toString(),
      time: json['time']?.toString(),
      next: json['next']?.toString(),
      today: json['today'] == true,
      activeNow: json['active_now'] == true,
      known: json['known'] == true,
    );
  }

  final String prefix;
  final String label;
  final String? days;
  final String? time;
  final String? next;
  final bool today;
  final bool activeNow;
  final bool known;
}

class RegionSchedule {
  const RegionSchedule({
    required this.region,
    required this.dateLabel,
    required this.anyKnown,
    required this.needsNeighborhood,
    required this.categories,
    required this.nonCollectionDays,
    required this.departments,
    required this.source,
  });

  factory RegionSchedule.fromJson(Map<String, dynamic> json) {
    return RegionSchedule(
      region: (json['region'] ?? '').toString(),
      dateLabel: (json['date_label'] ?? '').toString(),
      anyKnown: json['any_known'] == true,
      needsNeighborhood: json['needs_neighborhood'] == true,
      categories: ((json['categories'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => ScheduleCategory.fromJson(Map<String, dynamic>.from(e)))
          .toList(),
      nonCollectionDays: ((json['non_collection_days'] as List?) ?? const [])
          .map((e) => e.toString())
          .toList(),
      departments: ((json['departments'] as List?) ?? const [])
          .map((e) => e.toString())
          .toList(),
      source: (json['source'] ?? '').toString(),
    );
  }

  final String region;
  final String dateLabel;
  final bool anyKnown;
  final bool needsNeighborhood;
  final List<ScheduleCategory> categories;
  final List<String> nonCollectionDays;
  final List<String> departments;
  final String source;
}

class CitationItem {
  const CitationItem({
    required this.docId,
    required this.title,
    required this.sourceType,
  });

  factory CitationItem.fromJson(Map<String, dynamic> json) {
    return CitationItem(
      docId: (json['doc_id'] ?? '').toString(),
      title: (json['title'] ?? '').toString(),
      sourceType: (json['source_type'] ?? '').toString(),
    );
  }

  final String docId;
  final String title;
  final String sourceType;
}

class DisposalAnswer {
  const DisposalAnswer({
    required this.item,
    required this.disposalCategory,
    required this.steps,
    required this.warnings,
    required this.citations,
    required this.isFallback,
    this.localOrFacilityNote,
  });

  factory DisposalAnswer.fromJson(Map<String, dynamic> json) {
    return DisposalAnswer(
      item: (json['item'] ?? '').toString(),
      disposalCategory: (json['disposal_category'] ?? '').toString(),
      steps: ((json['steps'] as List?) ?? const []).map((e) => e.toString()).toList(),
      warnings: ((json['warnings'] as List?) ?? const []).map((e) => e.toString()).toList(),
      localOrFacilityNote: json['local_or_facility_note']?.toString(),
      citations: ((json['citations'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => CitationItem.fromJson(Map<String, dynamic>.from(e)))
          .toList(),
      isFallback: json['is_fallback'] == true,
    );
  }

  final String item;
  final String disposalCategory;
  final List<String> steps;
  final List<String> warnings;
  final String? localOrFacilityNote;
  final List<CitationItem> citations;
  final bool isFallback;

  String get summaryText {
    final buf = StringBuffer('$item · $disposalCategory');
    if (steps.isNotEmpty) {
      buf.write(' | ${steps.first}');
    }
    return buf.toString();
  }
}

class SseChatEvent {
  const SseChatEvent({
    this.statusLabel,
    this.answer,
    this.errorDetail,
  });

  final String? statusLabel;
  final DisposalAnswer? answer;
  final String? errorDetail;
}

class SessionSummary {
  const SessionSummary({
    required this.sessionId,
    required this.title,
    required this.turnCount,
    required this.lastMessagePreview,
    required this.updatedAt,
    this.region,
  });

  factory SessionSummary.fromJson(Map<String, dynamic> json) {
    return SessionSummary(
      sessionId: (json['session_id'] ?? '').toString(),
      title: (json['title'] ?? '').toString(),
      region: json['region']?.toString(),
      turnCount: (json['turn_count'] as num?)?.toInt() ?? 0,
      lastMessagePreview: (json['last_message_preview'] ?? '').toString(),
      updatedAt: (json['updated_at'] ?? '').toString(),
    );
  }

  final String sessionId;
  final String title;
  final String? region;
  final int turnCount;
  final String lastMessagePreview;
  final String updatedAt;
}

class ChatHistoryEntry {
  const ChatHistoryEntry({
    required this.id,
    required this.query,
    required this.disposalCategory,
    required this.isFallback,
    required this.channel,
    this.answer,
  });

  factory ChatHistoryEntry.fromJson(Map<String, dynamic> json) {
    final rawAns = json['answer'];
    return ChatHistoryEntry(
      id: (json['id'] as num?)?.toInt() ?? 0,
      query: (json['query'] ?? '').toString(),
      disposalCategory: (json['disposal_category'] ?? '').toString(),
      isFallback: json['is_fallback'] == true,
      channel: (json['channel'] ?? 'chat').toString(),
      answer: rawAns is Map
          ? DisposalAnswer.fromJson(Map<String, dynamic>.from(rawAns))
          : null,
    );
  }

  final int id;
  final String query;
  final String disposalCategory;
  final bool isFallback;
  final String channel;
  final DisposalAnswer? answer;
}

class CustomRulesData {
  const CustomRulesData({
    required this.sessionId,
    required this.rules,
    this.spaceName,
  });

  factory CustomRulesData.fromJson(Map<String, dynamic> json) {
    return CustomRulesData(
      sessionId: (json['session_id'] ?? '').toString(),
      spaceName: json['space_name']?.toString(),
      rules: ((json['rules'] as List?) ?? const []).map((e) => e.toString()).toList(),
    );
  }

  final String sessionId;
  final String? spaceName;
  final List<String> rules;
}

class CollectionPoint {
  const CollectionPoint({
    required this.category,
    required this.name,
    required this.address,
    required this.source,
    required this.mapUrl,
    this.id,
    this.lat,
    this.lng,
    this.distanceM,
    this.operatingHours,
    this.phone,
    this.note,
  });

  factory CollectionPoint.fromJson(Map<String, dynamic> json) {
    return CollectionPoint(
      id: (json['id'] as num?)?.toInt(),
      category: (json['category'] ?? '').toString(),
      name: (json['name'] ?? '').toString(),
      address: (json['address'] ?? '').toString(),
      lat: (json['lat'] as num?)?.toDouble(),
      lng: (json['lng'] as num?)?.toDouble(),
      distanceM: (json['distance_m'] as num?)?.toInt(),
      operatingHours: json['operating_hours']?.toString(),
      phone: json['phone']?.toString(),
      source: (json['source'] ?? '').toString(),
      note: json['note']?.toString(),
      mapUrl: (json['map_url'] ?? '').toString(),
    );
  }

  final int? id;
  final String category;
  final String name;
  final String address;
  final double? lat;
  final double? lng;
  final int? distanceM;
  final String? operatingHours;
  final String? phone;
  final String source;
  final String? note;
  final String mapUrl;
}

class NearbyCollectionResult {
  const NearbyCollectionResult({
    required this.total,
    required this.items,
    required this.externalApiEnabled,
    required this.sourcesUsed,
    required this.guidance,
    required this.mapSearchUrl,
    this.centerLat,
    this.centerLng,
  });

  factory NearbyCollectionResult.fromJson(Map<String, dynamic> json) {
    final coords = json['resolved_coords'] as Map?;
    return NearbyCollectionResult(
      total: (json['total'] as num?)?.toInt() ?? 0,
      items: ((json['items'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => CollectionPoint.fromJson(Map<String, dynamic>.from(e)))
          .toList(),
      externalApiEnabled: json['external_api_enabled'] == true,
      sourcesUsed: ((json['sources_used'] as List?) ?? const [])
          .map((e) => e.toString())
          .toList(),
      guidance: ((json['guidance'] as List?) ?? const [])
          .map((e) => e.toString())
          .toList(),
      mapSearchUrl: (json['map_search_url'] ?? '').toString(),
      centerLat: (coords?['lat'] as num?)?.toDouble(),
      centerLng: (coords?['lng'] as num?)?.toDouble(),
    );
  }

  final int total;
  final List<CollectionPoint> items;
  final bool externalApiEnabled;
  final List<String> sourcesUsed;
  final List<String> guidance;
  final String mapSearchUrl;
  final double? centerLat;
  final double? centerLng;
}

class CatalogItem {
  const CatalogItem({
    required this.item,
    required this.category,
    required this.categoryPath,
    required this.disposalMethod,
    required this.notice,
    required this.sourceUrl,
    required this.source,
  });

  factory CatalogItem.fromJson(Map<String, dynamic> json) {
    return CatalogItem(
      item: (json['item'] ?? '').toString(),
      category: (json['category'] ?? '').toString(),
      categoryPath: (json['category_path'] ?? '').toString(),
      disposalMethod: (json['disposal_method'] ?? '').toString(),
      notice: (json['notice'] ?? '').toString(),
      sourceUrl: (json['source_url'] ?? '').toString(),
      source: (json['source'] ?? '').toString(),
    );
  }

  final String item;
  final String category;
  final String categoryPath;
  final String disposalMethod;
  final String notice;
  final String sourceUrl;
  final String source;
}

class RecycleMark {
  const RecycleMark({
    required this.group,
    required this.name,
    required this.sampleItems,
    required this.method,
    required this.warnings,
  });

  factory RecycleMark.fromJson(Map<String, dynamic> json) {
    return RecycleMark(
      group: (json['group'] ?? '').toString(),
      name: (json['name'] ?? '').toString(),
      sampleItems: (json['sample_items'] ?? '').toString(),
      method: (json['method'] ?? '').toString(),
      warnings: (json['warnings'] ?? '').toString(),
    );
  }

  final String group;
  final String name;
  final String sampleItems;
  final String method;
  final String warnings;
}

class FaqItem {
  const FaqItem({
    required this.question,
    required this.answer,
    required this.source,
  });

  factory FaqItem.fromJson(Map<String, dynamic> json) {
    return FaqItem(
      question: (json['question'] ?? '').toString(),
      answer: (json['answer'] ?? '').toString(),
      source: (json['source'] ?? '').toString(),
    );
  }

  final String question;
  final String answer;
  final String source;
}

class AdminSessionLog {
  const AdminSessionLog({
    required this.sessionId,
    required this.region,
    required this.turnCount,
    required this.fallbackCount,
    required this.avgElapsedMs,
    required this.estCostUsd,
    required this.estCostKrw,
    required this.firstQuery,
    required this.lastActivityAt,
    required this.turns,
  });

  factory AdminSessionLog.fromJson(Map<String, dynamic> json) {
    return AdminSessionLog(
      sessionId: (json['session_id'] ?? '').toString(),
      region: json['region']?.toString(),
      turnCount: (json['turn_count'] as num?)?.toInt() ?? 0,
      fallbackCount: (json['fallback_count'] as num?)?.toInt() ?? 0,
      avgElapsedMs: (json['avg_elapsed_ms'] as num?)?.toDouble() ?? 0.0,
      estCostUsd: (json['est_cost_usd'] as num?)?.toDouble() ?? 0.0,
      estCostKrw: (json['est_cost_krw'] as num?)?.toDouble() ?? 0.0,
      firstQuery: (json['first_query'] ?? '').toString(),
      lastActivityAt: (json['last_activity_at'] ?? '').toString(),
      turns: ((json['turns'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => Map<String, dynamic>.from(e))
          .toList(),
    );
  }

  final String sessionId;
  final String? region;
  final int turnCount;
  final int fallbackCount;
  final double avgElapsedMs;
  final double estCostUsd;
  final double estCostKrw;
  final String firstQuery;
  final String lastActivityAt;
  final List<Map<String, dynamic>> turns;
}

class AdminMetrics {
  const AdminMetrics({
    required this.totalSessions,
    required this.totalQueries,
    required this.fallbackCount,
    required this.fallbackRate,
    required this.avgElapsedMs,
    required this.helpfulCount,
    required this.unhelpfulCount,
    required this.helpfulRate,
    required this.totalEstCostUsd,
    required this.totalEstCostKrw,
    required this.recentQueries,
    required this.sessionLogs,
  });

  factory AdminMetrics.fromJson(Map<String, dynamic> json) {
    return AdminMetrics(
      totalSessions: (json['total_sessions'] as num?)?.toInt() ?? 0,
      totalQueries: (json['total_queries'] as num?)?.toInt() ?? 0,
      fallbackCount: (json['fallback_count'] as num?)?.toInt() ?? 0,
      fallbackRate: (json['fallback_rate'] as num?)?.toDouble() ?? 0.0,
      avgElapsedMs: (json['avg_elapsed_ms'] as num?)?.toDouble() ?? 0.0,
      helpfulCount: (json['helpful_count'] as num?)?.toInt() ?? 0,
      unhelpfulCount: (json['unhelpful_count'] as num?)?.toInt() ?? 0,
      helpfulRate: (json['helpful_rate'] as num?)?.toDouble() ?? 0.0,
      totalEstCostUsd: (json['total_est_cost_usd'] as num?)?.toDouble() ?? 0.0,
      totalEstCostKrw: (json['total_est_cost_krw'] as num?)?.toDouble() ?? 0.0,
      recentQueries: ((json['recent_queries'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => Map<String, dynamic>.from(e))
          .toList(),
      sessionLogs: ((json['session_logs'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => AdminSessionLog.fromJson(Map<String, dynamic>.from(e)))
          .toList(),
    );
  }

  final int totalSessions;
  final int totalQueries;
  final int fallbackCount;
  final double fallbackRate;
  final double avgElapsedMs;
  final int helpfulCount;
  final int unhelpfulCount;
  final double helpfulRate;
  final double totalEstCostUsd;
  final double totalEstCostKrw;
  final List<Map<String, dynamic>> recentQueries;
  final List<AdminSessionLog> sessionLogs;
}

class EvaluationSummary {
  const EvaluationSummary({
    required this.passed,
    required this.total,
    required this.sampleSeconds,
    required this.cases,
  });

  factory EvaluationSummary.fromJson(Map<String, dynamic> json) {
    return EvaluationSummary(
      passed: (json['passed'] as num?)?.toInt() ?? 0,
      total: (json['total'] as num?)?.toInt() ?? 0,
      sampleSeconds: (json['sample_seconds'] as num?)?.toDouble() ?? 0.0,
      cases: ((json['cases'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => Map<String, dynamic>.from(e))
          .toList(),
    );
  }

  final int passed;
  final int total;
  final double sampleSeconds;
  final List<Map<String, dynamic>> cases;
}

class ReverseGeocodeResult {
  const ReverseGeocodeResult({
    required this.matched,
    required this.province,
    required this.district,
    required this.neighborhood,
    required this.source,
    required this.message,
    this.distanceM,
  });

  factory ReverseGeocodeResult.fromJson(Map<String, dynamic> json) {
    return ReverseGeocodeResult(
      matched: json['matched'] == true,
      province: (json['province'] ?? '').toString(),
      district: (json['district'] ?? '').toString(),
      neighborhood: (json['neighborhood'] ?? '').toString(),
      source: (json['source'] ?? 'none').toString(),
      distanceM: (json['distance_m'] as num?)?.toInt(),
      message: (json['message'] ?? '').toString(),
    );
  }

  final bool matched;
  final String province;
  final String district;
  final String neighborhood;
  final String source;
  final int? distanceM;
  final String message;
}

class AuthUser {
  const AuthUser({
    required this.id,
    required this.provider,
    required this.nickname,
    this.kakaoLinked = false,
    this.hasPassword = false,
    this.email,
    this.avatarUrl,
    this.province,
    this.district,
    this.neighborhood,
    this.customSpaceName,
    this.customRules = const [],
  });

  factory AuthUser.fromJson(Map<String, dynamic> json) {
    final provider = (json['provider'] ?? 'local').toString();
    return AuthUser(
      id: (json['id'] as num?)?.toInt() ?? 0,
      provider: provider,
      kakaoLinked: json['kakao_linked'] == true || provider == 'kakao',
      hasPassword: json['has_password'] == true || provider == 'local',
      email: json['email']?.toString(),
      nickname: (json['nickname'] ?? '').toString(),
      avatarUrl: json['avatar_url']?.toString(),
      province: json['province']?.toString(),
      district: json['district']?.toString(),
      neighborhood: json['neighborhood']?.toString(),
      customSpaceName: json['custom_space_name']?.toString(),
      customRules: ((json['custom_rules'] as List?) ?? const [])
          .map((e) => e.toString())
          .toList(),
    );
  }

  final int id;
  final String provider;
  final bool kakaoLinked;
  final bool hasPassword;
  final String? email;
  final String nickname;
  final String? avatarUrl;
  final String? province;
  final String? district;
  final String? neighborhood;
  final String? customSpaceName;
  final List<String> customRules;

  bool get hasSavedRegion =>
      (province ?? '').trim().isNotEmpty && (district ?? '').trim().isNotEmpty;

  RegionSelection toRegionSelection() {
    return RegionSelection(
      province: (province ?? '').trim(),
      district: (district ?? '').trim(),
      neighborhood: (neighborhood ?? '').trim(),
    );
  }
}

class AuthTokenResult {
  const AuthTokenResult({
    required this.accessToken,
    required this.user,
  });

  factory AuthTokenResult.fromJson(Map<String, dynamic> json) {
    return AuthTokenResult(
      accessToken: (json['access_token'] ?? '').toString(),
      user: AuthUser.fromJson(Map<String, dynamic>.from(json['user'] as Map)),
    );
  }

  final String accessToken;
  final AuthUser user;
}

class KakaoLoginStartResult {
  const KakaoLoginStartResult({
    required this.state,
    required this.authorizeUrl,
    required this.redirectUri,
  });

  factory KakaoLoginStartResult.fromJson(Map<String, dynamic> json) {
    return KakaoLoginStartResult(
      state: (json['state'] ?? '').toString(),
      authorizeUrl: (json['authorize_url'] ?? '').toString(),
      redirectUri: (json['redirect_uri'] ?? '').toString(),
    );
  }

  final String state;
  final String authorizeUrl;
  final String redirectUri;
}

class KakaoLoginStatusResult {
  const KakaoLoginStatusResult({
    required this.state,
    required this.status,
    this.accessToken,
    this.user,
    this.errorMessage,
  });

  factory KakaoLoginStatusResult.fromJson(Map<String, dynamic> json) {
    final rawUser = json['user'];
    return KakaoLoginStatusResult(
      state: (json['state'] ?? '').toString(),
      status: (json['status'] ?? 'pending').toString(),
      accessToken: json['access_token']?.toString(),
      user: rawUser is Map
          ? AuthUser.fromJson(Map<String, dynamic>.from(rawUser))
          : null,
      errorMessage: json['error_message']?.toString(),
    );
  }

  final String state;
  final String status;
  final String? accessToken;
  final AuthUser? user;
  final String? errorMessage;
}
