import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/auth_controller.dart';
import '../../core/location_service.dart';
import '../../core/recycle_api_client.dart';
import 'account_and_inquiry_page.dart';
import 'my_managed_spaces_page.dart';
import 'my_spaces_page.dart';
import 'nearby_spaces_page.dart';
import 'notification_settings_page.dart';
import 'space_register_page.dart';

/// 하단 '환경설정' 탭 메인 화면 (당근마켓 스타일의 깔끔한 그룹형 메뉴).
///
/// 상세 기능(내 공간 관리, 주변 공간/QR, 내 관리 공간, 알림/언어/GPS, 고객문의)은
/// 모두 전용 서브 페이지로 분리해 메인 화면이 난잡해지지 않도록 유지합니다.
class SettingsPage extends StatelessWidget {
  const SettingsPage({
    super.key,
    required this.apiClient,
    required this.authController,
    required this.currentRegion,
    required this.activeSpace,
    required this.guestActiveSpace,
    required this.mySpaceCount,
    required this.managedSpaceCount,
    required this.settings,
    required this.activeSessionId,
    this.unreadNotificationCount = 0,
    this.locationFetcher,
    required this.onTapAccount,
    required this.onTapRegion,
    required this.onSpacesChanged,
    required this.onGuestSpaceApplied,
    required this.onSettingsUpdated,
    this.onOpenNotifications,
  });

  final RecycleApiClient apiClient;
  final AuthController authController;
  final RegionSelection currentRegion;
  final UserSpace? activeSpace;
  final SharedSpace? guestActiveSpace;
  final int mySpaceCount;
  final int managedSpaceCount;
  final UserAppSettings settings;
  final String? activeSessionId;
  final int unreadNotificationCount;
  final GpsLocationFetcher? locationFetcher;
  final VoidCallback onTapAccount;
  final VoidCallback onTapRegion;
  final VoidCallback onSpacesChanged;
  final ValueChanged<SharedSpace?> onGuestSpaceApplied;
  final ValueChanged<UserAppSettings> onSettingsUpdated;
  final VoidCallback? onOpenNotifications;

  @override
  Widget build(BuildContext context) {
    final user = authController.user;
    final activeName = activeSpace?.spaceName ?? guestActiveSpace?.name;
    final activeBadge = activeSpace?.badgeLabel ?? guestActiveSpace?.statusLabel;

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 96),
      children: [
        // 1. 프로필 & 계정 요약 카드
        InkWell(
          onTap: onTapAccount,
          borderRadius: BorderRadius.circular(16),
          child: Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: AppColors.bgSubtle,
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: AppColors.borderGray),
            ),
            child: Row(
              children: [
                CircleAvatar(
                  radius: 22,
                  backgroundColor: AppColors.primarySoft,
                  child: Icon(
                    authController.isLoggedIn
                        ? Icons.person_rounded
                        : Icons.person_outline_rounded,
                    color: AppColors.seedGreen,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        authController.isLoggedIn
                            ? (user?.nickname.isNotEmpty == true
                                ? user!.nickname
                                : '회원')
                            : '게스트 모드',
                        style: const TextStyle(
                          fontSize: 15.5,
                          fontWeight: FontWeight.w800,
                          color: AppColors.textPrimary,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        authController.isLoggedIn
                            ? (user?.email ??
                                (user?.kakaoLinked == true
                                    ? '카카오 계정 연동됨'
                                    : '계정 설정 보기'))
                            : '로그인하고 내 공간과 대화기록을 동기화하세요',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontSize: 12.5,
                          color: AppColors.textSecondary,
                        ),
                      ),
                    ],
                  ),
                ),
                const Icon(
                  Icons.chevron_right_rounded,
                  color: AppColors.textTertiary,
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),

