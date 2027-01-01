import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/auth_controller.dart';
import '../../core/location_service.dart';
import '../../core/recycle_api_client.dart';
import '../../shared/qr_scanner_page.dart';
import '../../shared/skeleton_box.dart';

/// 주변 등록 공간 검색 및 QR 토큰으로 공유 공간 규칙을 적용·구독하는 페이지.
class NearbySpacesPage extends StatefulWidget {
  const NearbySpacesPage({
    super.key,
    required this.apiClient,
    required this.authController,
    required this.currentRegion,
    required this.activeSessionId,
    this.locationFetcher,
    this.initialFocusQr = false,
    required this.onSpaceApplied,
  });

  final RecycleApiClient apiClient;
  final AuthController authController;
  final RegionSelection currentRegion;
  final String? activeSessionId;
  final GpsLocationFetcher? locationFetcher;
  final bool initialFocusQr;
  final ValueChanged<SharedSpace> onSpaceApplied;

  @override
  State<NearbySpacesPage> createState() => _NearbySpacesPageState();
}

class _NearbySpacesPageState extends State<NearbySpacesPage> {
  final TextEditingController _searchCtrl = TextEditingController();
  final TextEditingController _qrCtrl = TextEditingController();
  List<SharedSpace> _spaces = const [];
  bool _loading = true;
  bool _usingGps = false;
  double? _lat;
  double? _lng;
  String? _error;

  @override
  void initState() {
    super.initState();
    _searchSpaces();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    _qrCtrl.dispose();
    super.dispose();
  }

