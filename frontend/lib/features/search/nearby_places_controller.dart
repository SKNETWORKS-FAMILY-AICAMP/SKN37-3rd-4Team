import 'package:file_picker/file_picker.dart';
import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/location_service.dart';
import '../../core/recycle_api_client.dart';

/// 주변 특수 폐기물 수거장소 검색, GPS 좌표 조회, 지도 선택 상태를 관리하는 컨트롤러.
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
  bool useCoords = false;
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
    double? lat,
    double? lng,
  }) async {
    category = value;
    await load(region: region, lat: lat, lng: lng);
  }

  Future<void> setRadiusLabel(
    String value, {
    required RegionSelection region,
    double? lat,
    double? lng,
  }) async {
    radiusLabel = value;
    await load(region: region, lat: lat, lng: lng);
  }

  Future<void> setUseCoords(
    bool enabled, {
    required RegionSelection region,
    double? lat,
    double? lng,
  }) async {
    useCoords = enabled;
    if (!enabled) myGpsCoords = null;
    await load(region: region, lat: lat, lng: lng);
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

    try {
      final res = await apiClient.fetchNearbyCollectionPoints(
        category: category,
        lat: useCoords ? lat : null,
        lng: useCoords ? lng : null,
        region: region.regionText,
        dong: region.neighborhood,
        radiusM: radii[radiusLabel] ?? 2000,
        limit: 80,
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

  Future<GpsCoordinates?> useMyGps({required RegionSelection region}) async {
    locatingGps = true;
    gpsError = null;
    _notifyIfAlive();

    try {
      final fetcher = locationFetcher ?? fetchCurrentGpsCoordinates;
      final coords = await fetcher();
      if (_disposed) return null;
      useCoords = true;
      myGpsCoords = LatLng(coords.lat, coords.lng);
      locatingGps = false;
      _notifyIfAlive();
      await load(region: region, lat: coords.lat, lng: coords.lng);
      return coords;
    } catch (e) {
      if (_disposed) return null;
      locatingGps = false;
      gpsError = '$e';
      _notifyIfAlive();
      return null;
    }
  }

  Future<int?> uploadCsv({
    required RegionSelection region,
    double? lat,
    double? lng,
  }) async {
    final files = await FilePicker.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['csv'],
    );
    if (files.isEmpty) {
      return null;
    }
    final file = files.first;
    final bytes = await file.readAsBytes();
    final count = await apiClient.importCollectionPointsCsv(
      bytes: bytes,
      filename: file.name,
      defaultCategory: category == '전체' ? null : category,
    );
    await load(region: region, lat: lat, lng: lng);
    return count;
  }
}
