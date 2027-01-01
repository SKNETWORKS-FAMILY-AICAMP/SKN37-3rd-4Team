import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/auth_controller.dart';
import '../../core/recycle_api_client.dart';
import '../../shared/skeleton_box.dart';

/// 설정 > 알림 · 기본 언어 · GPS 설정 페이지.
class NotificationSettingsPage extends StatefulWidget {
  const NotificationSettingsPage({
    super.key,
    required this.apiClient,
    required this.authController,
    required this.initialSettings,
    required this.onSettingsUpdated,
  });

  final RecycleApiClient apiClient;
  final AuthController authController;
  final UserAppSettings initialSettings;
  final ValueChanged<UserAppSettings> onSettingsUpdated;

  @override
  State<NotificationSettingsPage> createState() =>
      _NotificationSettingsPageState();
}

class _NotificationSettingsPageState extends State<NotificationSettingsPage> {
  late UserAppSettings _settings;
  bool _loading = false;
  bool _saving = false;

  static const _langOptions = <String, String>{
    'auto': '자동 감지 (Auto)',
    'ko': '한국어',
    'en': 'English',
    'ja': '日本語',
    'zh': '中文',
  };

  static const _allNotifyItems = <String>[
    '재활용품',
    '일반쓰레기',
    '음식물쓰레기',
  ];

  TimeOfDay _parseNotifyTime(String raw) {
    final parts = raw.split(':');
    final h = parts.isNotEmpty ? int.tryParse(parts[0]) ?? 18 : 18;
    final m = parts.length > 1 ? int.tryParse(parts[1]) ?? 0 : 0;
    return TimeOfDay(hour: h.clamp(0, 23), minute: m.clamp(0, 59));
  }

