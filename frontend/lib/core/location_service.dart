import 'dart:async';

import 'package:geolocator/geolocator.dart';

class GpsCoordinates {
  const GpsCoordinates({required this.lat, required this.lng});

  final double lat;
  final double lng;
}

class GpsLocationException implements Exception {
  const GpsLocationException(this.message);

  final String message;

  @override
  String toString() => message;
}

typedef GpsLocationFetcher = Future<GpsCoordinates> Function();

Future<GpsCoordinates> fetchCurrentGpsCoordinates() async {
  try {
    final serviceEnabled = await Geolocator.isLocationServiceEnabled();
    if (!serviceEnabled) {
      throw const GpsLocationException(
        '위치 서비스(GPS)가 꺼져 있습니다. 기기/브라우저 설정에서 켜 주세요.',
      );
    }

    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.denied) {
      throw const GpsLocationException('위치 권한이 거부되었습니다.');
    }
    if (permission == LocationPermission.deniedForever) {
      throw const GpsLocationException(
        '위치 권한이 영구 거부되었습니다. 브라우저 또는 앱 설정에서 위치 권한을 허용해 주세요.',
      );
    }

    final pos = await Geolocator.getCurrentPosition(
      locationSettings: const LocationSettings(
        accuracy: LocationAccuracy.high,
        timeLimit: Duration(seconds: 10),
      ),
    );
    return GpsCoordinates(lat: pos.latitude, lng: pos.longitude);
  } on GpsLocationException {
    rethrow;
  } on TimeoutException {
    throw const GpsLocationException('현재 위치를 가져오는 데 시간이 초과되었습니다.');
  } catch (e) {
    throw GpsLocationException('GPS 위치 확인 중 오류가 발생했습니다: $e');
  }
}
