import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/recycle_api_client.dart';
import '../../shared/skeleton_box.dart';
import 'home_schedule_card.dart';

/// 상단 로고 탭 또는 앱 초기 진입 시 표시되는 메인 홈 대시보드.
///
/// - 현재 적용 중인 공간(집·직장·공유오피스) 배너 & 전환
/// - GPS 기반 주변 등록 공간 전환 제안(소프트 배너)
/// - 우리 동네 오늘의 배출 일정 (`HomeScheduleCard`)
/// - 홈 진입 시마다 중복 없이 순환하는 랜덤 분리수거 팁 카드
class HomeDashboardPage extends StatelessWidget {
  const HomeDashboardPage({
    super.key,
    required this.apiClient,
    required this.region,
    required this.activeSpace,
    required this.guestActiveSpace,
    required this.suggestedSpace,
    required this.currentTip,
    required this.loadingTip,
    required this.switchingSpace,
    required this.onTapSetRegion,
    required this.onTapSwitchSpace,
    required this.onAcceptSuggestedSpace,
    required this.onDismissSuggestedSpace,
    required this.onRefreshTip,
    required this.onStartChat,
    required this.onOpenNearbySpaces,
    required this.onOpenDetailSearch,
  });

  final RecycleApiClient apiClient;
  final RegionSelection region;
  final UserSpace? activeSpace;
  final SharedSpace? guestActiveSpace;
  final SharedSpace? suggestedSpace;
  final RecyclingTip? currentTip;
  final bool loadingTip;
  final bool switchingSpace;
  final VoidCallback onTapSetRegion;
  final VoidCallback onTapSwitchSpace;
  final VoidCallback onAcceptSuggestedSpace;
  final VoidCallback onDismissSuggestedSpace;
  final VoidCallback onRefreshTip;
  final VoidCallback onStartChat;
  final VoidCallback onOpenNearbySpaces;
  final VoidCallback onOpenDetailSearch;

