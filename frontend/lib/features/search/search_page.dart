import 'package:file_picker/file_picker.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/location_service.dart';
import '../../core/recycle_api_client.dart';

enum SearchSubTab { items, marks, faqs, nearby }

class SearchPage extends StatefulWidget {
  const SearchPage({
    super.key,
    required this.apiClient,
    required this.region,
    this.locationFetcher,
  });

  final RecycleApiClient apiClient;
  final RegionSelection region;
  final GpsLocationFetcher? locationFetcher;

  @override
  State<SearchPage> createState() => _SearchPageState();
}

class _SearchPageState extends State<SearchPage> {
  SearchSubTab _subTab = SearchSubTab.items;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 6),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: SegmentedButton<SearchSubTab>(
              segments: const [
                ButtonSegment(value: SearchSubTab.items, label: Text('품목 검색')),
                ButtonSegment(value: SearchSubTab.marks, label: Text('재활용 품목')),
                ButtonSegment(value: SearchSubTab.faqs, label: Text('Q&A')),
                ButtonSegment(value: SearchSubTab.nearby, label: Text('수거 장소')),
              ],
              selected: {_subTab},
              onSelectionChanged: (sel) => setState(() => _subTab = sel.first),
            ),
          ),
        ),
        Expanded(
          child: switch (_subTab) {
            SearchSubTab.items => _ItemCatalogView(apiClient: widget.apiClient),
            SearchSubTab.marks => _RecycleMarksView(apiClient: widget.apiClient),
            SearchSubTab.faqs => _FaqSearchView(apiClient: widget.apiClient),
            SearchSubTab.nearby => _NearbyPlacesView(
                apiClient: widget.apiClient,
                region: widget.region,
                locationFetcher: widget.locationFetcher,
              ),
          },
        ),
      ],
    );
  }
}

class _ItemCatalogView extends StatefulWidget {
  const _ItemCatalogView({required this.apiClient});

  final RecycleApiClient apiClient;

  @override
  State<_ItemCatalogView> createState() => _ItemCatalogViewState();
}

class _ItemCatalogViewState extends State<_ItemCatalogView> {
  List<String> _categories = [];
  List<CatalogItem> _items = [];
  String? _selectedCategory;
  String? _selectedItemName;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load([String? category]) async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await widget.apiClient.fetchCatalogItems(category: category);
      if (!mounted) return;
      setState(() {
        if (category == null) _categories = res.categories;
        _items = res.items;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '품목 데이터를 불러오지 못했습니다: $e';
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_error != null) return Center(child: Text(_error!));

    final uniqueNames = _items.map((e) => e.item).toSet().toList()..sort();
    final matchedRows = _selectedItemName == null
        ? const <CatalogItem>[]
        : _items.where((e) => e.item == _selectedItemName).toList();

    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        DropdownButtonFormField<String>(
          initialValue: _categories.contains(_selectedCategory) ? _selectedCategory : null,
          decoration: const InputDecoration(
            labelText: '폐기물 분류',
            border: OutlineInputBorder(),
          ),
          items: _categories
              .map((c) => DropdownMenuItem(value: c, child: Text(c)))
              .toList(),
          onChanged: (cat) {
            setState(() {
              _selectedCategory = cat;
              _selectedItemName = null;
            });
            _load(cat);
          },
        ),
        if (_selectedCategory != null) ...[
          const SizedBox(height: 10),
          DropdownButtonFormField<String>(
            initialValue: uniqueNames.contains(_selectedItemName) ? _selectedItemName : null,
            decoration: const InputDecoration(
              labelText: '세부 품목',
              border: OutlineInputBorder(),
            ),
            items: uniqueNames
                .map((n) => DropdownMenuItem(value: n, child: Text(n)))
                .toList(),
            onChanged: (name) => setState(() => _selectedItemName = name),
          ),
        ],
        if (matchedRows.isNotEmpty) ...[
          const SizedBox(height: 12),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(_selectedItemName!,
                      style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
                  Text(_selectedCategory ?? '',
                      style: const TextStyle(fontSize: 12, color: Colors.black54)),
                  const SizedBox(height: 10),
                  for (final row in matchedRows) ...[
                    if (row.categoryPath.isNotEmpty)
                      Text(row.categoryPath, style: const TextStyle(fontSize: 12)),
                    const SizedBox(height: 4),
                    const Text('분리배출 방법', style: TextStyle(fontWeight: FontWeight.w700)),
                    Text(row.disposalMethod.isEmpty ? '등록된 정보가 없습니다.' : row.disposalMethod),
                    if (row.notice.isNotEmpty) ...[
                      const SizedBox(height: 4),
                      Text(row.notice, style: const TextStyle(fontSize: 12)),
                    ],
                    if (row.sourceUrl.startsWith('http')) ...[
                      const SizedBox(height: 6),
                      OutlinedButton.icon(
                        onPressed: () => launchUrl(Uri.parse(row.sourceUrl)),
                        icon: const Icon(Icons.open_in_new, size: 16),
                        label: const Text('출처 · 공식 품목사전'),
                      ),
                    ] else if (row.source.isNotEmpty)
                      Text(row.source, style: const TextStyle(fontSize: 11, color: Colors.black54)),
                    const Divider(),
                  ],
                ],
              ),
            ),
          ),
        ],
      ],
    );
  }
}