  Future<void> _fetchGpsAndSearch() async {
    setState(() => _usingGps = true);
    try {
      final pos = widget.locationFetcher != null
          ? await widget.locationFetcher!()
          : await fetchCurrentGpsCoordinates();
      if (!mounted) return;
      _lat = pos.lat;
      _lng = pos.lng;
      await _searchSpaces();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('GPS 위치를 가져오지 못했습니다: $e')),
      );
    } finally {
      if (mounted) setState(() => _usingGps = false);
    }
  }

  Future<void> _searchSpaces() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final items = await widget.apiClient.fetchNearbySpaces(
        lat: _lat,
        lng: _lng,
        query: _searchCtrl.text,
        province: _lat == null ? widget.currentRegion.province : null,
        district: _lat == null ? widget.currentRegion.district : null,
      );
      if (!mounted) return;
      setState(() {
        _spaces = items;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '주변 공간을 불러오지 못했습니다: $e';
        _loading = false;
      });
    }
  }

  Future<void> _openQrScanner() async {
    final scanned = await Navigator.of(context).push<String>(
      MaterialPageRoute<String>(builder: (_) => const QrScannerPage()),
    );
    if (scanned == null || scanned.trim().isEmpty || !mounted) return;
    _qrCtrl.text = scanned.trim();
    await _lookupByQr();
  }

  Future<void> _lookupByQr() async {
    final token = _qrCtrl.text.trim();
    if (token.isEmpty) return;
    try {
      final space = await widget.apiClient.fetchSpaceByQr(token);
      if (!mounted) return;
      await _confirmApplySpace(space);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('QR 토큰을 찾을 수 없습니다: $e')),
      );
    }
  }

  Future<void> _confirmApplySpace(SharedSpace space) async {
    String selectedLabel = '직장';
    final confirmed = await showModalBottomSheet<bool>(
      context: context,
      showDragHandle: true,
      backgroundColor: AppColors.bgCanvas,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(18, 4, 18, 20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        space.name,
                        style: const TextStyle(
                          fontSize: 17,
                          fontWeight: FontWeight.w800,
                          color: AppColors.textPrimary,
                        ),
                      ),
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 8,
                        vertical: 3,
                      ),
                      decoration: BoxDecoration(
                        color: space.isVerified
                            ? AppColors.primarySoft
                            : AppColors.bgInput,
                        borderRadius: BorderRadius.circular(999),
                      ),
                      child: Text(
                        space.isVerified
                            ? '✓ ${space.statusLabel}'
                            : space.statusLabel,
                        style: TextStyle(
                          fontSize: 11.5,
                          fontWeight: FontWeight.w700,
                          color: space.isVerified
                              ? AppColors.deepForest
                              : AppColors.textSecondary,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Text(
                  [space.regionSummary, space.address]
                      .where((e) => e.trim().isNotEmpty)
                      .join(' · '),
                  style: const TextStyle(
                    fontSize: 12.5,
                    color: AppColors.textSecondary,
                  ),
                ),
                const SizedBox(height: 12),
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: AppColors.bgSubtle,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: AppColors.borderGray),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '등록된 규칙 (${space.rules.length}건)',
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w800,
                          color: AppColors.textSecondary,
                        ),
                      ),
                      const SizedBox(height: 6),
                      if (space.rules.isEmpty)
                        const Text(
                          '등록된 세부 규칙이 없습니다.',
                          style: TextStyle(
                            fontSize: 12.5,
                            color: AppColors.textTertiary,
                          ),
                        )
                      else
                        for (final r in space.rules.take(5))
                          Padding(
                            padding: const EdgeInsets.only(bottom: 4),
                            child: Text(
                              '• $r',
                              style: const TextStyle(
                                fontSize: 13,
                                color: AppColors.textPrimary,
                              ),
                            ),
                          ),
                    ],
                  ),
                ),
                if (widget.authController.isLoggedIn) ...[
                  const SizedBox(height: 12),
                  const Text(
                    '저장할 라벨 선택',
                    style: TextStyle(
                      fontSize: 12.5,
                      fontWeight: FontWeight.w700,
                      color: AppColors.textSecondary,
                    ),
                  ),
                  const SizedBox(height: 6),
                  Wrap(
                    spacing: 8,
                    children: ['직장', '집', '자주 가는 곳'].map((preset) {
                      return ChoiceChip(
                        label: Text(preset),
                        selected: selectedLabel == preset,
                        selectedColor: AppColors.primarySoft,
                        onSelected: (_) =>
                            setModalState(() => selectedLabel = preset),
                      );
                    }).toList(),
                  ),
                ],
                const SizedBox(height: 14),
                FilledButton(
                  onPressed: () => Navigator.of(ctx).pop(true),
                  child: Text(
                    widget.authController.isLoggedIn
                        ? '내 공간에 구독하고 바로 적용'
                        : '현재 세션에 바로 적용하기 (게스트)',
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );

    if (confirmed != true || !mounted) return;
    try {
      if (widget.authController.isLoggedIn) {
        await widget.apiClient.addMySpace(
          label: selectedLabel,
          spaceId: space.id,
          activate: true,
        );
      } else if (widget.activeSessionId != null &&
          widget.activeSessionId!.isNotEmpty) {
        await widget.apiClient.setSessionActiveSpace(
          widget.activeSessionId!,
          space.id,
        );
      }
      widget.onSpaceApplied(space);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('\'${space.name}\' 규칙이 적용되었습니다.')),
      );
      Navigator.of(context).pop();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('공간 적용 실패: $e')),
      );
    }
  }

  Future<void> _openReportDialog(SharedSpace space) async {
    if (!widget.authController.isLoggedIn) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('규칙 수정 제보는 로그인 후 이용할 수 있어요.')),
      );
      return;
    }
    final ctrl = TextEditingController();
    final msg = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(
          '${space.name} 규칙 제보',
          style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800),
        ),
        content: TextField(
          controller: ctrl,
          minLines: 3,
          maxLines: 5,
          decoration: const InputDecoration(
            hintText: '바뀐 분리배출 규칙이나 수정이 필요한 내용을 알려주세요.',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('취소'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(ctrl.text.trim()),
            child: const Text('제보 보내기'),
          ),
        ],
      ),
    );
    ctrl.dispose();
    if (msg == null || msg.length < 2) return;
    try {
      await widget.apiClient.submitSpaceReport(space.id, msg);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('공간 관리자에게 수정 제보를 보냈어요.')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('제보 전송 실패: $e')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.bgCanvas,
      appBar: AppBar(
        title: const Text(
          '주변 등록 공간 & QR',
          style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
        ),
        backgroundColor: AppColors.bgCanvas,
        surfaceTintColor: Colors.transparent,
        bottom: const PreferredSize(
          preferredSize: Size.fromHeight(1),
          child: Divider(height: 1, color: AppColors.borderGray),
        ),
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 28),
        children: [
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: AppColors.primarySoft,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: AppColors.primaryBorder),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const Expanded(
                      child: Text(
                        '탕비실 QR 코드로 바로 연결',
                        style: TextStyle(
                          fontSize: 13.5,
                          fontWeight: FontWeight.w800,
                          color: AppColors.deepForest,
                        ),
                      ),
                    ),
                    FilledButton.icon(
                      onPressed: _openQrScanner,
                      style: FilledButton.styleFrom(
                        backgroundColor: AppColors.seedGreen,
                        padding: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 8,
                        ),
                        minimumSize: Size.zero,
                        tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                      ),
                      icon: const Icon(Icons.qr_code_scanner_rounded, size: 16),
                      label: const Text(
                        '카메라 스캔',
                        style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _qrCtrl,
                        autofocus: widget.initialFocusQr,
                        decoration: InputDecoration(
                          isDense: true,
                          filled: true,
                          fillColor: AppColors.bgCanvas,
                          hintText: '또는 QR 토큰 직접 입력 (예: sp_...)',
                          border: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(10),
                            borderSide: BorderSide.none,
                          ),
                        ),
                        onSubmitted: (_) => _lookupByQr(),
                      ),
                    ),
                    const SizedBox(width: 8),
                    FilledButton(
                      onPressed: _lookupByQr,
                      child: const Text('조회'),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _searchCtrl,
                  textInputAction: TextInputAction.search,
                  onSubmitted: (_) => _searchSpaces(),
                  decoration: InputDecoration(
                    isDense: true,
                    filled: true,
                    fillColor: AppColors.bgInput,
                    hintText: '건물명·지점명 검색 (예: 패스트파이브 강남)',
                    prefixIcon: const Icon(Icons.search_rounded, size: 19),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                      borderSide: BorderSide.none,
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              OutlinedButton.icon(
                onPressed: _usingGps ? null : _fetchGpsAndSearch,
                icon: _usingGps
                    ? const SizedBox(
                        width: 14,
                        height: 14,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.my_location_rounded, size: 16),
                label: const Text('내 주변'),
              ),
            ],
          ),
          const SizedBox(height: 14),
          if (_loading) ...[
            const SkeletonCard(height: 92),
            const SizedBox(height: 10),
            const SkeletonCard(height: 92),
          ] else if (_error != null) ...[
            Text(_error!, style: const TextStyle(color: AppColors.dangerText)),
          ] else if (_spaces.isEmpty) ...[
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                color: AppColors.bgSubtle,
                borderRadius: BorderRadius.circular(14),
                border: Border.all(color: AppColors.borderGray),
              ),
              child: const Text(
                '조건에 맞는 등록 공간이 아직 없어요. 다른 키워드로 검색하거나 우리 공간을 직접 등록해 보세요.',
                style: TextStyle(
                  fontSize: 13,
                  height: 1.45,
                  color: AppColors.textSecondary,
                ),
              ),
            ),
          ] else ...[
            for (final s in _spaces) ...[
              Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: AppColors.bgCanvas,
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: AppColors.borderGray),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 8,
                            vertical: 3,
                          ),
                          decoration: BoxDecoration(
                            color: s.isVerified
                                ? AppColors.primarySoft
                                : AppColors.bgInput,
                            borderRadius: BorderRadius.circular(8),
                          ),
                          child: Text(
                            s.isVerified ? '✓ ${s.statusLabel}' : s.statusLabel,
                            style: TextStyle(
                              fontSize: 11,
                              fontWeight: FontWeight.w700,
                              color: s.isVerified
                                  ? AppColors.deepForest
                                  : AppColors.textSecondary,
                            ),
                          ),
                        ),
                        const SizedBox(width: 6),
                        Text(
                          s.spaceTypeLabel,
                          style: const TextStyle(
                            fontSize: 11.5,
                            color: AppColors.textTertiary,
                          ),
                        ),
                        const Spacer(),
                        if (s.distanceM != null)
                          Text(
                            s.distanceM! >= 1000
                                ? '${(s.distanceM! / 1000).toStringAsFixed(1)}km'
                                : '${s.distanceM}m',
                            style: const TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                              color: AppColors.seedGreen,
                            ),
                          ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Text(
                      s.name,
                      style: const TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w800,
                        color: AppColors.textPrimary,
                      ),
                    ),
                    const SizedBox(height: 3),
                    Text(
                      '${s.regionSummary} · 규칙 ${s.rules.length}개 · 구독자 ${s.subscriberCount}명',
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppColors.textSecondary,
                      ),
                    ),
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        Expanded(
                          child: FilledButton.tonal(
                            onPressed: () => _confirmApplySpace(s),
                            style: FilledButton.styleFrom(
                              backgroundColor: AppColors.primarySoft,
                              foregroundColor: AppColors.deepForest,
                            ),
                            child: const Text(
                              '규칙 보기 · 적용',
                              style: TextStyle(fontWeight: FontWeight.w700),
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        OutlinedButton(
                          onPressed: () => _openReportDialog(s),
                          child: const Text('수정 제보'),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 10),
            ],
          ],
        ],
      ),
    );
  }
}