  Future<void> _pickNotifyTime() async {
    final initial = _parseNotifyTime(_settings.scheduleNotifyTime);
    int selectedHour = initial.hour;
    int selectedMinute = initial.minute;
    final hourCtrl = FixedExtentScrollController(initialItem: selectedHour);
    final minuteCtrl = FixedExtentScrollController(initialItem: selectedMinute);

    final picked = await showModalBottomSheet<TimeOfDay>(
      context: context,
      showDragHandle: true,
      backgroundColor: AppColors.bgCanvas,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    const Text(
                      '배출 알림 시간',
                      style: TextStyle(
                        fontSize: 17,
                        fontWeight: FontWeight.w800,
                        color: AppColors.textPrimary,
                      ),
                    ),
                    const Spacer(),
                    Text(
                      '${selectedHour.toString().padLeft(2, '0')}:${selectedMinute.toString().padLeft(2, '0')}',
                      style: const TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w800,
                        color: AppColors.seedGreen,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                SizedBox(
                  height: 186,
                  child: Stack(
                    alignment: Alignment.center,
                    children: [
                      Padding(
                        padding: const EdgeInsets.only(top: 16),
                        child: Container(
                          height: 44,
                          decoration: BoxDecoration(
                            color: AppColors.primarySoft,
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: AppColors.primaryBorder),
                          ),
                        ),
                      ),
                      Row(
                        children: [
                          Expanded(
                            child: Column(
                              children: [
                                const Text(
                                  '시',
                                  style: TextStyle(
                                    fontSize: 12,
                                    fontWeight: FontWeight.w700,
                                    color: AppColors.textTertiary,
                                  ),
                                ),
                                Expanded(
                                  child: ListWheelScrollView.useDelegate(
                                    controller: hourCtrl,
                                    itemExtent: 42,
                                    perspective: 0.003,
                                    diameterRatio: 1.4,
                                    physics: const FixedExtentScrollPhysics(),
                                    onSelectedItemChanged: (idx) {
                                      setModalState(() => selectedHour = idx % 24);
                                    },
                                    childDelegate: ListWheelChildLoopingListDelegate(
                                      children: List.generate(24, (h) {
                                        final isSelected = h == selectedHour;
                                        return Center(
                                          child: Text(
                                            h.toString().padLeft(2, '0'),
                                            style: TextStyle(
                                              fontSize: isSelected ? 22 : 17,
                                              fontWeight: isSelected
                                                  ? FontWeight.w800
                                                  : FontWeight.w500,
                                              color: isSelected
                                                  ? AppColors.deepForest
                                                  : AppColors.textTertiary,
                                            ),
                                          ),
                                        );
                                      }),
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                          const Padding(
                            padding: EdgeInsets.only(top: 16),
                            child: Text(
                              ':',
                              style: TextStyle(
                                fontSize: 22,
                                fontWeight: FontWeight.w800,
                                color: AppColors.textPrimary,
                              ),
                            ),
                          ),
                          Expanded(
                            child: Column(
                              children: [
                                const Text(
                                  '분',
                                  style: TextStyle(
                                    fontSize: 12,
                                    fontWeight: FontWeight.w700,
                                    color: AppColors.textTertiary,
                                  ),
                                ),
                                Expanded(
                                  child: ListWheelScrollView.useDelegate(
                                    controller: minuteCtrl,
                                    itemExtent: 42,
                                    perspective: 0.003,
                                    diameterRatio: 1.4,
                                    physics: const FixedExtentScrollPhysics(),
                                    onSelectedItemChanged: (idx) {
                                      setModalState(
                                        () => selectedMinute = idx % 60,
                                      );
                                    },
                                    childDelegate: ListWheelChildLoopingListDelegate(
                                      children: List.generate(60, (m) {
                                        final isSelected = m == selectedMinute;
                                        return Center(
                                          child: Text(
                                            m.toString().padLeft(2, '0'),
                                            style: TextStyle(
                                              fontSize: isSelected ? 22 : 17,
                                              fontWeight: isSelected
                                                  ? FontWeight.w800
                                                  : FontWeight.w500,
                                              color: isSelected
                                                  ? AppColors.deepForest
                                                  : AppColors.textTertiary,
                                            ),
                                          ),
                                        );
                                      }),
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton(
                        onPressed: () => Navigator.of(ctx).pop(),
                        child: const Text('취소'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      flex: 2,
                      child: FilledButton(
                        onPressed: () => Navigator.of(ctx).pop(
                          TimeOfDay(hour: selectedHour, minute: selectedMinute),
                        ),
                        child: const Text('시간 저장'),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
    hourCtrl.dispose();
    minuteCtrl.dispose();
    if (picked == null || !mounted) return;
    final hh = picked.hour.toString().padLeft(2, '0');
    final mm = picked.minute.toString().padLeft(2, '0');
    await _saveSettings(_settings.copyWith(scheduleNotifyTime: '$hh:$mm'));
  }

  @override
  void initState() {
    super.initState();
    _settings = widget.initialSettings;
    if (widget.authController.isLoggedIn) {
      _refreshSettings();
    }
  }

  Future<void> _refreshSettings() async {
    setState(() => _loading = true);
    try {
      final fetched = await widget.apiClient.fetchUserSettings();
      if (!mounted) return;
      setState(() {
        _settings = fetched;
        _loading = false;
      });
      widget.onSettingsUpdated(fetched);
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _saveSettings(UserAppSettings next) async {
    setState(() {
      _settings = next;
      _saving = true;
    });
    widget.onSettingsUpdated(next);

    if (!widget.authController.isLoggedIn) {
      setState(() => _saving = false);
      return;
    }

    try {
      final saved = await widget.apiClient.updateUserSettings(
        scheduleNotifyEnabled: next.scheduleNotifyEnabled,
        scheduleNotifyTime: next.scheduleNotifyTime,
        scheduleNotifyItems: next.scheduleNotifyItems,
        spaceUpdateNotifyEnabled: next.spaceUpdateNotifyEnabled,
        gpsAutoSwitchSuggest: next.gpsAutoSwitchSuggest,
        managerNotifyEnabled: next.managerNotifyEnabled,
        defaultLanguage: next.defaultLanguage,
      );
      if (!mounted) return;
      setState(() {
        _settings = saved;
        _saving = false;
      });
      widget.onSettingsUpdated(saved);
    } catch (e) {
      if (!mounted) return;
      setState(() => _saving = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('설정 저장 실패: $e')),
      );
    }
  }

  void _toggleNotifyItem(String item) {
    final list = List<String>.from(_settings.scheduleNotifyItems);
    if (list.contains(item)) {
      if (list.length > 1) list.remove(item);
    } else {
      list.add(item);
    }
    _saveSettings(_settings.copyWith(scheduleNotifyItems: list));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.bgCanvas,
      appBar: AppBar(
        title: const Text(
          '알림 · 언어 · GPS 설정',
          style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
        ),
        backgroundColor: AppColors.bgCanvas,
        surfaceTintColor: Colors.transparent,
        actions: [
          if (_saving)
            const Padding(
              padding: EdgeInsets.only(right: 16),
              child: Center(
                child: SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
              ),
            ),
        ],
        bottom: const PreferredSize(
          preferredSize: Size.fromHeight(1),
          child: Divider(height: 1, color: AppColors.borderGray),
        ),
      ),
      body: _loading
          ? ListView(
              padding: const EdgeInsets.all(16),
              children: const [SkeletonCard(height: 120)],
            )
          : ListView(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 28),
              children: [
                if (!widget.authController.isLoggedIn) ...[
                  Container(
                    padding: const EdgeInsets.all(12),
                    margin: const EdgeInsets.only(bottom: 14),
                    decoration: BoxDecoration(
                      color: AppColors.bgSubtle,
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: AppColors.borderGray),
                    ),
                    child: const Text(
                      '게스트 모드에서는 현재 기기 세션에만 적용돼요. 로그인하면 계정에 설정이 저장됩니다.',
                      style: TextStyle(
                        fontSize: 12.5,
                        color: AppColors.textSecondary,
                      ),
                    ),
                  ),
                ],
                const Text(
                  '배출 일정 알림',
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w800,
                    color: AppColors.textSecondary,
                  ),
                ),
                const SizedBox(height: 8),
                Container(
                  decoration: BoxDecoration(
                    color: AppColors.bgCanvas,
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: AppColors.borderGray),
                  ),
                  child: Column(
                    children: [
                      SwitchListTile(
                        title: const Text(
                          '우리 동네 배출일 알림',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        subtitle: const Text(
                          '설정된 시간에 오늘 배출 품목을 알려드려요.',
                          style: TextStyle(fontSize: 12),
                        ),
                        activeThumbColor: AppColors.seedGreen,
                        value: _settings.scheduleNotifyEnabled,
                        onChanged: (v) => _saveSettings(
                          _settings.copyWith(scheduleNotifyEnabled: v),
                        ),
                      ),
                      if (_settings.scheduleNotifyEnabled) ...[
                        const Divider(height: 1, color: AppColors.borderGray),
                        Padding(
                          padding: const EdgeInsets.all(14),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text(
                                '알림 시간 (00:00 ~ 23:59)',
                                style: TextStyle(
                                  fontSize: 12.5,
                                  fontWeight: FontWeight.w700,
                                  color: AppColors.textSecondary,
                                ),
                              ),
                              const SizedBox(height: 8),
                              InkWell(
                                onTap: _pickNotifyTime,
                                borderRadius: BorderRadius.circular(12),
                                child: Container(
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 14,
                                    vertical: 11,
                                  ),
                                  decoration: BoxDecoration(
                                    color: AppColors.bgSubtle,
                                    borderRadius: BorderRadius.circular(12),
                                    border: Border.all(
                                      color: AppColors.borderGray,
                                    ),
                                  ),
                                  child: Row(
                                    children: [
                                      const Icon(
                                        Icons.access_time_rounded,
                                        size: 19,
                                        color: AppColors.seedGreen,
                                      ),
                                      const SizedBox(width: 10),
                                      Text(
                                        _settings.scheduleNotifyTime,
                                        style: const TextStyle(
                                          fontSize: 16,
                                          fontWeight: FontWeight.w800,
                                          color: AppColors.textPrimary,
                                        ),
                                      ),
                                      const Spacer(),
                                      const Text(
                                        '직접 선택 ›',
                                        style: TextStyle(
                                          fontSize: 12.5,
                                          fontWeight: FontWeight.w700,
                                          color: AppColors.seedGreen,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                              const SizedBox(height: 12),
                              const Text(
                                '알림 받을 품목',
                                style: TextStyle(
                                  fontSize: 12.5,
                                  fontWeight: FontWeight.w700,
                                  color: AppColors.textSecondary,
                                ),
                              ),
                              const SizedBox(height: 8),
                              Row(
                                children: [
                                  for (int i = 0; i < _allNotifyItems.length; i++) ...[
                                    if (i > 0) const SizedBox(width: 8),
                                    Expanded(
                                      child: Builder(
                                        builder: (context) {
                                          final item = _allNotifyItems[i];
                                          final selected = _settings
                                              .scheduleNotifyItems
                                              .contains(item);
                                          return InkWell(
                                            onTap: () => _toggleNotifyItem(item),
                                            borderRadius: BorderRadius.circular(10),
                                            child: AnimatedContainer(
                                              duration: const Duration(
                                                milliseconds: 160,
                                              ),
                                              height: 40,
                                              alignment: Alignment.center,
                                              decoration: BoxDecoration(
                                                color: selected
                                                    ? AppColors.primarySoft
                                                    : AppColors.bgSubtle,
                                                borderRadius: BorderRadius.circular(
                                                  10,
                                                ),
                                                border: Border.all(
                                                  color: selected
                                                      ? AppColors.seedGreen
                                                      : AppColors.borderGray,
                                                  width: selected ? 1.2 : 1.0,
                                                ),
                                              ),
                                              child: Text(
                                                item,
                                                maxLines: 1,
                                                overflow: TextOverflow.ellipsis,
                                                style: TextStyle(
                                                  fontSize: 13,
                                                  fontWeight: selected
                                                      ? FontWeight.w700
                                                      : FontWeight.w500,
                                                  color: selected
                                                      ? AppColors.deepForest
                                                      : AppColors.textSecondary,
                                                ),
                                              ),
                                            ),
                                          );
                                        },
                                      ),
                                    ),
                                  ],
                                ],
                              ),
                            ],
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                const Text(
                  '공간 및 위치 편의 기능',
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w800,
                    color: AppColors.textSecondary,
                  ),
                ),
                const SizedBox(height: 8),
                Container(
                  decoration: BoxDecoration(
                    color: AppColors.bgCanvas,
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: AppColors.borderGray),
                  ),
                  child: Column(
                    children: [
                      SwitchListTile(
                        title: const Text(
                          'GPS 주변 공간 전환 제안',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        subtitle: const Text(
                          '등록된 공간 근처에 도착하면 홈 배너로 부드럽게 제안해요.',
                          style: TextStyle(fontSize: 12),
                        ),
                        activeThumbColor: AppColors.seedGreen,
                        value: _settings.gpsAutoSwitchSuggest,
                        onChanged: (v) => _saveSettings(
                          _settings.copyWith(gpsAutoSwitchSuggest: v),
                        ),
                      ),
                      const Divider(height: 1, color: AppColors.borderGray),
                      SwitchListTile(
                        title: const Text(
                          '구독 공간 규칙 변경 알림',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        subtitle: const Text(
                          '관리자가 공간 규칙을 수정하면 알림으로 안내해 드려요.',
                          style: TextStyle(fontSize: 12),
                        ),
                        activeThumbColor: AppColors.seedGreen,
                        value: _settings.spaceUpdateNotifyEnabled,
                        onChanged: (v) => _saveSettings(
                          _settings.copyWith(spaceUpdateNotifyEnabled: v),
                        ),
                      ),
                      const Divider(height: 1, color: AppColors.borderGray),
                      SwitchListTile(
                        title: const Text(
                          '관리 공간 제보·인증 알림',
                          style: TextStyle(
                            fontSize: 14.5,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        activeThumbColor: AppColors.seedGreen,
                        value: _settings.managerNotifyEnabled,
                        onChanged: (v) => _saveSettings(
                          _settings.copyWith(managerNotifyEnabled: v),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                const Text(
                  '챗봇 기본 답변 언어',
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w800,
                    color: AppColors.textSecondary,
                  ),
                ),
                const SizedBox(height: 8),
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: AppColors.bgCanvas,
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: AppColors.borderGray),
                  ),
                  child: Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: _langOptions.entries.map((entry) {
                      return ChoiceChip(
                        label: Text(entry.value),
                        selected: _settings.defaultLanguage == entry.key,
                        selectedColor: AppColors.primarySoft,
                        onSelected: (_) => _saveSettings(
                          _settings.copyWith(defaultLanguage: entry.key),
                        ),
                      );
                    }).toList(),
                  ),
                ),
              ],
            ),
    );
  }
}