class _RecycleMarksView extends StatefulWidget {
  const _RecycleMarksView({required this.apiClient});

  final RecycleApiClient apiClient;

  @override
  State<_RecycleMarksView> createState() => _RecycleMarksViewState();
}

class _RecycleMarksViewState extends State<_RecycleMarksView> {
  List<String> _groups = [];
  List<RecycleMark> _marks = [];
  RecycleMark? _selected;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final res = await widget.apiClient.fetchRecycleMarks();
      if (!mounted) return;
      setState(() {
        _groups = res.groups;
        _marks = res.marks;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '재활용 마크를 불러오지 못했습니다: $e';
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_error != null) return Center(child: Text(_error!));

    if (_selected != null) {
      final mark = _selected!;
      return ListView(
        padding: const EdgeInsets.all(14),
        children: [
          Text('♻ ${mark.name}',
              style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800)),
          const SizedBox(height: 10),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('해당 품목', style: TextStyle(fontWeight: FontWeight.w700)),
                  Text(mark.sampleItems),
                  const SizedBox(height: 10),
                  const Text('배출 방법', style: TextStyle(fontWeight: FontWeight.w700)),
                  Text(mark.method),
                  const SizedBox(height: 10),
                  const Text('유의사항', style: TextStyle(fontWeight: FontWeight.w700)),
                  Text(mark.warnings),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          FilledButton.tonal(
            onPressed: () => setState(() => _selected = null),
            child: const Text('다른 마크 확인하기'),
          ),
        ],
      );
    }

    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        for (final group in _groups) ...[
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Text(group,
                style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
          ),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: _marks
                .where((m) => m.group == group)
                .map(
                  (mark) => ActionChip(
                    label: Text(mark.name),
                    onPressed: () => setState(() => _selected = mark),
                  ),
                )
                .toList(),
          ),
        ],
      ],
    );
  }
}

class _FaqSearchView extends StatefulWidget {
  const _FaqSearchView({required this.apiClient});

  final RecycleApiClient apiClient;

  @override
  State<_FaqSearchView> createState() => _FaqSearchViewState();
}

class _FaqSearchViewState extends State<_FaqSearchView> {
  final TextEditingController _queryController = TextEditingController();
  List<FaqItem> _faqs = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _search('');
  }

  @override
  void dispose() {
    _queryController.dispose();
    super.dispose();
  }

  Future<void> _search(String q) async {
    setState(() => _loading = true);
    try {
      final res = await widget.apiClient.fetchFaqs(query: q);
      if (!mounted) return;
      setState(() {
        _faqs = res;
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.all(12),
          child: TextField(
            controller: _queryController,
            onSubmitted: _search,
            decoration: InputDecoration(
              isDense: true,
              border: const OutlineInputBorder(),
              hintText: '자주 묻는 질문 검색 (예: 아이스팩)',
              suffixIcon: IconButton(
                onPressed: () => _search(_queryController.text),
                icon: const Icon(Icons.search),
              ),
            ),
          ),
        ),
        Expanded(
          child: _loading
              ? const Center(child: CircularProgressIndicator())
              : _faqs.isEmpty
                  ? const Center(child: Text('검색 결과가 없습니다.'))
                  : ListView.builder(
                      padding: const EdgeInsets.symmetric(horizontal: 12),
                      itemCount: _faqs.length,
                      itemBuilder: (context, idx) {
                        final faq = _faqs[idx];
                        return Card(
                          child: ExpansionTile(
                            title: Text(faq.question,
                                style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
                            children: [
                              Padding(
                                padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(faq.answer),
                                    const SizedBox(height: 4),
                                    Text('출처: ${faq.source}',
                                        style: const TextStyle(fontSize: 11, color: Colors.black54)),
                                  ],
                                ),
                              ),
                            ],
                          ),
                        );
                      },
                    ),
        ),
      ],
    );
  }
}