        // 2. 현재 적용 중인 공간 1줄 배너
        InkWell(
          onTap: () => Navigator.of(context).push(
            MaterialPageRoute<void>(
              builder: (_) => MySpacesPage(
                apiClient: apiClient,
                authController: authController,
                currentRegion: currentRegion,
                activeSessionId: activeSessionId,
                guestActiveSpace: guestActiveSpace,
                locationFetcher: locationFetcher,
                onSpacesChanged: onSpacesChanged,
                onGuestSpaceApplied: onGuestSpaceApplied,
              ),
            ),
          ),
          borderRadius: BorderRadius.circular(14),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
            decoration: BoxDecoration(
              color: AppColors.primarySoft,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: AppColors.primaryBorder),
            ),
            child: Row(
              children: [
                const Icon(
                  Icons.apartment_rounded,
                  size: 18,
                  color: AppColors.seedGreen,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    activeName != null
                        ? '적용 중: $activeName${activeBadge != null ? ' ($activeBadge)' : ''}'
                        : '적용 중인 공간 없음 · 눌러서 공간 선택',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 13.5,
                      fontWeight: FontWeight.w800,
                      color: AppColors.deepForest,
                    ),
                  ),
                ),
                const Text(
                  '관리 ›',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: AppColors.seedGreen,
                  ),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 18),

        // 3. 공간 및 규칙 그룹
        const _SectionTitle('공간 및 규칙'),
        _MenuGroupCard(
          children: [
            _SettingsRowTile(
              icon: Icons.home_work_outlined,
              title: '내 공간 관리 (집 · 직장 · 자주 가는 곳)',
              trailingText: authController.isLoggedIn ? '$mySpaceCount곳' : '게스트',
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => MySpacesPage(
                    apiClient: apiClient,
                    authController: authController,
                    currentRegion: currentRegion,
                    activeSessionId: activeSessionId,
                    guestActiveSpace: guestActiveSpace,
                    locationFetcher: locationFetcher,
                    onSpacesChanged: onSpacesChanged,
                    onGuestSpaceApplied: onGuestSpaceApplied,
                  ),
                ),
              ),
            ),
            _SettingsRowTile(
              icon: Icons.qr_code_scanner_rounded,
              title: '주변 등록 공간 찾기 · QR 스캔',
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => NearbySpacesPage(
                    apiClient: apiClient,
                    authController: authController,
                    currentRegion: currentRegion,
                    activeSessionId: activeSessionId,
                    locationFetcher: locationFetcher,
                    onSpaceApplied: (shared) {
                      if (authController.isLoggedIn) {
                        onSpacesChanged();
                      } else {
                        onGuestSpaceApplied(shared);
                      }
                    },
                  ),
                ),
              ),
            ),
            _SettingsRowTile(
              icon: Icons.add_business_outlined,
              title: '공유 공간 규칙 등록하기',
              subtitle: '탕비실 안내문 사진으로 AI 자동 추출',
              onTap: () async {
                if (!authController.isLoggedIn) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text('공유 공간 등록은 로그인 후 이용할 수 있어요.')),
                  );
                  onTapAccount();
                  return;
                }
                final created = await Navigator.of(context).push<SharedSpace>(
                  MaterialPageRoute(
                    builder: (_) => SpaceRegisterPage(
                      apiClient: apiClient,
                      currentRegion: currentRegion,
                      locationFetcher: locationFetcher,
                    ),
                  ),
                );
                if (created != null) {
                  onSpacesChanged();
                }
              },
            ),
            if (authController.isLoggedIn)
              _SettingsRowTile(
                icon: Icons.verified_user_outlined,
                title: '내 관리 공간 (관리자 메뉴)',
                trailingText: '$managedSpaceCount곳',
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => MyManagedSpacesPage(
                      apiClient: apiClient,
                      currentRegion: currentRegion,
                      locationFetcher: locationFetcher,
                      onSpacesUpdated: onSpacesChanged,
                    ),
                  ),
                ),
              ),
          ],
        ),
        const SizedBox(height: 18),

        // 4. 앱 설정 그룹
        const _SectionTitle('앱 설정'),
        _MenuGroupCard(
          children: [
            if (onOpenNotifications != null)
              _SettingsRowTile(
                icon: Icons.notifications_active_outlined,
                title: '알림함',
                subtitle: '문의 답변, 공간 규칙 변경 및 인증 결과',
                trailingText: unreadNotificationCount > 0
                    ? '안 읽음 $unreadNotificationCount건'
                    : null,
                onTap: onOpenNotifications,
              ),
            _SettingsRowTile(
              icon: Icons.location_on_outlined,
              title: '우리 동네 행정구역 설정',
              trailingText: currentRegion.regionText.isEmpty
                  ? '미설정'
                  : currentRegion.displayLabel,
              onTap: onTapRegion,
            ),
            _SettingsRowTile(
              icon: Icons.notifications_none_rounded,
              title: '알림 · 기본 언어 · GPS 설정',
              trailingText: settings.scheduleNotifyEnabled
                  ? settings.scheduleNotifyTime
                  : '알림 끔',
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => NotificationSettingsPage(
                    apiClient: apiClient,
                    authController: authController,
                    initialSettings: settings,
                    onSettingsUpdated: onSettingsUpdated,
                  ),
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 18),

        // 5. 지원 및 정보 그룹
        const _SectionTitle('지원 및 정보'),
        _MenuGroupCard(
          children: [
            _SettingsRowTile(
              icon: Icons.support_agent_rounded,
              title: '고객문의 · 개발자 피드백',
              subtitle: authController.isLoggedIn
                  ? '버그 신고, 기능 제안, 내 문의 답변 확인'
                  : '회원 전용 · 로그인 후 이용 가능',
              onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => CustomerInquiryPage(
                    apiClient: apiClient,
                    authController: authController,
                    onTapLogin: onTapAccount,
                  ),
                ),
              ),
            ),
            _SettingsRowTile(
              icon: Icons.manage_accounts_outlined,
              title: authController.isLoggedIn
                  ? '계정 관리 · 닉네임 변경 · 로그아웃'
                  : '계정 관리 · 로그인/회원가입',
              onTap: onTapAccount,
            ),
            const _SettingsRowTile(
              icon: Icons.info_outline_rounded,
              title: '앱 버전',
              trailingText: 'v1.1.0',
              showChevron: false,
            ),
          ],
        ),
      ],
    );
  }
}

