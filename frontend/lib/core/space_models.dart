class SharedSpace {
  const SharedSpace({
    required this.id,
    required this.ownerUserId,
    required this.name,
    required this.spaceType,
    required this.address,
    required this.province,
    required this.district,
    required this.rules,
    required this.qrToken,
    required this.verificationStatus,
    required this.verificationMethod,
    required this.subscriberCount,
    required this.openReportCount,
    required this.createdAt,
    required this.updatedAt,
    this.neighborhood,
    this.lat,
    this.lng,
    this.verificationEmail,
    this.evidenceNote,
    this.rejectionReason,
    this.verifiedAt,
    this.distanceM,
  });

  factory SharedSpace.fromJson(Map<String, dynamic> json) {
    return SharedSpace(
      id: (json['id'] as num?)?.toInt() ?? 0,
      ownerUserId: (json['owner_user_id'] as num?)?.toInt() ?? 0,
      name: (json['name'] ?? '').toString(),
      spaceType: (json['space_type'] ?? 'coworking').toString(),
      address: (json['address'] ?? '').toString(),
      province: (json['province'] ?? '').toString(),
      district: (json['district'] ?? '').toString(),
      neighborhood: json['neighborhood']?.toString(),
      lat: (json['lat'] as num?)?.toDouble(),
      lng: (json['lng'] as num?)?.toDouble(),
      rules: ((json['rules'] as List?) ?? const []).map((e) => e.toString()).toList(),
      qrToken: (json['qr_token'] ?? '').toString(),
      verificationStatus: (json['verification_status'] ?? 'community').toString(),
      verificationMethod: (json['verification_method'] ?? 'none').toString(),
      verificationEmail: json['verification_email']?.toString(),
      evidenceNote: json['evidence_note']?.toString(),
      rejectionReason: json['rejection_reason']?.toString(),
      verifiedAt: json['verified_at']?.toString(),
      subscriberCount: (json['subscriber_count'] as num?)?.toInt() ?? 0,
      openReportCount: (json['open_report_count'] as num?)?.toInt() ?? 0,
      distanceM: (json['distance_m'] as num?)?.toInt(),
      createdAt: (json['created_at'] ?? '').toString(),
      updatedAt: (json['updated_at'] ?? '').toString(),
    );
  }

  final int id;
  final int ownerUserId;
  final String name;
  final String spaceType;
  final String address;
  final String province;
  final String district;
  final String? neighborhood;
  final double? lat;
  final double? lng;
  final List<String> rules;
  final String qrToken;
  final String verificationStatus;
  final String verificationMethod;
  final String? verificationEmail;
  final String? evidenceNote;
  final String? rejectionReason;
  final String? verifiedAt;
  final int subscriberCount;
  final int openReportCount;
  final int? distanceM;
  final String createdAt;
  final String updatedAt;

  bool get isVerified => verificationStatus == 'verified';
  bool get isPending => verificationStatus == 'pending';

  String get regionSummary => [province, district]
      .where((e) => e.trim().isNotEmpty)
      .join(' ')
      .trim();

  String get statusLabel {
    switch (verificationStatus) {
      case 'verified':
        return '공식 인증';
      case 'pending':
        return '인증 심사 중';
      default:
        return '커뮤니티 등록';
    }
  }

  String get spaceTypeLabel {
    switch (spaceType) {
      case 'coworking':
        return '공유오피스';
      case 'office':
        return '회사·빌딩';
      case 'apartment':
        return '아파트·주거';
      case 'campus':
        return '학교·캠퍼스';
      default:
        return '기타 공간';
    }
  }
}

class UserSpace {
  const UserSpace({
    required this.id,
    required this.userId,
    required this.label,
    required this.spaceName,
    required this.rules,
    required this.verificationStatus,
    required this.isActive,
    required this.createdAt,
    required this.updatedAt,
    this.spaceId,
    this.province,
    this.district,
    this.neighborhood,
    this.lat,
    this.lng,
  });

