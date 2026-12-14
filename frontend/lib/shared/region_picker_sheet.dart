import 'package:material_ui/material_ui.dart';

import '../core/recycle_api_client.dart';

Future<RegionSelection?> showRegionPickerSheet(
  BuildContext context, {
  required RecycleApiClient apiClient,
  required RegionSelection current,
}) async {
  return showModalBottomSheet<RegionSelection>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (ctx) => _RegionPickerContent(
      apiClient: apiClient,
      initial: current,
    ),
  );
}

class _RegionPickerContent extends StatefulWidget {
  const _RegionPickerContent({
    required this.apiClient,
    required this.initial,
  });

  final RecycleApiClient apiClient;
  final RegionSelection initial;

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
        _neighborhoods = ['전체', ...list.where((e) => e.isNotEmpty && e != '전체')];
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

  @override
  Widget build(BuildContext context) {
    final sidoList = (_meta?.sidoMap.keys.toList() ?? [])..sort();
    final districtList =
        _province != null ? ((_meta?.sidoMap[_province!] ?? []).toList()..sort()) : <String>[];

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
            '📍 우리 동네 설정',
            style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 12),
          if (_loading)
            const Padding(
              padding: EdgeInsets.all(24),
              child: Center(child: CircularProgressIndicator()),
            )
          else if (_error != null)
            Text(_error!, style: const TextStyle(color: Colors.red))
          else ...[
            DropdownButtonFormField<String>(
              initialValue: sidoList.contains(_province) ? _province : null,
              decoration: const InputDecoration(
                labelText: '시·도',
                border: OutlineInputBorder(),
              ),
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
              initialValue: districtList.contains(_district) ? _district : null,
              decoration: const InputDecoration(
                labelText: '시·군·구',
                border: OutlineInputBorder(),
              ),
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
              initialValue: _neighborhoods.contains(_neighborhood) ? _neighborhood : '전체',
              decoration: const InputDecoration(
                labelText: '읍·면·동',
                border: OutlineInputBorder(),
              ),
              items: _neighborhoods
                  .map((n) => DropdownMenuItem(value: n, child: Text(n)))
                  .toList(),
              onChanged: _district == null
                  ? null
                  : (val) => setState(() => _neighborhood = val ?? '전체'),
            ),
            const SizedBox(height: 16),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton(
                    onPressed: () => Navigator.of(context).pop(const RegionSelection()),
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
                        neighborhood: _neighborhood == '전체' ? '' : _neighborhood,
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
