import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/app_theme.dart';
import '../../core/location_service.dart';
import '../../core/recycle_api_client.dart';
import '../../shared/region_picker_sheet.dart';

/// 공유 공간 규칙 등록 · 수정 및 안내문 AI 자동 추출 페이지.
class SpaceRegisterPage extends StatefulWidget {
  const SpaceRegisterPage({
    super.key,
    required this.apiClient,
    required this.currentRegion,
    this.existingSpace,
    this.locationFetcher,
  });

  final RecycleApiClient apiClient;
  final RegionSelection currentRegion;
  final SharedSpace? existingSpace;
  final GpsLocationFetcher? locationFetcher;

  @override
  State<SpaceRegisterPage> createState() => _SpaceRegisterPageState();
}

class _SpaceRegisterPageState extends State<SpaceRegisterPage> {
  final TextEditingController _nameCtrl = TextEditingController();
  final TextEditingController _addressCtrl = TextEditingController();
  final TextEditingController _rulesCtrl = TextEditingController();
  final ImagePicker _picker = ImagePicker();

  String _spaceType = 'coworking';
  late RegionSelection _region;
  double? _lat;
  double? _lng;
  bool _extracting = false;
  bool _saving = false;
  String? _aiSummary;

  bool get _isEdit => widget.existingSpace != null;

  @override
  void initState() {
    super.initState();
    final s = widget.existingSpace;
    if (s != null) {
      _nameCtrl.text = s.name;
      _addressCtrl.text = s.address;
      _rulesCtrl.text = s.rules.join('\n');
      _spaceType = s.spaceType;
      _region = RegionSelection(
        province: s.province,
        district: s.district,
        neighborhood: s.neighborhood ?? '',
      );
      _lat = s.lat;
      _lng = s.lng;
    } else {
      _region = widget.currentRegion;
    }
  }

  @override
  void dispose() {
    _nameCtrl.dispose();
    _addressCtrl.dispose();
    _rulesCtrl.dispose();
    super.dispose();
  }