  @override
  Widget build(BuildContext context) {
    final spaceName = activeSpace?.spaceName ?? guestActiveSpace?.name;
    final spaceBadge = activeSpace?.badgeLabel ?? guestActiveSpace?.statusLabel;
    final isVerified =
        (activeSpace?.isVerified ?? false) || (guestActiveSpace?.isVerified ?? false);
    final rules = activeSpace?.rules ?? guestActiveSpace?.rules ?? const <String>[];

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 96),
      children: [
        if (suggestedSpace != null) ...[
          _GpsSuggestionBanner(
            space: suggestedSpace!,
            onAccept: onAcceptSuggestedSpace,
            onDismiss: onDismissSuggestedSpace,
          ),
          const SizedBox(height: 12),
        ],
        if (switchingSpace)
          const SkeletonCard(height: 88)
        else
          _ActiveSpaceBannerCard(
            spaceName: spaceName,
            badgeLabel: spaceBadge,
            isVerified: isVerified,
            regionLabel: region.regionText.isEmpty ? '지역 미설정' : region.regionText,
            ruleCount: rules.length,
            firstRule: rules.isNotEmpty ? rules.first : null,
            onTapSwitch: onTapSwitchSpace,
          ),
        const SizedBox(height: 12),
        if (switchingSpace)
          const SkeletonCard(height: 152)
        else
          Container(
            decoration: BoxDecoration(
              color: AppColors.bgCanvas,
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: AppColors.borderGray),
            ),
            clipBehavior: Clip.antiAlias,
            child: HomeScheduleCard(
              apiClient: apiClient,
              region: region,
              onTapSetRegion: onTapSetRegion,
            ),
          ),
        const SizedBox(height: 12),
        if (loadingTip && currentTip == null)
          const SkeletonCard(height: 124)
        else
          _RandomTipCard(
            tip: currentTip,
            loading: loadingTip,
            onRefresh: onRefreshTip,
          ),
        const SizedBox(height: 14),
        const Text(
          '빠른 실행',
          style: TextStyle(
            fontSize: 13,
            fontWeight: FontWeight.w800,
            color: AppColors.textSecondary,
          ),
        ),
        const SizedBox(height: 8),
        Row(
          children: [
            Expanded(
              child: _QuickActionTile(
                icon: Icons.chat_bubble_outline_rounded,
                title: 'AI 분리배출 상담',
                subtitle: '사진·텍스트로 바로 질문',
                highlight: true,
                onTap: onStartChat,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: _QuickActionTile(
                icon: Icons.qr_code_scanner_rounded,
                title: '주변 공간 · QR',
                subtitle: '회사·빌딩 규칙 바로 적용',
                onTap: onOpenNearbySpaces,
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        _QuickActionTile(
          icon: Icons.search_rounded,
          title: '품목 사전 · 분리배출 마크 찾기',
          subtitle: '헷갈리는 품목과 재질별 마크를 한눈에 확인해요',
          onTap: onOpenDetailSearch,
        ),
      ],
    );
  }
}

class _GpsSuggestionBanner extends StatelessWidget {
  const _GpsSuggestionBanner({
    required this.space,
    required this.onAccept,
    required this.onDismiss,
  });

  final SharedSpace space;
  final VoidCallback onAccept;
  final VoidCallback onDismiss;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(14, 12, 10, 12),
      decoration: BoxDecoration(
        color: AppColors.primarySoft,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.primaryBorder),
      ),
      child: Row(
        children: [
          const Icon(
            Icons.my_location_rounded,
            size: 18,
            color: AppColors.seedGreen,
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '근처에 등록된 공간이 있어요',
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: AppColors.deepForest,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  '${space.name} 규칙으로 전환할까요?',
                  style: const TextStyle(
                    fontSize: 13.5,
                    fontWeight: FontWeight.w800,
                    color: AppColors.textPrimary,
                  ),
                ),
              ],
            ),
          ),
          TextButton(
            onPressed: onAccept,
            style: TextButton.styleFrom(
              foregroundColor: AppColors.seedGreen,
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              minimumSize: Size.zero,
            ),
            child: const Text(
              '전환',
              style: TextStyle(fontWeight: FontWeight.w800),
            ),
          ),
          IconButton(
            onPressed: onDismiss,
            visualDensity: VisualDensity.compact,
            icon: const Icon(
              Icons.close_rounded,
              size: 18,
              color: AppColors.textTertiary,
            ),
          ),
        ],
      ),
    );
  }
}

class _ActiveSpaceBannerCard extends StatelessWidget {
  const _ActiveSpaceBannerCard({
    required this.spaceName,
    required this.badgeLabel,
    required this.isVerified,
    required this.regionLabel,
    required this.ruleCount,
    required this.firstRule,
    required this.onTapSwitch,
  });

  final String? spaceName;
  final String? badgeLabel;
  final bool isVerified;
  final String regionLabel;
  final int ruleCount;
  final String? firstRule;
  final VoidCallback onTapSwitch;