  factory UserSpace.fromJson(Map<String, dynamic> json) {
    return UserSpace(
      id: (json['id'] as num?)?.toInt() ?? 0,
      userId: (json['user_id'] as num?)?.toInt() ?? 0,
      label: (json['label'] ?? '직장').toString(),
      spaceId: (json['space_id'] as num?)?.toInt(),
      spaceName: (json['space_name'] ?? '').toString(),
      rules: ((json['rules'] as List?) ?? const []).map((e) => e.toString()).toList(),
      verificationStatus: (json['verification_status'] ?? 'personal').toString(),
      province: json['province']?.toString(),
      district: json['district']?.toString(),
      neighborhood: json['neighborhood']?.toString(),
      lat: (json['lat'] as num?)?.toDouble(),
      lng: (json['lng'] as num?)?.toDouble(),
      isActive: json['is_active'] == true,
      createdAt: (json['created_at'] ?? '').toString(),
      updatedAt: (json['updated_at'] ?? '').toString(),
    );
  }

  final int id;
  final int userId;
  final String label;
  final int? spaceId;
  final String spaceName;
  final List<String> rules;
  final String verificationStatus;
  final String? province;
  final String? district;
  final String? neighborhood;
  final double? lat;
  final double? lng;
  final bool isActive;
  final String createdAt;
  final String updatedAt;

  bool get isSharedSpace => spaceId != null;
  bool get isVerified => verificationStatus == 'verified';

  String get regionSummary => [province ?? '', district ?? '']
      .where((e) => e.trim().isNotEmpty)
      .join(' ')
      .trim();

  String get badgeLabel {
    switch (verificationStatus) {
      case 'verified':
        return '공식 인증';
      case 'pending':
        return '심사 중';
      case 'community':
        return '커뮤니티 등록';
      default:
        return '직접 입력';
    }
  }

  String get tipSpaceType {
    if (label.contains('집') || spaceName.contains('아파트') || spaceName.contains('집')) {
      return 'home';
    }
    if (label.contains('직장') || label.contains('회사') || isSharedSpace) {
      return 'office';
    }
    return 'common';
  }
}

class SpaceReport {
  const SpaceReport({
    required this.id,
    required this.spaceId,
    required this.reporterUserId,
    required this.message,
    required this.status,
    required this.createdAt,
    this.managerNote,
    this.resolvedAt,
  });

  factory SpaceReport.fromJson(Map<String, dynamic> json) {
    return SpaceReport(
      id: (json['id'] as num?)?.toInt() ?? 0,
      spaceId: (json['space_id'] as num?)?.toInt() ?? 0,
      reporterUserId: (json['reporter_user_id'] as num?)?.toInt() ?? 0,
      message: (json['message'] ?? '').toString(),
      status: (json['status'] ?? 'open').toString(),
      managerNote: json['manager_note']?.toString(),
      createdAt: (json['created_at'] ?? '').toString(),
      resolvedAt: json['resolved_at']?.toString(),
    );
  }

  final int id;
  final int spaceId;
  final int reporterUserId;
  final String message;
  final String status;
  final String? managerNote;
  final String createdAt;
  final String? resolvedAt;

  bool get isOpen => status == 'open';
}

class UserAppSettings {
  const UserAppSettings({
    this.scheduleNotifyEnabled = true,
    this.scheduleNotifyTime = '18:00',
    this.scheduleNotifyItems = const ['재활용품', '일반쓰레기'],
    this.spaceUpdateNotifyEnabled = true,
    this.gpsAutoSwitchSuggest = true,
    this.managerNotifyEnabled = true,
    this.defaultLanguage = 'auto',
    this.updatedAt = '',
  });

