import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/location_service.dart';
import '../../core/recycle_api_client.dart';

/// 주변 특수 폐기물 수거장소 검색, 자동 GPS 조회, 카카오 API 확장 검색 상태를 관리하는 컨트롤러.
class NearbyPlacesController extends ChangeNotifier {
  NearbyPlacesController({
    required this.apiClient,
    this.locationFetcher,
  });

  static const List<String> categories = [
    '전체',
    '의류수거함',
    '폐건전지',
    '폐의약품',
    '폐형광등',
    '소형가전',
    '종이팩',
  ];

  static const Map<String, int> radii = {
    '1km': 1000,
    '2km': 2000,
    '5km': 5000,
  };

  final RecycleApiClient apiClient;
  final GpsLocationFetcher? locationFetcher;

  String category = '전체';
  String radiusLabel = '2km';
  bool includeKakao = false;
  bool locatingGps = false;
  LatLng? myGpsCoords;
  String? gpsError;
  NearbyCollectionResult? result;
  CollectionPoint? selectedPoint;
  bool loading = true;
  String? error;
  bool _disposed = false;

  void _notifyIfAlive() {
    if (!_disposed) {
      notifyListeners();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }

  void selectPoint(CollectionPoint point) {
    selectedPoint = point;
    _notifyIfAlive();
  }

  Future<void> setCategory(
    String value, {
    required RegionSelection region,
  }) async {
    category = value;
    await load(region: region);
  }

  Future<void> setRadiusLabel(
    String value, {
    required RegionSelection region,
  }) async {
    radiusLabel = value;
    await load(region: region);
  }

  Future<void> setIncludeKakao(
    bool enabled, {
    required RegionSelection region,
  }) async {
    includeKakao = enabled;
    await load(region: region);
  }

  Future<void> load({
    required RegionSelection region,
    double? lat,
    double? lng,
  }) async {
    loading = true;
    error = null;
    selectedPoint = null;
    _notifyIfAlive();

    final queryLat = lat ?? myGpsCoords?.latitude;
    final queryLng = lng ?? myGpsCoords?.longitude;

    try {
      final res = await apiClient.fetchNearbyCollectionPoints(
        category: category,
        lat: queryLat,
        lng: queryLng,
        region: region.regionText,
        dong: region.neighborhood,
        radiusM: radii[radiusLabel] ?? 2000,
        limit: 80,
        includeExternal: includeKakao,
      );
      if (_disposed) return;
      result = res;
      loading = false;
      _notifyIfAlive();
    } catch (e) {
      if (_disposed) return;
      error = '수거장소 조회 실패: $e';
      loading = false;
      _notifyIfAlive();
    }
  }

  /// 탭 진입 시 자동으로 내 위치를 확인하고, GPS 실패 시 선택 지역 기준으로 자연스럽게 폴백합니다.
  Future<GpsCoordinates?> useMyGps({
    required RegionSelection region,
    bool silentOnError = false,
  }) async {
    locatingGps = true;
    gpsError = null;
    _notifyIfAlive();

    try {
      final fetcher = locationFetcher ?? fetchCurrentGpsCoordinates;
      final coords = await fetcher();
      if (_disposed) return null;
      myGpsCoords = LatLng(coords.lat, coords.lng);
      locatingGps = false;
      _notifyIfAlive();
      await load(region: region, lat: coords.lat, lng: coords.lng);
      return coords;
    } catch (e) {
      if (_disposed) return null;
      locatingGps = false;
      if (!silentOnError) {
        gpsError = '$e';
      }
      _notifyIfAlive();
      await load(region: region);
      return null;
    }
  }
}