class _NearbyPlacesView extends StatefulWidget {
  const _NearbyPlacesView({
    required this.apiClient,
    required this.region,
    this.locationFetcher,
  });

  final RecycleApiClient apiClient;
  final RegionSelection region;
  final GpsLocationFetcher? locationFetcher;

  @override
  State<_NearbyPlacesView> createState() => _NearbyPlacesViewState();
}

class _NearbyPlacesViewState extends State<_NearbyPlacesView> {
  static const _categories = [
    '전체',
    '의류수거함',
    '폐건전지',
    '폐의약품',
    '폐형광등',
    '소형가전',
    '종이팩',
  ];
  static const _radii = {'1km': 1000, '2km': 2000, '5km': 5000};
  static const _pinColors = {
    '의류수거함': Color(0xFF2F6B57),
    '폐건전지': Color(0xFFE67E22),
    '폐의약품': Color(0xFFD64550),
    '폐형광등': Color(0xFFD4AC0D),
    '소형가전': Color(0xFF3B82F6),
    '종이팩': Color(0xFF10B981),
  };

  final TextEditingController _latController = TextEditingController(text: '37.6137');
  final TextEditingController _lngController = TextEditingController(text: '127.0626');

  String _category = '전체';
  String _radiusLabel = '2km';
  bool _useCoords = false;
  bool _locatingGps = false;
  LatLng? _myGpsCoords;
  String? _gpsError;
  NearbyCollectionResult? _result;
  CollectionPoint? _selectedPoint;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant _NearbyPlacesView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.region.regionText != widget.region.regionText ||
        oldWidget.region.neighborhood != widget.region.neighborhood) {
      _load();
    }
  }

  @override
  void dispose() {
    _latController.dispose();
    _lngController.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
      _selectedPoint = null;
    });
    try {
      final lat = _useCoords ? double.tryParse(_latController.text) : null;
      final lng = _useCoords ? double.tryParse(_lngController.text) : null;
      final res = await widget.apiClient.fetchNearbyCollectionPoints(
        category: _category,
        lat: lat,
        lng: lng,
        region: widget.region.regionText,
        dong: widget.region.neighborhood,
        radiusM: _radii[_radiusLabel] ?? 2000,
        limit: 80,
      );
      if (!mounted) return;
      setState(() {
        _result = res;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = '수거장소 조회 실패: $e';
        _loading = false;
      });
    }
  }

  Future<void> _uploadCsv() async {
    final files = await FilePicker.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['csv'],
    );
    if (files.isEmpty) {
      return;
    }
    final file = files.first;
    final bytes = await file.readAsBytes();
    final count = await widget.apiClient.importCollectionPointsCsv(
      bytes: bytes,
      filename: file.name,
      defaultCategory: _category == '전체' ? null : _category,
    );
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('$count건 DB 적재 완료')),
    );
    await _load();
  }

  Future<void> _useMyGps() async {
    setState(() {
      _locatingGps = true;
      _gpsError = null;
    });
    try {
      final fetcher = widget.locationFetcher ?? fetchCurrentGpsCoordinates;
      final coords = await fetcher();
      if (!mounted) return;
      setState(() {
        _latController.text = coords.lat.toStringAsFixed(5);
        _lngController.text = coords.lng.toStringAsFixed(5);
        _useCoords = true;
        _myGpsCoords = LatLng(coords.lat, coords.lng);
        _locatingGps = false;
      });
      await _load();
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _locatingGps = false;
        _gpsError = '$e';
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final items = _result?.items ?? const <CollectionPoint>[];
    final coordItems = items.where((p) => p.lat != null && p.lng != null).toList();
    final centerLat = _result?.centerLat ??
        _myGpsCoords?.latitude ??
        (coordItems.isNotEmpty
            ? coordItems.map((e) => e.lat!).reduce((a, b) => a + b) / coordItems.length
            : 37.5665);
    final centerLng = _result?.centerLng ??
        _myGpsCoords?.longitude ??
        (coordItems.isNotEmpty
            ? coordItems.map((e) => e.lng!).reduce((a, b) => a + b) / coordItems.length
            : 126.9780);

    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        Text(
          '기준 지역 · ${widget.region.regionText.isEmpty ? '전체 (상단 📍에서 지역 선택)' : '${widget.region.regionText} ${widget.region.neighborhood}'.trim()}',
          style: const TextStyle(fontSize: 12, color: Colors.black54),
        ),
        const SizedBox(height: 8),
        Row(
          children: [
            Expanded(
              flex: 3,
              child: DropdownButtonFormField<String>(
                initialValue: _category,
                decoration: const InputDecoration(
                  isDense: true,
                  labelText: '수거함 유형',
                  border: OutlineInputBorder(),
                ),
                items: _categories
                    .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                    .toList(),
                onChanged: (v) {
                  setState(() => _category = v ?? '전체');
                  _load();
                },
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              flex: 2,
              child: DropdownButtonFormField<String>(
                initialValue: _radiusLabel,
                decoration: const InputDecoration(
                  isDense: true,
                  labelText: '반경',
                  border: OutlineInputBorder(),
                ),
                items: _radii.keys
                    .map((r) => DropdownMenuItem(value: r, child: Text(r)))
                    .toList(),
                onChanged: (v) {
                  setState(() => _radiusLabel = v ?? '2km');
                  _load();
                },
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        OutlinedButton.icon(
          onPressed: _locatingGps ? null : _useMyGps,
          icon: _locatingGps
              ? const SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : const Icon(Icons.my_location, size: 18),
          label: Text(
            _locatingGps ? '현재 위치 확인 중...' : '현재 내 위치(GPS)로 주변 찾기',
          ),
        ),
        if (_gpsError != null) ...[
          const SizedBox(height: 4),
          Text(
            _gpsError!,
            style: TextStyle(fontSize: 12, color: Colors.red.shade700),
          ),
        ],
        CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          dense: true,
          title: const Text('GPS 좌표(위도·경도)로 직접 조회'),
          value: _useCoords,
          onChanged: (v) {
            final enabled = v ?? false;
            setState(() {
              _useCoords = enabled;
              if (!enabled) _myGpsCoords = null;
            });
            _load();
          },
        ),
        if (_useCoords) ...[
          Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _latController,
                  decoration: const InputDecoration(
                    isDense: true,
                    border: OutlineInputBorder(),
                    labelText: '위도(lat)',
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: TextField(
                  controller: _lngController,
                  decoration: const InputDecoration(
                    isDense: true,
                    border: OutlineInputBorder(),
                    labelText: '경도(lng)',
                  ),
                ),
              ),
              const SizedBox(width: 8),
              FilledButton(onPressed: _load, child: const Text('조회')),
            ],
          ),
          const SizedBox(height: 8),
        ],
        if (_loading)
          const Padding(
            padding: EdgeInsets.all(20),
            child: Center(child: CircularProgressIndicator()),
          )
        else if (_error != null)
          Text(_error!, style: const TextStyle(color: Colors.red))
        else ...[
          Text(
            '조회 결과 ${items.length}건 · 출처: ${(_result?.sourcesUsed ?? const []).join(', ')}',
            style: const TextStyle(fontSize: 12, color: Colors.black54),
          ),
          const SizedBox(height: 8),
          if (coordItems.isNotEmpty || _myGpsCoords != null) ...[
            SizedBox(
              height: 300,
              child: ClipRRect(
                borderRadius: BorderRadius.circular(14),
                child: FlutterMap(
                  key: ValueKey('${centerLat.toStringAsFixed(4)},${centerLng.toStringAsFixed(4)}'),
                  options: MapOptions(
                    initialCenter: LatLng(centerLat, centerLng),
                    initialZoom: 13.5,
                  ),
                  children: [
                    TileLayer(
                      urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
                      userAgentPackageName: 'com.recycleall.recycle_all_app',
                    ),
                    MarkerLayer(
                      markers: [
                        ...coordItems.map((pt) {
                          final isSel = _selectedPoint == pt;
                          final color = _pinColors[pt.category] ?? const Color(0xFF4B5563);
                          return Marker(
                            point: LatLng(pt.lat!, pt.lng!),
                            width: isSel ? 22 : 12,
                            height: isSel ? 22 : 12,
                            child: GestureDetector(
                              onTap: () => setState(() => _selectedPoint = pt),
                              child: Container(
                                decoration: BoxDecoration(
                                  color: color,
                                  shape: BoxShape.circle,
                                  border: Border.all(
                                    color: Colors.white,
                                    width: isSel ? 2.5 : 1.5,
                                  ),
                                ),
                              ),
                            ),
                          );
                        }),
                        if (_myGpsCoords != null)
                          Marker(
                            point: _myGpsCoords!,
                            width: 24,
                            height: 24,
                            child: Tooltip(
                              message: '내 현재 위치',
                              child: Container(
                                decoration: BoxDecoration(
                                  color: const Color(0xFF2563EB),
                                  shape: BoxShape.circle,
                                  border: Border.all(color: Colors.white, width: 2.5),
                                  boxShadow: const [
                                    BoxShadow(color: Colors.black26, blurRadius: 4),
                                  ],
                                ),
                                child: const Icon(
                                  Icons.my_location,
                                  size: 13,
                                  color: Colors.white,
                                ),
                              ),
                            ),
                          ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 4),
            const Text('지도 핀을 누르면 상세 정보가 표시됩니다.',
                style: TextStyle(fontSize: 11, color: Colors.black54)),
          ],
          if (_selectedPoint != null) ...[
            const SizedBox(height: 8),
            _CollectionPointCard(point: _selectedPoint!, highlighted: true),
          ],
          const SizedBox(height: 8),
          for (final pt in items.take(20)) _CollectionPointCard(point: pt),
          for (final g in _result?.guidance ?? const <String>[])
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text('• $g', style: const TextStyle(fontSize: 12, color: Colors.black54)),
            ),
          if ((_result?.mapSearchUrl ?? '').isNotEmpty) ...[
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: () => launchUrl(Uri.parse(_result!.mapSearchUrl)),
              icon: const Icon(Icons.map_outlined, size: 16),
              label: const Text('카카오맵에서 주변 수거장소 검색'),
            ),
          ],
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: _uploadCsv,
            icon: const Icon(Icons.upload_file_outlined, size: 16),
            label: const Text('공공데이터 수거함 CSV 등록'),
          ),
        ],
      ],
    );
  }
}

class _CollectionPointCard extends StatelessWidget {
  const _CollectionPointCard({
    required this.point,
    this.highlighted = false,
  });

  final CollectionPoint point;
  final bool highlighted;

  @override
  Widget build(BuildContext context) {
    final distTxt = point.distanceM != null ? ' · ${point.distanceM}m' : '';
    return Card(
      color: highlighted ? const Color(0xFFF0FDF4) : null,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${highlighted ? '📍 [선택됨] ' : ''}${point.name}',
              style: const TextStyle(fontWeight: FontWeight.w700),
            ),
            Text('${point.category}$distTxt · ${point.source}',
                style: const TextStyle(fontSize: 12, color: Colors.black54)),
            if (point.address.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(point.address),
            ],
            if (point.note != null && point.note!.isNotEmpty)
              Text('상세 위치: ${point.note}',
                  style: const TextStyle(fontSize: 12, color: Colors.black54)),
            if (point.phone != null && point.phone!.isNotEmpty)
              Text('☎ ${point.phone}',
                  style: const TextStyle(fontSize: 12, color: Colors.black54)),
            if (point.mapUrl.isNotEmpty) ...[
              const SizedBox(height: 6),
              Align(
                alignment: Alignment.centerRight,
                child: TextButton.icon(
                  onPressed: () => launchUrl(Uri.parse(point.mapUrl)),
                  icon: const Icon(Icons.open_in_new, size: 14),
                  label: const Text('지도에서 보기'),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