  factory UserAppSettings.fromJson(Map<String, dynamic> json) {
    return UserAppSettings(
      scheduleNotifyEnabled: json['schedule_notify_enabled'] != false,
      scheduleNotifyTime: (json['schedule_notify_time'] ?? '18:00').toString(),
      scheduleNotifyItems: ((json['schedule_notify_items'] as List?) ??
              const ['재활용품', '일반쓰레기'])
          .map((e) => e.toString())
          .toList(),
      spaceUpdateNotifyEnabled: json['space_update_notify_enabled'] != false,
      gpsAutoSwitchSuggest: json['gps_auto_switch_suggest'] != false,
      managerNotifyEnabled: json['manager_notify_enabled'] != false,
      defaultLanguage: (json['default_language'] ?? 'auto').toString(),
      updatedAt: (json['updated_at'] ?? '').toString(),
    );
  }

  final bool scheduleNotifyEnabled;
  final String scheduleNotifyTime;
  final List<String> scheduleNotifyItems;
  final bool spaceUpdateNotifyEnabled;
  final bool gpsAutoSwitchSuggest;
  final bool managerNotifyEnabled;
  final String defaultLanguage;
  final String updatedAt;

  UserAppSettings copyWith({
    bool? scheduleNotifyEnabled,
    String? scheduleNotifyTime,
    List<String>? scheduleNotifyItems,
    bool? spaceUpdateNotifyEnabled,
    bool? gpsAutoSwitchSuggest,
    bool? managerNotifyEnabled,
    String? defaultLanguage,
  }) {
    return UserAppSettings(
      scheduleNotifyEnabled:
          scheduleNotifyEnabled ?? this.scheduleNotifyEnabled,
      scheduleNotifyTime: scheduleNotifyTime ?? this.scheduleNotifyTime,
      scheduleNotifyItems: scheduleNotifyItems ?? this.scheduleNotifyItems,
      spaceUpdateNotifyEnabled:
          spaceUpdateNotifyEnabled ?? this.spaceUpdateNotifyEnabled,
      gpsAutoSwitchSuggest: gpsAutoSwitchSuggest ?? this.gpsAutoSwitchSuggest,
      managerNotifyEnabled: managerNotifyEnabled ?? this.managerNotifyEnabled,
      defaultLanguage: defaultLanguage ?? this.defaultLanguage,
      updatedAt: updatedAt,
    );
  }
}

class RecyclingTip {
  const RecyclingTip({
    required this.id,
    required this.category,
    required this.title,
    required this.body,
    required this.isActive,
    required this.createdAt,
    required this.updatedAt,
    this.tag,
  });

  factory RecyclingTip.fromJson(Map<String, dynamic> json) {
    return RecyclingTip(
      id: (json['id'] as num?)?.toInt() ?? 0,
      category: (json['category'] ?? 'common').toString(),
      title: (json['title'] ?? '').toString(),
      body: (json['body'] ?? '').toString(),
      tag: json['tag']?.toString(),
      isActive: json['is_active'] != false,
      createdAt: (json['created_at'] ?? '').toString(),
      updatedAt: (json['updated_at'] ?? '').toString(),
    );
  }

  final int id;
  final String category;
  final String title;
  final String body;
  final String? tag;
  final bool isActive;
  final String createdAt;
  final String updatedAt;

  String get categoryLabel {
    switch (category) {
      case 'office':
        return '직장·공유오피스';
      case 'home':
        return '집·생활';
      default:
        return '공통';
    }
  }
}

class CustomerInquiry {
  const CustomerInquiry({
    required this.id,
    required this.category,
    required this.title,
    required this.content,
    required this.status,
    required this.createdAt,
    required this.updatedAt,
    this.userId,
    this.contactEmail,
    this.appVersion,
    this.deviceInfo,
    this.adminReply,
    this.repliedAt,
  });

