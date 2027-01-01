import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/recycle_api_client.dart';

class HomeScheduleCard extends StatefulWidget {
  const HomeScheduleCard({
    super.key,
    required this.apiClient,
    required this.region,
    required this.onTapSetRegion,
  });

  final RecycleApiClient apiClient;
  final RegionSelection region;
  final VoidCallback onTapSetRegion;

  @override
  State<HomeScheduleCard> createState() => _HomeScheduleCardState();
}

class _HomeScheduleCardState extends State<HomeScheduleCard> {
  RegionSchedule? _schedule;
  bool _loading = false;
  bool _expanded = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadSchedule();
  }

  @override
  void didUpdateWidget(covariant HomeScheduleCard oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.region.province != widget.region.province ||
        oldWidget.region.district != widget.region.district ||
        oldWidget.region.neighborhood != widget.region.neighborhood) {
      _loadSchedule();
    }
  }

  Future<void> _loadSchedule() async {
    if (widget.region.district.isEmpty) {
      setState(() {
        _schedule = null;
        _loading = false;
        _error = null;
      });
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await widget.apiClient.fetchSchedule(widget.region);
      if (!mounted) return;
      setState(() {
        _schedule = data;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '배출 일정을 불러오지 못했습니다: $e';
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    if (widget.region.district.isEmpty) {
      return Container(
        margin: const EdgeInsets.fromLTRB(16, 10, 16, 4),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        decoration: BoxDecoration(
          color: AppColors.primarySoft,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: AppColors.primaryBorder),
        ),
        child: Row(
          children: [
            Container(
              width: 34,
              height: 34,
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(10),
              ),
              child: const Icon(
                Icons.calendar_today_rounded,
                size: 18,
                color: AppColors.seedGreen,
              ),
            ),
            const SizedBox(width: 10),
            const Expanded(
              child: Text(
                '오늘의 우리 동네 배출 일정\n지역을 선택하면 바로 안내해 드려요',
                style: TextStyle(
                  color: AppColors.deepForest,
                  fontSize: 12.5,
                  height: 1.35,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
            const SizedBox(width: 8),
            FilledButton(
              onPressed: widget.onTapSetRegion,
              style: FilledButton.styleFrom(
                minimumSize: const Size(0, 34),
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 0),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(10),
                ),
                textStyle: const TextStyle(
                  fontSize: 12.5,
                  fontWeight: FontWeight.w700,
                ),
              ),
              child: const Text('지역 설정'),
            ),
          ],
        ),
      );
    }

    if (_loading) {
      return const Padding(
        padding: EdgeInsets.fromLTRB(16, 10, 16, 6),
        child: ClipRRect(
          borderRadius: BorderRadius.all(Radius.circular(4)),
          child: LinearProgressIndicator(
            color: AppColors.seedGreen,
            backgroundColor: AppColors.primarySoft,
          ),
        ),
      );
    }

    if (_error != null) {
      return Container(
        margin: const EdgeInsets.fromLTRB(16, 10, 16, 4),
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: AppColors.dangerBg,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: AppColors.sirenBorder),
        ),
        child: Text(
          _error!,
          style: const TextStyle(color: AppColors.dangerText, fontSize: 12.5),
        ),
      );
    }

    final sched = _schedule;
    if (sched == null) return const SizedBox.shrink();

    final todayItems = sched.categories.where((c) => c.today).toList();
    final compactChips = sched.categories.map((c) {
      final status = !c.known
          ? '미확인'
          : c.today
              ? '오늘 배출'
              : '예정';
      return '${c.label}($status)';
    }).join(' · ');

    if (!_expanded) {
      return Container(
        margin: const EdgeInsets.fromLTRB(16, 10, 16, 4),
        decoration: BoxDecoration(
          color: AppColors.bgSubtle,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: AppColors.borderGray),
        ),
        child: InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: () => setState(() => _expanded = true),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
            child: Row(
              children: [
                Container(
                  width: 34,
                  height: 34,
                  decoration: BoxDecoration(
                    color: AppColors.primarySoft,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: const Icon(
                    Icons.event_available_rounded,
                    size: 18,
                    color: AppColors.seedGreen,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${sched.region} · ${sched.dateLabel}',
                        style: const TextStyle(
                          color: AppColors.textPrimary,
                          fontWeight: FontWeight.w700,
                          fontSize: 13,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        compactChips,
                        style: const TextStyle(
                          color: AppColors.textSecondary,
                          fontSize: 11.5,
                        ),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ],
                  ),
                ),
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: AppColors.borderGray),
                  ),
                  child: const Text(
                    '자세히 ▾',
                    style: TextStyle(
                      color: AppColors.textSecondary,
                      fontSize: 11,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      );
    }

    return Container(
      margin: const EdgeInsets.fromLTRB(16, 10, 16, 4),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppColors.bgSubtle,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.borderGray),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Icon(
                Icons.event_available_rounded,
                size: 17,
                color: AppColors.seedGreen,
              ),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  '오늘: ${sched.dateLabel} · ${sched.region}',
                  style: const TextStyle(
                    color: AppColors.textPrimary,
                    fontWeight: FontWeight.w800,
                    fontSize: 13,
                  ),
                ),
              ),
              InkWell(
                borderRadius: BorderRadius.circular(8),
                onTap: () => setState(() => _expanded = false),
                child: Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: AppColors.borderGray),
                  ),
                  child: const Text(
                    '접기 ▲',
                    style: TextStyle(
                      color: AppColors.textSecondary,
                      fontSize: 11,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          IntrinsicHeight(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                for (var i = 0; i < sched.categories.length; i++) ...[
                  if (i > 0) const SizedBox(width: 6),
                  Expanded(
                    child: _ScheduleCategoryTile(
                      category: sched.categories[i],
                    ),
                  ),
                ],
              ],
            ),
          ),
          if (sched.needsNeighborhood) ...[
            const SizedBox(height: 8),
            const Text(
              '※ 읍·면·동을 선택하면 동별 정확한 배출 일정을 확인할 수 있습니다.',
              style: TextStyle(
                color: AppColors.statusWarning,
                fontSize: 11.5,
                fontWeight: FontWeight.w500,
              ),
            ),
          ],
          if (todayItems.isNotEmpty) ...[
            const SizedBox(height: 8),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              decoration: BoxDecoration(
                color: AppColors.primarySoft,
                borderRadius: BorderRadius.circular(10),
              ),
              child: Text(
                '오늘 배출 일정: ${todayItems.map((c) => '${c.label}(${c.time ?? ''})').join(' · ')}',
                style: const TextStyle(
                  fontSize: 11.5,
                  fontWeight: FontWeight.w700,
                  color: AppColors.deepForest,
                ),
              ),
            ),
          ],
          if (sched.nonCollectionDays.isNotEmpty ||
              sched.departments.isNotEmpty)
            Theme(
              data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
              child: ExpansionTile(
                tilePadding: EdgeInsets.zero,
                dense: true,
                iconColor: AppColors.textTertiary,
                collapsedIconColor: AppColors.textTertiary,
                title: const Text(
                  '배출 안내 및 출처',
                  style: TextStyle(
                    color: AppColors.textSecondary,
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                children: [
                  if (sched.nonCollectionDays.isNotEmpty)
                    Align(
                      alignment: Alignment.centerLeft,
                      child: Text(
                        '미수거일: ${sched.nonCollectionDays.join(' / ')}',
                        style: const TextStyle(
                          color: AppColors.textSecondary,
                          fontSize: 11.5,
                        ),
                      ),
                    ),
                  if (sched.departments.isNotEmpty)
                    Align(
                      alignment: Alignment.centerLeft,
                      child: Text(
                        '담당 부서: ${sched.departments.join(' / ')}',
                        style: const TextStyle(
                          color: AppColors.textSecondary,
                          fontSize: 11.5,
                        ),
                      ),
                    ),
                  if (sched.source.isNotEmpty)
                    Align(
                      alignment: Alignment.centerLeft,
                      child: Text(
                        '출처: ${sched.source}',
                        style: const TextStyle(
                          color: AppColors.textTertiary,
                          fontSize: 11,
                        ),
                      ),
                    ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

/// 모든 배출 품목 카드(재활용품·음식물쓰레기·일반쓰레기)의 높이와 정렬을 일정하게 유지하는 고정 규격 타일.
class _ScheduleCategoryTile extends StatelessWidget {
  const _ScheduleCategoryTile({required this.category});

  final ScheduleCategory category;

  @override
  Widget build(BuildContext context) {
    final daysText =
        (category.days != null && category.days!.trim().isNotEmpty)
            ? category.days!.trim()
            : '-';
    final timeText =
        (category.time != null && category.time!.trim().isNotEmpty)
            ? category.time!.trim()
            : '-';

    return Container(
      constraints: const BoxConstraints(minHeight: 102),
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: category.today
              ? AppColors.primaryBorder
              : AppColors.borderGray,
        ),
      ),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          Text(
            category.label,
            style: const TextStyle(
              fontWeight: FontWeight.w800,
              fontSize: 12,
              color: AppColors.textPrimary,
            ),
            textAlign: TextAlign.center,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
          const SizedBox(height: 6),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
            decoration: BoxDecoration(
              color: !category.known
                  ? AppColors.bgInput
                  : category.today
                      ? AppColors.primarySoft
                      : AppColors.statusWarningBg,
              borderRadius: BorderRadius.circular(6),
            ),
            child: Text(
              !category.known
                  ? '확인 필요'
                  : category.activeNow
                      ? '배출 가능'
                      : category.today
                          ? '오늘 일정'
                          : (category.next ?? '휴무'),
              style: TextStyle(
                fontSize: 10.5,
                fontWeight: FontWeight.w700,
                color: !category.known
                    ? AppColors.textSecondary
                    : category.today
                        ? AppColors.deepForest
                        : AppColors.statusWarning,
              ),
              textAlign: TextAlign.center,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ),
          const SizedBox(height: 6),
          Column(
            children: [
              Text(
                daysText,
                style: const TextStyle(
                  fontSize: 10.5,
                  color: AppColors.textSecondary,
                ),
                textAlign: TextAlign.center,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              const SizedBox(height: 1),
              Text(
                timeText,
                style: const TextStyle(
                  fontSize: 10,
                  color: AppColors.textTertiary,
                ),
                textAlign: TextAlign.center,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ],
          ),
        ],
      ),
    );
  }
}
