import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/app_theme.dart';
import '../../core/location_service.dart';
import '../../core/recycle_api_client.dart';
import 'nearby_places_controller.dart';

/// 주변 특수 폐기물 수거함 지도 & 목록 화면.
class NearbyPlacesView extends StatefulWidget {
  const NearbyPlacesView({
    super.key,
    required this.apiClient,
    required this.region,
    this.locationFetcher,
  });

  final RecycleApiClient apiClient;
  final RegionSelection region;
  final GpsLocationFetcher? locationFetcher;

  @override
  State<NearbyPlacesView> createState() => _NearbyPlacesViewState();
}

class _NearbyPlacesViewState extends State<NearbyPlacesView> {
  final TextEditingController _latController = TextEditingController(text: '37.6137');
  final TextEditingController _lngController = TextEditingController(text: '127.0626');
  late final NearbyPlacesController _controller;

  @override
  void initState() {
    super.initState();
    _controller = NearbyPlacesController(
      apiClient: widget.apiClient,
      locationFetcher: widget.locationFetcher,
    );
    _load();
  }

  @override
  void didUpdateWidget(covariant NearbyPlacesView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.region.regionText != widget.region.regionText ||
        oldWidget.region.neighborhood != widget.region.neighborhood) {
      _load();
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    _latController.dispose();
    _lngController.dispose();
    super.dispose();
  }

  double? get _parsedLat => double.tryParse(_latController.text);
  double? get _parsedLng => double.tryParse(_lngController.text);

  Future<void> _load() {
    return _controller.load(
      region: widget.region,
      lat: _parsedLat,
      lng: _parsedLng,
    );
  }

  Future<void> _useMyGps() async {
    final coords = await _controller.useMyGps(region: widget.region);
    if (coords == null || !mounted) return;
    _latController.text = coords.lat.toStringAsFixed(5);
    _lngController.text = coords.lng.toStringAsFixed(5);
  }

