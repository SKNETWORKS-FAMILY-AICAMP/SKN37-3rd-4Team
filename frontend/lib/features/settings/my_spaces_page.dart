import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/auth_controller.dart';
import '../../core/location_service.dart';
import '../../core/recycle_api_client.dart';
import '../../shared/region_picker_sheet.dart';
import '../../shared/skeleton_box.dart';
import 'my_managed_spaces_page.dart';
import 'nearby_spaces_page.dart';

/// 설정 > 내 공간 관리 (집 · 직장 · 자주 가는 곳) 서브 페이지.
class MySpacesPage extends StatefulWidget {
  const MySpacesPage({
    super.key,
    required this.apiClient,
    required this.authController,
    required this.currentRegion,
    required this.activeSessionId,
    required this.guestActiveSpace,
    this.locationFetcher,
    required this.onSpacesChanged,
    required this.onGuestSpaceApplied,
  });

  final RecycleApiClient apiClient;
  final AuthController authController;
  final RegionSelection currentRegion;
  final String? activeSessionId;
  final SharedSpace? guestActiveSpace;
  final GpsLocationFetcher? locationFetcher;
  final VoidCallback onSpacesChanged;
  final ValueChanged<SharedSpace?> onGuestSpaceApplied;

  @override
  State<MySpacesPage> createState() => _MySpacesPageState();
}