class _SectionTitle extends StatelessWidget {
  const _SectionTitle(this.label);

  final String label;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(left: 4, bottom: 8),
      child: Text(
        label,
        style: const TextStyle(
          fontSize: 12.5,
          fontWeight: FontWeight.w800,
          color: AppColors.textTertiary,
        ),
      ),
    );
  }
}

class _MenuGroupCard extends StatelessWidget {
  const _MenuGroupCard({required this.children});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: AppColors.bgCanvas,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.borderGray),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        children: [
          for (int i = 0; i < children.length; i++) ...[
            if (i > 0)
              const Divider(
                height: 1,
                indent: 48,
                color: AppColors.borderGray,
              ),
            children[i],
          ],
        ],
      ),
    );
  }
}

class _SettingsRowTile extends StatelessWidget {
  const _SettingsRowTile({
    required this.icon,
    required this.title,
    this.subtitle,
    this.trailingText,
    this.onTap,
    this.showChevron = true,
  });

  final IconData icon;
  final String title;
  final String? subtitle;
  final String? trailingText;
  final VoidCallback? onTap;
  final bool showChevron;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
        child: Row(
          children: [
            Icon(icon, size: 20, color: AppColors.textSecondary),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: const TextStyle(
                      fontSize: 14.5,
                      fontWeight: FontWeight.w600,
                      color: AppColors.textPrimary,
                    ),
                  ),
                  if (subtitle != null) ...[
                    const SizedBox(height: 2),
                    Text(
                      subtitle!,
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppColors.textTertiary,
                      ),
                    ),
                  ],
                ],
              ),
            ),
            if (trailingText != null) ...[
              Text(
                trailingText!,
                style: const TextStyle(
                  fontSize: 12.5,
                  fontWeight: FontWeight.w700,
                  color: AppColors.seedGreen,
                ),
              ),
              const SizedBox(width: 4),
            ],
            if (showChevron)
              const Icon(
                Icons.chevron_right_rounded,
                size: 19,
                color: AppColors.textTertiary,
              ),
          ],
        ),
      ),
    );
  }
}
