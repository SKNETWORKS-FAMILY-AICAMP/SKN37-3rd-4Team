import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/app_theme.dart';
import '../../core/location_service.dart';
import '../../core/recycle_api_client.dart';
import 'nearby_places_controller.dart';

/// 주변 특수 폐기물 수거함 지도 & 목록 화면.
///
/// 탭 진입 시 자동으로 현재 GPS 위치를 확인해 지도를 띄우며,
/// 필요 시 카카오맵 API 검색 결과를 같은 화면의 지도와 목록에 합쳐서 표시합니다.
class NearbyPlacesView extends StatefulWidget {
  const NearbyPlacesView({
    super.key,
    required this.apiClient,
    required this.region,
    this.locationFetcher,
    this.isActive = false,
  });

  final RecycleApiClient apiClient;
  final RegionSelection region;
  final GpsLocationFetcher? locationFetcher;
  final bool isActive;

  @override
  State<NearbyPlacesView> createState() => _NearbyPlacesViewState();
}

class _NearbyPlacesViewState extends State<NearbyPlacesView> {
  late final NearbyPlacesController _controller;
  bool _autoGpsTriggered = false;

  @override
  void initState() {
    super.initState();
    _controller = NearbyPlacesController(
      apiClient: widget.apiClient,
      locationFetcher: widget.locationFetcher,
    );
    if (widget.isActive) {
      _autoGpsTriggered = true;
      _controller.useMyGps(region: widget.region, silentOnError: true);
    } else {
      _controller.load(region: widget.region);
    }
  }

