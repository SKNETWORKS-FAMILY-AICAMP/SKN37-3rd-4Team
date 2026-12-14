import 'package:material_ui/material_ui.dart';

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
      return Card(
        margin: const EdgeInsets.fromLTRB(12, 6, 12, 2),
        color: const Color(0xFF1B4332),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          child: Row(
            children: [
              const Expanded(
                child: Text(
                  '오늘의 우리 동네 배출 일정 · 지역을 선택하면 바로 안내해 드려요',
                  style: TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w600),
                ),
              ),
              const SizedBox(width: 8),
              FilledButton.tonal(
                onPressed: widget.onTapSetRegion,
                style: FilledButton.styleFrom(
                  visualDensity: VisualDensity.compact,
                  padding: const EdgeInsets.symmetric(horizontal: 10),
                ),
                child: const Text('지역 설정', style: TextStyle(fontSize: 12)),
              ),
            ],
          ),
        ),
      );
    }

    if (_loading) {
      return const Padding(
        padding: EdgeInsets.all(12),
        child: LinearProgressIndicator(),
      );
    }

    if (_error != null) {
      return Card(
        margin: const EdgeInsets.fromLTRB(12, 8, 12, 4),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Text(_error!, style: const TextStyle(color: Colors.red)),
        ),
      );
    }

    final sched = _schedule;
    if (sched == null) return const SizedBox.shrink();

    final todayItems = sched.categories.where((c) => c.today).toList();
    final compactChips = sched.categories.map((c) {
      final icon = !c.known
          ? '❓'
          : c.today
              ? '✅'
              : '⏳';
      return '${c.label} $icon';
    }).join(' · ');

    if (!_expanded) {
      return Card(
        margin: const EdgeInsets.fromLTRB(12, 6, 12, 2),
        color: const Color(0xFF143D30),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        child: InkWell(
          borderRadius: BorderRadius.circular(12),
          onTap: () => setState(() => _expanded = true),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '📅 ${sched.region} · ${sched.dateLabel}',
                        style: const TextStyle(
                          color: Colors.white,
                          fontWeight: FontWeight.w700,
                          fontSize: 12,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        compactChips,
                        style: const TextStyle(color: Color(0xFFD1FAE5), fontSize: 11),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ],
                  ),
                ),
                const Text(
                  '자세히 ▾',
                  style: TextStyle(color: Colors.white70, fontSize: 11, fontWeight: FontWeight.w600),
                ),
              ],
            ),
          ),
        ),
      );
    }

    return Card(
      margin: const EdgeInsets.fromLTRB(12, 6, 12, 2),
      color: const Color(0xFF143D30),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      child: Padding(
        padding: const EdgeInsets.all(10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    '오늘: ${sched.dateLabel} · ${sched.region}',
                    style: const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w700,
                      fontSize: 12,
                    ),
                  ),
                ),
                InkWell(
                  onTap: () => setState(() => _expanded = false),
                  child: const Padding(
                    padding: EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                    child: Text(
                      '접기 ▲',
                      style: TextStyle(color: Colors.white70, fontSize: 11, fontWeight: FontWeight.w600),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Row(
              children: sched.categories
                  .map(
                    (cat) => Expanded(
                      child: Container(
                        margin: const EdgeInsets.symmetric(horizontal: 3),
                        padding: const EdgeInsets.all(8),
                        decoration: BoxDecoration(
                          color: cat.today
                              ? const Color(0xFFF0FDF4)
                              : const Color(0xFFFFFBEB),
                          borderRadius: BorderRadius.circular(10),
                          border: Border.all(
                            color: cat.today
                                ? const Color(0xFF22C55E)
                                : const Color(0xFFF59E0B),
                          ),
                        ),
                        child: Column(
                          children: [
                            Text(
                              cat.label,
                              style: const TextStyle(
                                fontWeight: FontWeight.w700,
                                fontSize: 12,
                              ),
                              textAlign: TextAlign.center,
                            ),
                            const SizedBox(height: 2),
                            Text(
                              !cat.known
                                  ? '확인 필요'
                                  : cat.activeNow
                                      ? '✅ 배출 가능'
                                      : cat.today
                                          ? '🟢 오늘 일정'
                                          : '⏳ ${cat.next ?? '휴무'}',
                              style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                              textAlign: TextAlign.center,
                            ),
                            if (cat.days != null)
                              Text(
                                cat.days!,
                                style: const TextStyle(fontSize: 10, color: Colors.black54),
                                textAlign: TextAlign.center,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                            if (cat.time != null)
                              Text(
                                cat.time!,
                                style: const TextStyle(fontSize: 10, color: Colors.black54),
                                textAlign: TextAlign.center,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                          ],
                        ),
                      ),
                    ),
                  )
                  .toList(),
            ),
            if (sched.needsNeighborhood) ...[
              const SizedBox(height: 6),
              const Text(
                '※ 읍·면·동을 선택하면 동별 정확한 배출 일정을 확인할 수 있습니다.',
                style: TextStyle(color: Color(0xFFFDE68A), fontSize: 11),
              ),
            ],
            if (todayItems.isNotEmpty) ...[
              const SizedBox(height: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                decoration: BoxDecoration(
                  color: const Color(0xFFFEF3C7),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(
                  '🔔 오늘 배출 일정: ${todayItems.map((c) => '${c.label}(${c.time ?? ''})').join(' · ')}',
                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                ),
              ),
            ],
            if (sched.nonCollectionDays.isNotEmpty || sched.departments.isNotEmpty)
              Theme(
                data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
                child: ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  dense: true,
                  iconColor: Colors.white70,
                  collapsedIconColor: Colors.white70,
                  title: const Text(
                    '배출 안내 및 출처',
                    style: TextStyle(color: Colors.white70, fontSize: 12),
                  ),
                  children: [
                    if (sched.nonCollectionDays.isNotEmpty)
                      Align(
                        alignment: Alignment.centerLeft,
                        child: Text(
                          '미수거일: ${sched.nonCollectionDays.join(' / ')}',
                          style: const TextStyle(color: Colors.white70, fontSize: 11),
                        ),
                      ),
                    if (sched.departments.isNotEmpty)
                      Align(
                        alignment: Alignment.centerLeft,
                        child: Text(
                          '담당 부서: ${sched.departments.join(' / ')}',
                          style: const TextStyle(color: Colors.white70, fontSize: 11),
                        ),
                      ),
                    if (sched.source.isNotEmpty)
                      Align(
                        alignment: Alignment.centerLeft,
                        child: Text(
                          '출처: ${sched.source}',
                          style: const TextStyle(color: Colors.white54, fontSize: 11),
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
