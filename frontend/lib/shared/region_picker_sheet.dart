import 'package:material_ui/material_ui.dart';

import '../core/app_theme.dart';
import '../core/location_service.dart';
import '../core/recycle_api_client.dart';

Future<RegionSelection?> showRegionPickerSheet(
  BuildContext context, {
  required RecycleApiClient apiClient,
  required RegionSelection current,
  GpsLocationFetcher? locationFetcher,
}) async {
  return showModalBottomSheet<RegionSelection>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    backgroundColor: AppColors.bgCanvas,
    builder: (ctx) => _RegionPickerContent(
      apiClient: apiClient,
      initial: current,
      locationFetcher: locationFetcher,
    ),
  );
}

class _RegionPickerContent extends StatefulWidget {
  const _RegionPickerContent({
    required this.apiClient,
    required this.initial,
    this.locationFetcher,
  });

  final RecycleApiClient apiClient;
  final RegionSelection initial;
  final GpsLocationFetcher? locationFetcher;

  @override
  State<_RegionPickerContent> createState() => _RegionPickerContentState();
}

class _RegionPickerContentState extends State<_RegionPickerContent> {
  RegionMeta? _meta;
  List<String> _neighborhoods = ['전체'];
  String? _province;
  String? _district;
  String _neighborhood = '전체';
  bool _loading = true;
  bool _locatingGps = false;
  String? _gpsStatus;
  bool _gpsStatusIsError = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _province = widget.initial.province.isEmpty ? null : widget.initial.province;
    _district = widget.initial.district.isEmpty ? null : widget.initial.district;
    _neighborhood =
        widget.initial.neighborhood.isEmpty ? '전체' : widget.initial.neighborhood;
    _loadMeta();
  }

  Future<void> _loadMeta() async {
    try {
      final meta = await widget.apiClient.fetchRegions();
      if (!mounted) return;
      setState(() {
        _meta = meta;
        _loading = false;
      });
      if (_province != null && _district != null) {
        await _loadNeighborhoods(_province!, _district!);
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '지역 목록을 불러오지 못했습니다: $e';
        _loading = false;
      });
    }
  }

  Future<void> _loadNeighborhoods(String province, String district) async {
    try {
      final list = await widget.apiClient.fetchNeighborhoods(province, district);
      if (!mounted) return;
      setState(() {
        _neighborhoods = [
          '전체',
          ...list.where((e) => e.isNotEmpty && e != '전체'),
        ];
        if (!_neighborhoods.contains(_neighborhood)) {
          _neighborhood = '전체';
        }
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _neighborhoods = ['전체'];
        _neighborhood = '전체';
      });
    }
  }

  Future<void> _detectRegionFromGps() async {
    setState(() {
      _locatingGps = true;
      _gpsStatus = null;
      _gpsStatusIsError = false;
    });
    try {
      final fetcher = widget.locationFetcher ?? fetchCurrentGpsCoordinates;
      final coords = await fetcher();
      final res = await widget.apiClient.reverseGeocode(coords.lat, coords.lng);
      if (!mounted) return;
      if (!res.matched || res.province.isEmpty || res.district.isEmpty) {
        setState(() {
          _locatingGps = false;
          _gpsStatus = res.message.isNotEmpty
              ? res.message
              : '현재 좌표로 행정구역을 찾지 못했습니다.';
          _gpsStatusIsError = true;
        });
        return;
      }

      final sidoList = _meta?.sidoMap.keys.toList() ?? const <String>[];
      final provMatch = sidoList.contains(res.province) ? res.province : null;
      final distList = provMatch != null
          ? (_meta?.sidoMap[provMatch] ?? const <String>[])
          : const <String>[];
      final distMatch = distList.contains(res.district) ? res.district : null;

      setState(() {
        if (provMatch != null) _province = provMatch;
        if (distMatch != null) _district = distMatch;
        _neighborhood =
            res.neighborhood.isNotEmpty ? res.neighborhood : '전체';
      });
      if (_province != null && _district != null) {
        await _loadNeighborhoods(_province!, _district!);
      }
      if (!mounted) return;
      setState(() {
        _locatingGps = false;
        _gpsStatus = res.message;
        _gpsStatusIsError = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _locatingGps = false;
        _gpsStatus = '$e';
        _gpsStatusIsError = true;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final sidoList = (_meta?.sidoMap.keys.toList() ?? [])..sort();
    final districtList = _province != null
        ? ((_meta?.sidoMap[_province!] ?? []).toList()..sort())
        : <String>[];

    return Padding(
      padding: EdgeInsets.fromLTRB(
        20,
        4,
        20,
        MediaQuery.of(context).viewInsets.bottom + 24,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text(
            '우리 동네 설정',
            style: TextStyle(
              fontSize: 19,
              fontWeight: FontWeight.w800,
              color: AppColors.textPrimary,
              letterSpacing: -0.3,
            ),
          ),
          const SizedBox(height: 4),
          const Text(
            '동네를 설정하면 오늘의 배출 일정과 주변 수거함을 바로 안내해 드려요.',
            style: TextStyle(fontSize: 13, color: AppColors.textSecondary),
          ),
          const SizedBox(height: 16),
          if (_loading)
            const Padding(
              padding: EdgeInsets.all(24),
              child: Center(
                child: CircularProgressIndicator(color: AppColors.seedGreen),
              ),
            )
          else if (_error != null)
            Text(_error!, style: const TextStyle(color: AppColors.dangerText))
          else ...[
            FilledButton.tonalIcon(
              onPressed: _locatingGps ? null : _detectRegionFromGps,
              style: FilledButton.styleFrom(
                backgroundColor: AppColors.primarySoft,
                foregroundColor: AppColors.deepForest,
                minimumSize: const Size.fromHeight(46),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(12),
                  side: const BorderSide(color: AppColors.primaryBorder),
                ),
              ),
              icon: _locatingGps
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: AppColors.seedGreen,
                      ),
                    )
                  : const Icon(Icons.my_location_rounded, size: 18),
              label: Text(
                _locatingGps ? '현재 위치 확인 중...' : '현재 위치(GPS)로 우리 동네 찾기',
                style: const TextStyle(fontWeight: FontWeight.w700),
              ),
            ),
            if (_gpsStatus != null) ...[
              const SizedBox(height: 8),
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                decoration: BoxDecoration(
                  color: _gpsStatusIsError
                      ? AppColors.dangerBg
                      : AppColors.statusHealthyBg,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Text(
                  _gpsStatus!,
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w600,
                    color: _gpsStatusIsError
                        ? AppColors.dangerText
                        : AppColors.statusHealthy,
                  ),
                ),
              ),
            ],
            const SizedBox(height: 14),
            DropdownButtonFormField<String>(
              initialValue: sidoList.contains(_province) ? _province : null,
              decoration: const InputDecoration(labelText: '시·도'),
              items: sidoList
                  .map((s) => DropdownMenuItem(value: s, child: Text(s)))
                  .toList(),
              onChanged: (val) {
                setState(() {
                  _province = val;
                  _district = null;
                  _neighborhood = '전체';
                  _neighborhoods = ['전체'];
                });
              },
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              initialValue:
                  districtList.contains(_district) ? _district : null,
              decoration: const InputDecoration(labelText: '시·군·구'),
              items: districtList
                  .map((d) => DropdownMenuItem(value: d, child: Text(d)))
                  .toList(),
              onChanged: _province == null
                  ? null
                  : (val) {
                      setState(() {
                        _district = val;
                        _neighborhood = '전체';
                      });
                      if (val != null) {
                        _loadNeighborhoods(_province!, val);
                      }
                    },
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              initialValue: _neighborhoods.contains(_neighborhood)
                  ? _neighborhood
                  : '전체',
              decoration: const InputDecoration(labelText: '읍·면·동'),
              items: _neighborhoods
                  .map((n) => DropdownMenuItem(value: n, child: Text(n)))
                  .toList(),
              onChanged: _district == null
                  ? null
                  : (val) => setState(() => _neighborhood = val ?? '전체'),
            ),
            const SizedBox(height: 18),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton(
                    onPressed: () =>
                        Navigator.of(context).pop(const RegionSelection()),
                    child: const Text('초기화'),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  flex: 2,
                  child: FilledButton(
                    onPressed: () => Navigator.of(context).pop(
                      RegionSelection(
                        province: _province ?? '',
                        district: _district ?? '',
                        neighborhood:
                            _neighborhood == '전체' ? '' : _neighborhood,
                      ),
                    ),
                    child: const Text('지역 적용'),
                  ),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}