  @override
  void didUpdateWidget(covariant NearbyPlacesView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.isActive && !oldWidget.isActive && !_autoGpsTriggered) {
      _autoGpsTriggered = true;
      _controller.useMyGps(region: widget.region, silentOnError: true);
      return;
    }
    if (oldWidget.region.regionText != widget.region.regionText ||
        oldWidget.region.neighborhood != widget.region.neighborhood) {
      _controller.load(region: widget.region);
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: _controller,
      builder: (context, _) {
        final result = _controller.result;
        final items = result?.items ?? const <CollectionPoint>[];
        final coordItems =
            items.where((p) => p.lat != null && p.lng != null).toList();
        final myGpsCoords = _controller.myGpsCoords;
        final centerLat = result?.centerLat ??
            myGpsCoords?.latitude ??
            (coordItems.isNotEmpty
                ? coordItems.map((e) => e.lat!).reduce((a, b) => a + b) /
                    coordItems.length
                : 37.5665);
        final centerLng = result?.centerLng ??
            myGpsCoords?.longitude ??
            (coordItems.isNotEmpty
                ? coordItems.map((e) => e.lng!).reduce((a, b) => a + b) /
                    coordItems.length
                : 126.9780);

        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 14, 16, 96),
          children: [
            Row(
              children: [
                const Icon(
                  Icons.location_on_rounded,
                  size: 16,
                  color: AppColors.seedGreen,
                ),
                const SizedBox(width: 4),
                Expanded(
                  child: Text(
                    myGpsCoords != null
                        ? '내 현재 위치(GPS) 기준'
                        : '기준 지역 · ${widget.region.regionText.isEmpty ? '전체 (상단에서 지역 선택)' : '${widget.region.regionText} ${widget.region.neighborhood}'.trim()}',
                    style: const TextStyle(
                      fontSize: 12.5,
                      fontWeight: FontWeight.w600,
                      color: AppColors.textSecondary,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  flex: 3,
                  child: DropdownButtonFormField<String>(
                    initialValue: _controller.category,
                    decoration: const InputDecoration(
                      isDense: true,
                      labelText: '수거함 유형',
                    ),
                    items: NearbyPlacesController.categories
                        .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                        .toList(),
                    onChanged: (v) => _controller.setCategory(
                      v ?? '전체',
                      region: widget.region,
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
                    ),
                    items: NearbyPlacesController.radii.keys
                        .map((r) => DropdownMenuItem(value: r, child: Text(r)))
                        .toList(),
                    onChanged: (v) => _controller.setRadiusLabel(
                      v ?? '2km',
                      region: widget.region,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: FilledButton.tonalIcon(
                    onPressed: _controller.locatingGps
                        ? null
                        : () => _controller.useMyGps(region: widget.region),
                    style: FilledButton.styleFrom(
                      backgroundColor: AppColors.primarySoft,
                      foregroundColor: AppColors.deepForest,
                      minimumSize: const Size.fromHeight(42),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12),
                        side: const BorderSide(color: AppColors.primaryBorder),
                      ),
                    ),
                    icon: _controller.locatingGps
                        ? const SizedBox(
                            width: 15,
                            height: 15,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: AppColors.seedGreen,
                            ),
                          )
                        : const Icon(Icons.my_location_rounded, size: 17),
                    label: Text(
                      _controller.locatingGps ? '위치 확인 중...' : '내 위치 갱신',
                      style: const TextStyle(
                        fontSize: 12.5,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: FilledButton.tonalIcon(
                    onPressed: _controller.loading
                        ? null
                        : () => _controller.setIncludeKakao(
                              !_controller.includeKakao,
                              region: widget.region,
                            ),
                    style: FilledButton.styleFrom(
                      backgroundColor: _controller.includeKakao
                          ? AppColors.kakaoYellow
                          : AppColors.bgSubtle,
                      foregroundColor: _controller.includeKakao
                          ? AppColors.kakaoText
                          : AppColors.textPrimary,
                      minimumSize: const Size.fromHeight(42),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12),
                        side: BorderSide(
                          color: _controller.includeKakao
                              ? AppColors.kakaoYellow
                              : AppColors.borderGray,
                        ),
                      ),
                    ),
                    icon: Icon(
                      _controller.includeKakao
                          ? Icons.check_circle_rounded
                          : Icons.search_rounded,
                      size: 17,
                    ),
                    label: Text(
                      _controller.includeKakao
                          ? '카카오 검색 적용 중'
                          : '카카오 API 검색',
                      style: const TextStyle(
                        fontSize: 12.5,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ),
              ],
            ),
            if (_controller.gpsError != null) ...[
              const SizedBox(height: 6),
              Text(
                _controller.gpsError!,
                style:
                    const TextStyle(fontSize: 12, color: AppColors.dangerText),
              ),
            ],
            const SizedBox(height: 12),
            if (_controller.loading)
              const Padding(
                padding: EdgeInsets.all(24),
                child: Center(
                  child: CircularProgressIndicator(color: AppColors.seedGreen),
                ),
              )
            else if (_controller.error != null)
              Text(
                _controller.error!,
                style: const TextStyle(color: AppColors.dangerText),
              )
            else ...[
              Text(
                '조회 결과 ${items.length}건 · 출처: ${(result?.sourcesUsed ?? const []).join(', ')}',
                style: const TextStyle(
                  fontSize: 12,
                  color: AppColors.textTertiary,
                ),
              ),
              const SizedBox(height: 10),
              _NearbyMapPreview(
                centerLat: centerLat,
                centerLng: centerLng,
                coordItems: coordItems,
                selectedPoint: _controller.selectedPoint,
                myGpsCoords: myGpsCoords,
                onSelectPoint: _controller.selectPoint,
              ),
              const SizedBox(height: 6),
              const Text(
                '지도 핀을 누르면 상세 정보가 표시됩니다.',
                style: TextStyle(fontSize: 11.5, color: AppColors.textTertiary),
              ),
              if (_controller.selectedPoint != null) ...[
                const SizedBox(height: 10),
                CollectionPointCard(
                  point: _controller.selectedPoint!,
                  highlighted: true,
                ),
              ],
              const SizedBox(height: 10),
              if (items.isEmpty)
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: AppColors.bgSubtle,
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: AppColors.borderGray),
                  ),
                  child: Column(
                    children: [
                      const Text(
                        '현재 조건에서 등록된 수거함을 찾지 못했어요.',
                        style: TextStyle(
                          fontSize: 13.5,
                          fontWeight: FontWeight.w700,
                          color: AppColors.textPrimary,
                        ),
                      ),
                      if (!_controller.includeKakao) ...[
                        const SizedBox(height: 6),
                        const Text(
                          '상단의 "카카오 API 검색"을 누르면 주변 수거장소를 추가로 찾아볼 수 있어요.',
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            fontSize: 12.5,
                            color: AppColors.textSecondary,
                          ),
                        ),
                      ],
                    ],
                  ),
                )
              else
                for (final pt in items.take(20)) CollectionPointCard(point: pt),
              for (final g in result?.guidance ?? const <String>[])
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text(
                    '• $g',
                    style: const TextStyle(
                      fontSize: 12,
                      color: AppColors.textSecondary,
                    ),
                  ),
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
    return Container(
      height: 300,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.borderGray),
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(15),
        child: FlutterMap(
          key: ValueKey(
            '${centerLat.toStringAsFixed(4)},${centerLng.toStringAsFixed(4)}',
          ),
          options: MapOptions(
            initialCenter: LatLng(centerLat, centerLng),
            initialZoom: 14.0,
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
                    width: isSel ? 24 : 14,
                    height: isSel ? 24 : 14,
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
                          boxShadow: const [
                            BoxShadow(color: Colors.black26, blurRadius: 3),
                          ],
                        ),
                      ),
                    ),
                  );
                }),
                if (myGpsCoords != null)
                  Marker(
                    point: myGpsCoords!,
                    width: 26,
                    height: 26,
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
    final pinColor = AppColors.collectionPinColors[point.category] ??
        AppColors.defaultPinGray;
    final distTxt = point.distanceM != null ? '${point.distanceM}m' : null;

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: highlighted ? AppColors.primarySoft : Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(
          color: highlighted ? AppColors.primaryBorder : AppColors.borderGray,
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
                  color: pinColor.withValues(alpha: 0.12),
                  borderRadius: BorderRadius.circular(6),
                ),
                child: Text(
                  point.category,
                  style: TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.w700,
                    color: pinColor,
                  ),
                ),
              ),
              if (distTxt != null) ...[
                const SizedBox(width: 6),
                Text(
                  distTxt,
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: AppColors.seedGreen,
                  ),
                ),
              ],
              const Spacer(),
              if (point.source.contains('kakao'))
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 6,
                    vertical: 2,
                  ),
                  decoration: BoxDecoration(
                    color: AppColors.kakaoYellow.withValues(alpha: 0.4),
                    borderRadius: BorderRadius.circular(6),
                  ),
                  child: const Text(
                    '카카오',
                    style: TextStyle(
                      fontSize: 10.5,
                      fontWeight: FontWeight.w700,
                      color: AppColors.kakaoText,
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            point.name,
            style: const TextStyle(
              fontSize: 14.5,
              fontWeight: FontWeight.w800,
              color: AppColors.textPrimary,
            ),
          ),
          if (point.address.isNotEmpty) ...[
            const SizedBox(height: 3),
            Text(
              point.address,
              style: const TextStyle(
                fontSize: 12.5,
                color: AppColors.textSecondary,
              ),
            ),
          ],
          if ((point.operatingHours ?? '').isNotEmpty ||
              (point.phone ?? '').isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(
              [
                if ((point.operatingHours ?? '').isNotEmpty)
                  '운영: ${point.operatingHours}',
                if ((point.phone ?? '').isNotEmpty) '전화: ${point.phone}',
              ].join(' · '),
              style: const TextStyle(
                fontSize: 12,
                color: AppColors.textTertiary,
              ),
            ),
          ],
          if (point.mapUrl.isNotEmpty) ...[
            const SizedBox(height: 8),
            InkWell(
              onTap: () => launchUrl(Uri.parse(point.mapUrl)),
              child: const Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    Icons.open_in_new_rounded,
                    size: 14,
                    color: AppColors.seedGreen,
                  ),
                  SizedBox(width: 4),
                  Text(
                    '길찾기 열기',
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                      color: AppColors.seedGreen,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}