  @override
  Widget build(BuildContext context) {
    final hasSpace = spaceName != null && spaceName!.trim().isNotEmpty;
    return InkWell(
      onTap: onTapSwitch,
      borderRadius: BorderRadius.circular(16),
      child: Container(
        padding: const EdgeInsets.all(15),
        decoration: BoxDecoration(
          color: hasSpace ? AppColors.primarySoft : AppColors.bgSubtle,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(
            color: hasSpace ? AppColors.primaryBorder : AppColors.borderGray,
          ),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(
                  hasSpace ? Icons.apartment_rounded : Icons.location_on_outlined,
                  size: 18,
                  color: hasSpace ? AppColors.seedGreen : AppColors.textSecondary,
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    hasSpace ? spaceName! : '적용 중인 공간 없음',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w800,
                      color: AppColors.textPrimary,
                    ),
                  ),
                ),
                if (badgeLabel != null) ...[
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                    decoration: BoxDecoration(
                      color: isVerified ? AppColors.bgCanvas : AppColors.bgInput,
                      borderRadius: BorderRadius.circular(999),
                      border: Border.all(
                        color: isVerified
                            ? AppColors.primaryBorder
                            : AppColors.borderGray,
                      ),
                    ),
                    child: Text(
                      isVerified ? '✓ $badgeLabel' : badgeLabel!,
                      style: TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w700,
                        color: isVerified
                            ? AppColors.deepForest
                            : AppColors.textSecondary,
                      ),
                    ),
                  ),
                  const SizedBox(width: 6),
                ],
                const Text(
                  '전환 ›',
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w700,
                    color: AppColors.seedGreen,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 6),
            Text(
              hasSpace
                  ? '$regionLabel · 적용 규칙 $ruleCount건${firstRule != null ? ' · $firstRule' : ''}'
                  : '집·직장·공유오피스 공간을 등록하면 해당 공간 규칙에 맞춰 안내해 드려요.',
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                fontSize: 12.5,
                height: 1.4,
                color: AppColors.textSecondary,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _RandomTipCard extends StatelessWidget {
  const _RandomTipCard({
    required this.tip,
    required this.loading,
    required this.onRefresh,
  });

  final RecyclingTip? tip;
  final bool loading;
  final VoidCallback onRefresh;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.bgSubtle,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.borderGray),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: AppColors.primarySoft,
                  borderRadius: BorderRadius.circular(999),
                ),
                child: Text(
                  tip?.tag?.isNotEmpty == true
                      ? '오늘의 팁 · ${tip!.tag}'
                      : '오늘의 분리수거 팁',
                  style: const TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.w700,
                    color: AppColors.deepForest,
                  ),
                ),
              ),
              const Spacer(),
              InkWell(
                onTap: loading ? null : onRefresh,
                borderRadius: BorderRadius.circular(16),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 4),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      if (loading)
                        const SizedBox(
                          width: 13,
                          height: 13,
                          child: CircularProgressIndicator(
                            strokeWidth: 1.8,
                            color: AppColors.seedGreen,
                          ),
                        )
                      else
                        const Icon(
                          Icons.refresh_rounded,
                          size: 15,
                          color: AppColors.textSecondary,
                        ),
                      const SizedBox(width: 4),
                      const Text(
                        '다른 팁',
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                          color: AppColors.textSecondary,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            tip?.title ?? '투명 페트병은 라벨을 떼고 찌그러뜨려 뚜껑을 닫아 배출해요',
            style: const TextStyle(
              fontSize: 15,
              fontWeight: FontWeight.w800,
              color: AppColors.textPrimary,
              letterSpacing: -0.2,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            tip?.body ??
                '내용물을 비우고 헹군 뒤 압착해 전용 수거함에 넣으면 고품질 재생 원료로 재활용됩니다.',
            style: const TextStyle(
              fontSize: 13.5,
              height: 1.48,
              color: AppColors.textSecondary,
            ),
          ),
        ],
      ),
    );
  }
}

class _QuickActionTile extends StatelessWidget {
  const _QuickActionTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
    this.highlight = false,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;
  final bool highlight;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(14),
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: highlight ? AppColors.seedGreen : AppColors.bgCanvas,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(
            color: highlight ? AppColors.seedGreen : AppColors.borderGray,
          ),
        ),
        child: Row(
          children: [
            Container(
              width: 36,
              height: 36,
              decoration: BoxDecoration(
                color: highlight
                    ? Colors.white.withValues(alpha: 0.18)
                    : AppColors.primarySoft,
                borderRadius: BorderRadius.circular(10),
              ),
              child: Icon(
                icon,
                size: 19,
                color: highlight ? Colors.white : AppColors.seedGreen,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 13.5,
                      fontWeight: FontWeight.w800,
                      color: highlight ? Colors.white : AppColors.textPrimary,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    subtitle,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 11.5,
                      color: highlight
                          ? Colors.white.withValues(alpha: 0.85)
                          : AppColors.textSecondary,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