class _MySpacesPageState extends State<MySpacesPage> {
  List<UserSpace> _mySpaces = const [];
  List<SharedSpace> _managedSpaces = const [];
  bool _loading = true;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadData();
  }

  Future<void> _loadData() async {
    if (!widget.authController.isLoggedIn) {
      setState(() {
        _loading = false;
        _mySpaces = const [];
        _managedSpaces = const [];
      });
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.apiClient.fetchMySpaces(),
        widget.apiClient.fetchMyManagedSpaces(),
      ]);
      if (!mounted) return;
      final myRes =
          results[0] as ({int? activeUserSpaceId, List<UserSpace> items});
      final managed = results[1] as List<SharedSpace>;
      setState(() {
        _mySpaces = myRes.items;
        _managedSpaces = managed;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '공간 목록을 불러오지 못했습니다: $e';
        _loading = false;
      });
    }
  }

  Future<void> _activateSpace(UserSpace space) async {
    setState(() => _busy = true);
    try {
      await widget.apiClient.activateMySpace(space.id);
      widget.onSpacesChanged();
      await _loadData();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('\'${space.spaceName}\' 공간으로 전환했어요.')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('공간 전환 실패: $e')),
      );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _deleteSpace(UserSpace space) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text(
          '공간 삭제',
          style: TextStyle(fontSize: 16.5, fontWeight: FontWeight.w800),
        ),
        content: Text('\'${space.spaceName}\' 공간을 내 목록에서 삭제할까요?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('취소'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            style: FilledButton.styleFrom(backgroundColor: AppColors.dangerText),
            child: const Text('삭제'),
          ),
        ],
      ),
    );
    if (ok != true) return;
    setState(() => _busy = true);
    try {
      await widget.apiClient.deleteMySpace(space.id);
      widget.onSpacesChanged();
      await _loadData();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('공간 삭제 실패: $e')),
      );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _openPersonalSpaceDialog({UserSpace? existing}) async {
    String label = existing?.label ?? '집';
    final nameCtrl = TextEditingController(text: existing?.spaceName ?? '');
    final rulesCtrl =
        TextEditingController(text: existing?.rules.join('\n') ?? '');
    RegionSelection pickedRegion = existing != null
        ? RegionSelection(
            province: existing.province ?? '',
            district: existing.district ?? '',
            neighborhood: existing.neighborhood ?? '',
          )
        : widget.currentRegion;

    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      backgroundColor: AppColors.bgCanvas,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => SafeArea(
          child: Padding(
            padding: EdgeInsets.fromLTRB(
              18,
              4,
              18,
              MediaQuery.of(ctx).viewInsets.bottom + 18,
            ),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    existing == null ? '직접 공간 추가' : '내 공간 수정',
                    style: const TextStyle(
                      fontSize: 17.5,
                      fontWeight: FontWeight.w800,
                      color: AppColors.textPrimary,
                    ),
                  ),
                  const SizedBox(height: 12),
                  Wrap(
                    spacing: 8,
                    children: ['집', '직장', '자주 가는 곳'].map((preset) {
                      final selected = label == preset;
                      return ChoiceChip(
                        label: Text(preset),
                        selected: selected,
                        selectedColor: AppColors.primarySoft,
                        onSelected: (_) => setModalState(() => label = preset),
                      );
                    }).toList(),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: nameCtrl,
                    decoration: const InputDecoration(
                      labelText: '공간 이름',
                      hintText: '예: 서초 OO아파트 101동',
                    ),
                  ),
                  const SizedBox(height: 10),
                  OutlinedButton.icon(
                    onPressed: () async {
                      final res = await showRegionPickerSheet(
                        ctx,
                        apiClient: widget.apiClient,
                        current: pickedRegion,
                        locationFetcher: widget.locationFetcher,
                      );
                      if (res != null) {
                        setModalState(() => pickedRegion = res);
                      }
                    },
                    icon: const Icon(Icons.location_on_outlined, size: 17),
                    label: Text(
                      pickedRegion.regionText.isEmpty
                          ? '행정구역 선택 (시·구)'
                          : '행정구역: ${pickedRegion.regionText}',
                    ),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: rulesCtrl,
                    minLines: 3,
                    maxLines: 6,
                    decoration: const InputDecoration(
                      labelText: '우리 공간 전용 규칙 (줄바꿈으로 구분)',
                      hintText: '예:\n투명 페트병은 경비실 옆 전용 수거함\n종이팩은 매주 화요일 별도 배출',
                    ),
                  ),
                  const SizedBox(height: 14),
                  FilledButton(
                    onPressed: () async {
                      final name = nameCtrl.text.trim();
                      if (name.isEmpty) return;
                      final rules = rulesCtrl.text
                          .split('\n')
                          .map((e) => e.trim())
                          .where((e) => e.isNotEmpty)
                          .toList();
                      try {
                        if (existing == null) {
                          await widget.apiClient.addMySpace(
                            label: label,
                            customSpaceName: name,
                            customRules: rules,
                            province: pickedRegion.province,
                            district: pickedRegion.district,
                            neighborhood: pickedRegion.neighborhood,
                            activate: true,
                          );
                        } else {
                          await widget.apiClient.updateMySpace(
                            existing.id,
                            label: label,
                            customSpaceName: name,
                            customRules: rules,
                            province: pickedRegion.province,
                            district: pickedRegion.district,
                            neighborhood: pickedRegion.neighborhood,
                          );
                        }
                        if (ctx.mounted) Navigator.of(ctx).pop(true);
                      } catch (e) {
                        if (ctx.mounted) {
                          ScaffoldMessenger.of(ctx).showSnackBar(
                            SnackBar(content: Text('저장 실패: $e')),
                          );
                        }
                      }
                    },
                    child: const Text('저장하고 적용하기'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
    nameCtrl.dispose();
    rulesCtrl.dispose();
    if (saved == true) {
      widget.onSpacesChanged();
      await _loadData();
    }
  }

  Future<void> _openNearbySpaces({bool focusQr = false}) async {
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => NearbySpacesPage(
          apiClient: widget.apiClient,
          authController: widget.authController,
          currentRegion: widget.currentRegion,
          activeSessionId: widget.activeSessionId,
          locationFetcher: widget.locationFetcher,
          initialFocusQr: focusQr,
          onSpaceApplied: (shared) {
            if (widget.authController.isLoggedIn) {
              widget.onSpacesChanged();
              _loadData();
            } else {
              widget.onGuestSpaceApplied(shared);
            }
          },
        ),
      ),
    );
    if (mounted) _loadData();
  }

  Future<void> _openManagedSpaces() async {
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => MyManagedSpacesPage(
          apiClient: widget.apiClient,
          currentRegion: widget.currentRegion,
          locationFetcher: widget.locationFetcher,
          onSpacesUpdated: () {
            widget.onSpacesChanged();
            _loadData();
          },
        ),
      ),
    );
    if (mounted) _loadData();
  }

  @override
  Widget build(BuildContext context) {
    final isLoggedIn = widget.authController.isLoggedIn;
    final openReports = _managedSpaces.fold<int>(
      0,
      (sum, s) => sum + s.openReportCount,
    );

    return Scaffold(
      backgroundColor: AppColors.bgCanvas,
      appBar: AppBar(
        title: const Text(
          '내 공간 관리',
          style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
        ),
        backgroundColor: AppColors.bgCanvas,
        surfaceTintColor: Colors.transparent,
        bottom: const PreferredSize(
          preferredSize: Size.fromHeight(1),
          child: Divider(height: 1, color: AppColors.borderGray),
        ),
      ),
      body: _loading
          ? ListView(
              padding: const EdgeInsets.all(16),
              children: const [
                SkeletonCard(height: 92),
                SizedBox(height: 10),
                SkeletonCard(height: 92),
              ],
            )
          : ListView(
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
              children: [
                const Text(
                  '집 · 직장 · 자주 가는 곳',
                  style: TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w800,
                    color: AppColors.textPrimary,
                  ),
                ),
                const SizedBox(height: 4),
                const Text(
                  '공간을 전환하면 지점 규칙과 행정구역이 함께 연동됩니다.',
                  style: TextStyle(
                    fontSize: 12.5,
                    color: AppColors.textSecondary,
                  ),
                ),
                const SizedBox(height: 14),
                if (!isLoggedIn) ...[
                  Container(
                    padding: const EdgeInsets.all(15),
                    decoration: BoxDecoration(
                      color: AppColors.bgSubtle,
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(color: AppColors.borderGray),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          widget.guestActiveSpace != null
                              ? '현재 적용 중인 게스트 공간: ${widget.guestActiveSpace!.name}'
                              : '게스트 모드로 이용 중이에요',
                          style: const TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w800,
                            color: AppColors.textPrimary,
                          ),
                        ),
                        const SizedBox(height: 6),
                        const Text(
                          '게스트도 주변 등록 공간 검색이나 QR 코드로 이번 세션에 규칙을 바로 적용할 수 있어요. 여러 공간을 저장·전환하려면 로그인해 주세요.',
                          style: TextStyle(
                            fontSize: 12.5,
                            height: 1.45,
                            color: AppColors.textSecondary,
                          ),
                        ),
                        if (widget.guestActiveSpace != null) ...[
                          const SizedBox(height: 10),
                          OutlinedButton(
                            onPressed: () {
                              widget.onGuestSpaceApplied(null);
                              setState(() {});
                            },
                            child: const Text('게스트 공간 적용 해제'),
                          ),
                        ],
                      ],
                    ),
                  ),
                ] else if (_error != null) ...[
                  Text(_error!, style: const TextStyle(color: AppColors.dangerText)),
                ] else if (_mySpaces.isEmpty) ...[
                  Container(
                    padding: const EdgeInsets.all(18),
                    decoration: BoxDecoration(
                      color: AppColors.bgSubtle,
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(color: AppColors.borderGray),
                    ),
                    child: const Text(
                      '저장된 공간이 아직 없어요. 주변 공간을 구독하거나 집·직장 규칙을 직접 추가해 보세요.',
                      style: TextStyle(
                        fontSize: 13,
                        height: 1.45,
                        color: AppColors.textSecondary,
                      ),
                    ),
                  ),
                ] else ...[
                  for (final space in _mySpaces) ...[
                    _UserSpaceCard(
                      space: space,
                      busy: _busy,
                      onActivate: () => _activateSpace(space),
                      onEdit: space.isSharedSpace
                          ? null
                          : () => _openPersonalSpaceDialog(existing: space),
                      onDelete: () => _deleteSpace(space),
                    ),
                    const SizedBox(height: 10),
                  ],
                ],
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: FilledButton.icon(
                        onPressed: () => _openNearbySpaces(focusQr: false),
                        style: FilledButton.styleFrom(
                          backgroundColor: AppColors.seedGreen,
                          padding: const EdgeInsets.symmetric(vertical: 13),
                        ),
                        icon: const Icon(Icons.near_me_outlined, size: 17),
                        label: const Text(
                          '내 주변 공간 검색',
                          style: TextStyle(fontWeight: FontWeight.w700),
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: FilledButton.tonalIcon(
                        onPressed: () => _openNearbySpaces(focusQr: true),
                        style: FilledButton.styleFrom(
                          backgroundColor: AppColors.primarySoft,
                          foregroundColor: AppColors.deepForest,
                          padding: const EdgeInsets.symmetric(vertical: 13),
                        ),
                        icon: const Icon(Icons.qr_code_scanner_rounded, size: 17),
                        label: const Text(
                          '탕비실 QR 스캔',
                          style: TextStyle(fontWeight: FontWeight.w700),
                        ),
                      ),
                    ),
                  ],
                ),
                if (isLoggedIn) ...[
                  const SizedBox(height: 10),
                  OutlinedButton.icon(
                    onPressed: () => _openPersonalSpaceDialog(),
                    style: OutlinedButton.styleFrom(
                      padding: const EdgeInsets.symmetric(vertical: 12),
                    ),
                    icon: const Icon(Icons.add_home_outlined, size: 18),
                    label: const Text(
                      '집 · 개인 공간 직접 추가',
                      style: TextStyle(fontWeight: FontWeight.w700),
                    ),
                  ),
                  const SizedBox(height: 16),
                  InkWell(
                    onTap: _openManagedSpaces,
                    borderRadius: BorderRadius.circular(14),
                    child: Container(
                      padding: const EdgeInsets.all(15),
                      decoration: BoxDecoration(
                        color: AppColors.primarySoft,
                        borderRadius: BorderRadius.circular(14),
                        border: Border.all(color: AppColors.primaryBorder),
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  '내 관리 공간 (${_managedSpaces.length}곳)',
                                  style: const TextStyle(
                                    fontSize: 14.5,
                                    fontWeight: FontWeight.w800,
                                    color: AppColors.textPrimary,
                                  ),
                                ),
                                const SizedBox(height: 4),
                                const Text(
                                  '규칙 편집 · 안내문 AI 재추출 · QR 복사 · 인증 현황',
                                  style: TextStyle(
                                    fontSize: 12,
                                    color: AppColors.textSecondary,
                                  ),
                                ),
                                if (openReports > 0) ...[
                                  const SizedBox(height: 4),
                                  Text(
                                    '• 입주자 수정 제보 $openReports건 대기 중',
                                    style: const TextStyle(
                                      fontSize: 12,
                                      fontWeight: FontWeight.w700,
                                      color: AppColors.deepForest,
                                    ),
                                  ),
                                ],
                              ],
                            ),
                          ),
                          Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 11,
                              vertical: 6,
                            ),
                            decoration: BoxDecoration(
                              color: AppColors.bgCanvas,
                              borderRadius: BorderRadius.circular(16),
                              border: Border.all(color: AppColors.primaryBorder),
                            ),
                            child: const Text(
                              '관리 ›',
                              style: TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w800,
                                color: AppColors.deepForest,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ],
            ),
    );
  }
}