  factory CustomerInquiry.fromJson(Map<String, dynamic> json) {
    return CustomerInquiry(
      id: (json['id'] as num?)?.toInt() ?? 0,
      userId: (json['user_id'] as num?)?.toInt(),
      category: (json['category'] ?? 'other').toString(),
      title: (json['title'] ?? '').toString(),
      content: (json['content'] ?? '').toString(),
      contactEmail: json['contact_email']?.toString(),
      appVersion: json['app_version']?.toString(),
      deviceInfo: json['device_info']?.toString(),
      status: (json['status'] ?? 'open').toString(),
      adminReply: json['admin_reply']?.toString(),
      repliedAt: json['replied_at']?.toString(),
      createdAt: (json['created_at'] ?? '').toString(),
      updatedAt: (json['updated_at'] ?? '').toString(),
    );
  }

  final int id;
  final int? userId;
  final String category;
  final String title;
  final String content;
  final String? contactEmail;
  final String? appVersion;
  final String? deviceInfo;
  final String status;
  final String? adminReply;
  final String? repliedAt;
  final String createdAt;
  final String updatedAt;

  String get categoryLabel {
    switch (category) {
      case 'bug':
        return '버그 신고';
      case 'feature':
        return '기능 제안';
      case 'space':
        return '공간·규칙 문의';
      case 'account':
        return '계정 문의';
      default:
        return '기타 문의';
    }
  }

  String get statusLabel {
    switch (status) {
      case 'resolved':
        return '답변 완료';
      case 'in_progress':
        return '확인 중';
      default:
        return '접수됨';
    }
  }
}

class AppNotification {
  const AppNotification({
    required this.id,
    required this.userId,
    required this.notifType,
    required this.title,
    required this.body,
    required this.isRead,
    required this.createdAt,
    this.linkType,
    this.linkId,
  });

  factory AppNotification.fromJson(Map<String, dynamic> json) {
    return AppNotification(
      id: (json['id'] as num?)?.toInt() ?? 0,
      userId: (json['user_id'] as num?)?.toInt() ?? 0,
      notifType: (json['notif_type'] ?? 'system').toString(),
      title: (json['title'] ?? '').toString(),
      body: (json['body'] ?? '').toString(),
      linkType: json['link_type']?.toString(),
      linkId: (json['link_id'] as num?)?.toInt(),
      isRead: json['is_read'] == true,
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }

  final int id;
  final int userId;
  final String notifType;
  final String title;
  final String body;
  final String? linkType;
  final int? linkId;
  final bool isRead;
  final String createdAt;

  AppNotification copyWith({bool? isRead}) {
    return AppNotification(
      id: id,
      userId: userId,
      notifType: notifType,
      title: title,
      body: body,
      linkType: linkType,
      linkId: linkId,
      isRead: isRead ?? this.isRead,
      createdAt: createdAt,
    );
  }

  String get typeLabel {
    switch (notifType) {
      case 'inquiry_reply':
        return '고객문의 답변';
      case 'space_verified':
        return '공식 인증 완료';
      case 'space_rejected':
        return '인증 심사 안내';
      case 'space_rule_updated':
        return '공간 규칙 변경';
      case 'space_report':
        return '관리 공간 제보';
      case 'schedule':
        return '배출 일정';
      default:
        return '알림';
    }
  }
}

class NotificationListResult {
  const NotificationListResult({
    required this.total,
    required this.unreadCount,
    required this.items,
  });