  Future<void> _extractFromPosterPhoto() async {
    final picked = await _picker.pickImage(
      source: ImageSource.gallery,
      maxWidth: 1600,
      imageQuality: 85,
    );
    if (picked == null) return;
    setState(() {
      _extracting = true;
      _aiSummary = null;
    });
    try {
      final bytes = await picked.readAsBytes();
      final result = await widget.apiClient.extractRulesFromPoster(
        imageBytes: bytes,
        filename: picked.name.isNotEmpty ? picked.name : 'poster.jpg',
      );
      if (!mounted) return;
      final existingLines = _rulesCtrl.text
          .split('\n')
          .map((e) => e.trim())
          .where((e) => e.isNotEmpty)
          .toList();
      final merged = <String>[...existingLines];
      for (final r in result.rules) {
        if (!merged.contains(r)) merged.add(r);
      }
      _rulesCtrl.text = merged.join('\n');
      if (_nameCtrl.text.trim().isEmpty &&
          (result.detectedSpaceName ?? '').trim().isNotEmpty) {
        _nameCtrl.text = result.detectedSpaceName!.trim();
      }
      setState(() {
        _aiSummary = result.summary.isNotEmpty
            ? result.summary
            : '안내문에서 규칙 ${result.ruleCount}건을 추출했어요.';
      });
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('안내문 AI 추출 실패: $e')),
      );
    } finally {
      if (mounted) setState(() => _extracting = false);
    }
  }

  Future<void> _attachGpsCoords() async {
    try {
      final pos = widget.locationFetcher != null
          ? await widget.locationFetcher!()
          : await fetchCurrentGpsCoordinates();
      if (!mounted) return;
      setState(() {
        _lat = pos.lat;
        _lng = pos.lng;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('현재 GPS 좌표를 공간 위치로 저장했어요.')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('GPS 위치 확인 실패: $e')),
      );
    }
  }

  Future<void> _save() async {
    final name = _nameCtrl.text.trim();
    if (name.length < 2) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('공간·지점 이름을 2자 이상 입력해 주세요.')),
      );
      return;
    }
    final rules = _rulesCtrl.text
        .split('\n')
        .map((e) => e.trim())
        .where((e) => e.isNotEmpty)
        .toList();

    setState(() => _saving = true);
    try {
      SharedSpace saved;
      if (_isEdit) {
        saved = await widget.apiClient.updateSharedSpace(
          widget.existingSpace!.id,
          name: name,
          spaceType: _spaceType,
          address: _addressCtrl.text,
          province: _region.province,
          district: _region.district,
          neighborhood: _region.neighborhood,
          lat: _lat,
          lng: _lng,
          rules: rules,
        );
      } else {
        saved = await widget.apiClient.createSharedSpace(
          name: name,
          spaceType: _spaceType,
          address: _addressCtrl.text,
          province: _region.province,
          district: _region.district,
          neighborhood: _region.neighborhood,
          lat: _lat,
          lng: _lng,
          rules: rules,
        );
      }
      if (!mounted) return;
      Navigator.of(context).pop(saved);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('공간 저장 실패: $e')),
      );
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    const types = <String, String>{
      'coworking': '공유오피스',
      'office': '회사·빌딩',
      'apartment': '아파트·주거',
      'campus': '학교·캠퍼스',
      'other': '기타 공간',
    };

    return Scaffold(
      backgroundColor: AppColors.bgCanvas,
      appBar: AppBar(
        title: Text(
          _isEdit ? '공유 공간 규칙 수정' : '공유 공간 규칙 등록',
          style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
        ),
        backgroundColor: AppColors.bgCanvas,
        surfaceTintColor: Colors.transparent,
        bottom: const PreferredSize(
          preferredSize: Size.fromHeight(1),
          child: Divider(height: 1, color: AppColors.borderGray),
        ),
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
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
                const Text(
                  '탕비실 안내문 사진으로 규칙 자동 추출',
                  style: TextStyle(
                    fontSize: 13.5,
                    fontWeight: FontWeight.w800,
                    color: AppColors.deepForest,
                  ),
                ),
                const SizedBox(height: 4),
                const Text(
                  '벽에 붙은 분리수거 안내문 사진을 올리면 AI가 규칙을 항목별로 정리해 드려요.',
                  style: TextStyle(
                    fontSize: 12,
                    color: AppColors.textSecondary,
                  ),
                ),
                const SizedBox(height: 10),
                FilledButton.tonalIcon(
                  onPressed: _extracting ? null : _extractFromPosterPhoto,
                  style: FilledButton.styleFrom(
                    backgroundColor: AppColors.bgCanvas,
                    foregroundColor: AppColors.deepForest,
                  ),
                  icon: _extracting
                      ? const SizedBox(
                          width: 15,
                          height: 15,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.auto_awesome_outlined, size: 17),
                  label: Text(_extracting ? '안내문 분석 중...' : '안내문 사진 불러오기'),
                ),
                if (_aiSummary != null) ...[
                  const SizedBox(height: 8),
                  Text(
                    _aiSummary!,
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
          const SizedBox(height: 16),
          TextField(
            controller: _nameCtrl,
            decoration: const InputDecoration(
              labelText: '공간 · 지점 이름 *',
              hintText: '예: 패스트파이브 강남2호점',
            ),
          ),
          const SizedBox(height: 12),
          const Text(
            '공간 유형',
            style: TextStyle(
              fontSize: 12.5,
              fontWeight: FontWeight.w700,
              color: AppColors.textSecondary,
            ),
          ),
          const SizedBox(height: 6),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: types.entries.map((e) {
              return ChoiceChip(
                label: Text(e.value),
                selected: _spaceType == e.key,
                selectedColor: AppColors.primarySoft,
                onSelected: (_) => setState(() => _spaceType = e.key),
              );
            }).toList(),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: () async {
                    final picked = await showRegionPickerSheet(
                      context,
                      apiClient: widget.apiClient,
                      current: _region,
                      locationFetcher: widget.locationFetcher,
                    );
                    if (picked != null && mounted) {
                      setState(() => _region = picked);
                    }
                  },
                  icon: const Icon(Icons.location_city_outlined, size: 17),
                  label: Text(
                    _region.regionText.isEmpty
                        ? '행정구역 선택'
                        : _region.regionText,
                  ),
                ),
              ),
              const SizedBox(width: 8),
              OutlinedButton.icon(
                onPressed: _attachGpsCoords,
                icon: const Icon(Icons.my_location_rounded, size: 16),
                label: Text(_lat != null ? 'GPS 저장됨' : 'GPS 좌표'),
              ),
            ],
          ),
          const SizedBox(height: 10),
          TextField(
            controller: _addressCtrl,
            decoration: const InputDecoration(
              labelText: '상세 주소 (선택)',
              hintText: '예: 서울 강남구 테헤란로 123',
            ),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _rulesCtrl,
            minLines: 5,
            maxLines: 10,
            decoration: const InputDecoration(
              labelText: '공간 분리배출 규칙 (줄바꿈으로 항목 구분)',
              hintText:
                  '예:\n1. 커피컵은 내용물을 비우고 탕비실 전용 수거함에 배출\n2. 종이박스 테이프 제거 후 계단 옆 적재\n3. 음식물 쓰레기는 3층 싱크대 거름망 이용',
            ),
          ),
          const SizedBox(height: 18),
          FilledButton(
            onPressed: _saving ? null : _save,
            style: FilledButton.styleFrom(
              padding: const EdgeInsets.symmetric(vertical: 14),
            ),
            child: Text(
              _saving
                  ? '저장 중...'
                  : (_isEdit ? '규칙 변경사항 저장' : '공유 공간 등록하고 QR 발급받기'),
              style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800),
            ),
          ),
        ],
      ),
    );
  }
}