class _UserSpaceCard extends StatelessWidget {
  const _UserSpaceCard({
    required this.space,
    required this.busy,
    required this.onActivate,
    required this.onDelete,
    this.onEdit,
  });

  final UserSpace space;
  final bool busy;
  final VoidCallback onActivate;
  final VoidCallback onDelete;
  final VoidCallback? onEdit;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: space.isActive ? AppColors.primarySoft : AppColors.bgCanvas,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(
          color: space.isActive ? AppColors.seedGreen : AppColors.borderGray,
          width: space.isActive ? 1.4 : 1,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: space.isActive ? AppColors.seedGreen : AppColors.bgInput,
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(
                  space.label,
                  style: TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.w700,
                    color: space.isActive ? Colors.white : AppColors.textPrimary,
                  ),
                ),
              ),
              const SizedBox(width: 6),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: AppColors.bgCanvas,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(
                    color: space.isVerified
                        ? AppColors.primaryBorder
                        : AppColors.borderGray,
                  ),
                ),
                child: Text(
                  space.isVerified ? '✓ ${space.badgeLabel}' : space.badgeLabel,
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w700,
                    color: space.isVerified
                        ? AppColors.deepForest
                        : AppColors.textSecondary,
                  ),
                ),
              ),
              const Spacer(),
              if (space.isActive)
                const Text(
                  '● 적용 중',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w800,
                    color: AppColors.seedGreen,
                  ),
                )
              else
                FilledButton.tonal(
                  onPressed: busy ? null : onActivate,
                  style: FilledButton.styleFrom(
                    backgroundColor: AppColors.bgInput,
                    foregroundColor: AppColors.textPrimary,
                    padding:
                        const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                    minimumSize: Size.zero,
                  ),
                  child: const Text(
                    '전환',
                    style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            space.spaceName,
            style: const TextStyle(
              fontSize: 15,
              fontWeight: FontWeight.w800,
              color: AppColors.textPrimary,
            ),
          ),
          const SizedBox(height: 4),
          Row(
            children: [
              Expanded(
                child: Text(
                  [
                    if (space.regionSummary.isNotEmpty) space.regionSummary,
                    '규칙 ${space.rules.length}개',
                    if (space.isSharedSpace) '실시간 동기화',
                  ].join(' · '),
                  style: const TextStyle(
                    fontSize: 12,
                    color: AppColors.textSecondary,
                  ),
                ),
              ),
              if (onEdit != null)
                TextButton(
                  onPressed: busy ? null : onEdit,
                  style: TextButton.styleFrom(
                    padding: const EdgeInsets.symmetric(horizontal: 8),
                    minimumSize: Size.zero,
                  ),
                  child: const Text('수정', style: TextStyle(fontSize: 12)),
                ),
              TextButton(
                onPressed: busy ? null : onDelete,
                style: TextButton.styleFrom(
                  foregroundColor: AppColors.dangerText,
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  minimumSize: Size.zero,
                ),
                child: const Text('삭제', style: TextStyle(fontSize: 12)),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