  Future<void> _uploadCsv() async {
    final count = await _controller.uploadCsv(
      region: widget.region,
      lat: _parsedLat,
      lng: _parsedLng,
    );
    if (count == null || !mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('$count건 DB 적재 완료')),
    );
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: _controller,
      builder: (context, _) {
        final result = _controller.result;
        final items = result?.items ?? const <CollectionPoint>[];
        final coordItems = items.where((p) => p.lat != null && p.lng != null).toList();
        final myGpsCoords = _controller.myGpsCoords;
        final centerLat = result?.centerLat ??
            myGpsCoords?.latitude ??
            (coordItems.isNotEmpty
                ? coordItems.map((e) => e.lat!).reduce((a, b) => a + b) / coordItems.length
                : 37.5665);
        final centerLng = result?.centerLng ??
            myGpsCoords?.longitude ??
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
                    initialValue: _controller.category,
                    decoration: const InputDecoration(
                      isDense: true,
                      labelText: '수거함 유형',
                      border: OutlineInputBorder(),
                    ),
                    items: NearbyPlacesController.categories
                        .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                        .toList(),
                    onChanged: (v) => _controller.setCategory(
                      v ?? '전체',
                      region: widget.region,
                      lat: _parsedLat,
                      lng: _parsedLng,
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  flex: 2,
                  child: DropdownButtonFormField<String>(
                    initialValue: _controller.radiusLabel,
                    decoration: const InputDecoration(
                      isDense: true,
                      labelText: '반경',
                      border: OutlineInputBorder(),
                    ),
                    items: NearbyPlacesController.radii.keys
                        .map((r) => DropdownMenuItem(value: r, child: Text(r)))
                        .toList(),
                    onChanged: (v) => _controller.setRadiusLabel(
                      v ?? '2km',
                      region: widget.region,
                      lat: _parsedLat,
                      lng: _parsedLng,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: _controller.locatingGps ? null : _useMyGps,
              icon: _controller.locatingGps
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.my_location, size: 18),
              label: Text(
                _controller.locatingGps ? '현재 위치 확인 중...' : '현재 내 위치(GPS)로 주변 찾기',
              ),
            ),
            if (_controller.gpsError != null) ...[
              const SizedBox(height: 4),
              Text(
                _controller.gpsError!,
                style: TextStyle(fontSize: 12, color: Colors.red.shade700),
              ),
            ],
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              dense: true,
              title: const Text('GPS 좌표(위도·경도)로 직접 조회'),
              value: _controller.useCoords,
              onChanged: (v) => _controller.setUseCoords(
                v ?? false,
                region: widget.region,
                lat: _parsedLat,
                lng: _parsedLng,
              ),
            ),
            if (_controller.useCoords) ...[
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
            if (_controller.loading)
              const Padding(
                padding: EdgeInsets.all(20),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (_controller.error != null)
              Text(_controller.error!, style: const TextStyle(color: Colors.red))
            else ...[
              Text(
                '조회 결과 ${items.length}건 · 출처: ${(result?.sourcesUsed ?? const []).join(', ')}',
                style: const TextStyle(fontSize: 12, color: Colors.black54),
              ),
              const SizedBox(height: 8),
              if (coordItems.isNotEmpty || myGpsCoords != null) ...[
                _NearbyMapPreview(
                  centerLat: centerLat,
                  centerLng: centerLng,
                  coordItems: coordItems,
                  selectedPoint: _controller.selectedPoint,
                  myGpsCoords: myGpsCoords,
                  onSelectPoint: _controller.selectPoint,
                ),
                const SizedBox(height: 4),
                const Text(
                  '지도 핀을 누르면 상세 정보가 표시됩니다.',
                  style: TextStyle(fontSize: 11, color: Colors.black54),
                ),
              ],
              if (_controller.selectedPoint != null) ...[
                const SizedBox(height: 8),
                CollectionPointCard(point: _controller.selectedPoint!, highlighted: true),
              ],
              const SizedBox(height: 8),
              for (final pt in items.take(20)) CollectionPointCard(point: pt),
              for (final g in result?.guidance ?? const <String>[])
                Padding(
                  padding: const EdgeInsets.only(top: 4),
                  child: Text('• $g', style: const TextStyle(fontSize: 12, color: Colors.black54)),
                ),
              if ((result?.mapSearchUrl ?? '').isNotEmpty) ...[
                const SizedBox(height: 8),
                OutlinedButton.icon(
                  onPressed: () => launchUrl(Uri.parse(result!.mapSearchUrl)),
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
      },
    );
  }
}

class _NearbyMapPreview extends StatelessWidget {
  const _NearbyMapPreview({
    required this.centerLat,
    required this.centerLng,
    required this.coordItems,
    required this.selectedPoint,
    required this.myGpsCoords,
    required this.onSelectPoint,
  });

  final double centerLat;
  final double centerLng;
  final List<CollectionPoint> coordItems;
  final CollectionPoint? selectedPoint;
  final LatLng? myGpsCoords;
  final ValueChanged<CollectionPoint> onSelectPoint;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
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
                  final isSel = selectedPoint == pt;
                  final color = AppColors.collectionPinColors[pt.category] ??
                      AppColors.defaultPinGray;
                  return Marker(
                    point: LatLng(pt.lat!, pt.lng!),
                    width: isSel ? 22 : 12,
                    height: isSel ? 22 : 12,
                    child: GestureDetector(
                      onTap: () => onSelectPoint(pt),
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
                if (myGpsCoords != null)
                  Marker(
                    point: myGpsCoords!,
                    width: 24,
                    height: 24,
                    child: Tooltip(
                      message: '내 현재 위치',
                      child: Container(
                        decoration: BoxDecoration(
                          color: AppColors.gpsMarkerBlue,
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
    );
  }
}

class CollectionPointCard extends StatelessWidget {
  const CollectionPointCard({
    super.key,
    required this.point,
    this.highlighted = false,
  });

  final CollectionPoint point;
  final bool highlighted;

  @override
  Widget build(BuildContext context) {
    final distTxt = point.distanceM != null ? ' · ${point.distanceM}m' : '';
    return Card(
      color: highlighted ? AppColors.softGreenBg : null,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${highlighted ? '📍 [선택됨] ' : ''}${point.name}',
              style: const TextStyle(fontWeight: FontWeight.w700),
            ),
            Text(
              '${point.category}$distTxt · ${point.source}',
              style: const TextStyle(fontSize: 12, color: Colors.black54),
            ),
            if (point.address.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(point.address),
            ],
            if (point.note != null && point.note!.isNotEmpty)
              Text(
                '상세 위치: ${point.note}',
                style: const TextStyle(fontSize: 12, color: Colors.black54),
              ),
            if (point.phone != null && point.phone!.isNotEmpty)
              Text(
                '☎ ${point.phone}',
                style: const TextStyle(fontSize: 12, color: Colors.black54),
              ),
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