  factory NotificationListResult.fromJson(Map<String, dynamic> json) {
    return NotificationListResult(
      total: (json['total'] as num?)?.toInt() ?? 0,
      unreadCount: (json['unread_count'] as num?)?.toInt() ?? 0,
      items: ((json['items'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => AppNotification.fromJson(Map<String, dynamic>.from(e)))
          .toList(),
    );
  }

  final int total;
  final int unreadCount;
  final List<AppNotification> items;
}

class InquiryListResult {
  const InquiryListResult({
    required this.total,
    required this.openCount,
    required this.inProgressCount,
    required this.resolvedCount,
    required this.items,
  });

  factory InquiryListResult.fromJson(Map<String, dynamic> json) {
    return InquiryListResult(
      total: (json['total'] as num?)?.toInt() ?? 0,
      openCount: (json['open_count'] as num?)?.toInt() ?? 0,
      inProgressCount: (json['in_progress_count'] as num?)?.toInt() ?? 0,
      resolvedCount: (json['resolved_count'] as num?)?.toInt() ?? 0,
      items: ((json['items'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => CustomerInquiry.fromJson(Map<String, dynamic>.from(e)))
          .toList(),
    );
  }

  final int total;
  final int openCount;
  final int inProgressCount;
  final int resolvedCount;
  final List<CustomerInquiry> items;
}

class AdminVerificationListResult {
  const AdminVerificationListResult({
    required this.total,
    required this.pendingCount,
    required this.verifiedCount,
    required this.items,
  });

  factory AdminVerificationListResult.fromJson(Map<String, dynamic> json) {
    return AdminVerificationListResult(
      total: (json['total'] as num?)?.toInt() ?? 0,
      pendingCount: (json['pending_count'] as num?)?.toInt() ?? 0,
      verifiedCount: (json['verified_count'] as num?)?.toInt() ?? 0,
      items: ((json['items'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => SharedSpace.fromJson(Map<String, dynamic>.from(e)))
          .toList(),
    );
  }

  final int total;
  final int pendingCount;
  final int verifiedCount;
  final List<SharedSpace> items;
}

class PosterRuleExtractResult {
  const PosterRuleExtractResult({
    required this.rules,
    required this.summary,
    required this.ruleCount,
    this.detectedSpaceName,
  });

  factory PosterRuleExtractResult.fromJson(Map<String, dynamic> json) {
    return PosterRuleExtractResult(
      rules: ((json['rules'] as List?) ?? const []).map((e) => e.toString()).toList(),
      detectedSpaceName: json['detected_space_name']?.toString(),
      summary: (json['summary'] ?? '').toString(),
      ruleCount: (json['rule_count'] as num?)?.toInt() ?? 0,
    );
  }

  final List<String> rules;
  final String? detectedSpaceName;
  final String summary;
  final int ruleCount;
}

class EmailVerificationStart {
  const EmailVerificationStart({
    required this.spaceId,
    required this.email,
    required this.expiresAt,
    required this.message,
    this.devCode,
  });

  factory EmailVerificationStart.fromJson(Map<String, dynamic> json) {
    return EmailVerificationStart(
      spaceId: (json['space_id'] as num?)?.toInt() ?? 0,
      email: (json['email'] ?? '').toString(),
      expiresAt: (json['expires_at'] ?? '').toString(),
      message: (json['message'] ?? '').toString(),
      devCode: json['dev_code']?.toString(),
    );
  }

  final int spaceId;
  final String email;
  final String expiresAt;
  final String message;
  final String? devCode;
}

class SessionActiveSpaceResult {
  const SessionActiveSpaceResult({
    required this.sessionId,
    required this.rules,
    this.spaceId,
    this.spaceName,
    this.verificationStatus,
    this.province,
    this.district,
  });

  factory SessionActiveSpaceResult.fromJson(Map<String, dynamic> json) {
    return SessionActiveSpaceResult(
      sessionId: (json['session_id'] ?? '').toString(),
      spaceId: (json['space_id'] as num?)?.toInt(),
      spaceName: json['space_name']?.toString(),
      verificationStatus: json['verification_status']?.toString(),
      rules: ((json['rules'] as List?) ?? const []).map((e) => e.toString()).toList(),
      province: json['province']?.toString(),
      district: json['district']?.toString(),
    );
  }

  final String sessionId;
  final int? spaceId;
  final String? spaceName;
  final String? verificationStatus;
  final List<String> rules;
  final String? province;
  final String? district;
}
