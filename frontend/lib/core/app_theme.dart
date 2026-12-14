import 'package:material_ui/material_ui.dart';

/// 앱 전역 색상·테마 토큰.
/// 추후 UI 리디자인 시 이 파일의 색상/테마만 변경해도 전체 화면 톤이 일괄 반영됩니다.
class AppColors {
  const AppColors._();

  static const Color seedGreen = Color(0xFF2F6B57);
  static const Color deepForest = Color(0xFF1B4332);
  static const Color surfaceMint = Color(0xFFF6FAF7);
  static const Color softGreenBg = Color(0xFFF0FDF4);
  static const Color softSlateBg = Color(0xFFF8FAFC);
  static const Color borderGray = Color(0xFFE5E7EB);

  static const Color statusHealthy = Color(0xFF1B5E20);
  static const Color statusOffline = Color(0xFFB71C1C);
  static const Color dangerText = Color(0xFF991B1B);
  static const Color sirenBg = Color(0xFFFEE2E2);
  static const Color sirenBorder = Color(0xFFEF4444);

  static const Color gpsMarkerBlue = Color(0xFF2563EB);
  static const Color defaultPinGray = Color(0xFF4B5563);

  static const Map<String, Color> collectionPinColors = {
    '의류수거함': Color(0xFF2F6B57),
    '폐건전지': Color(0xFFE67E22),
    '폐의약품': Color(0xFFD64550),
    '폐형광등': Color(0xFFD4AC0D),
    '소형가전': Color(0xFF3B82F6),
    '종이팩': Color(0xFF10B981),
  };
}

class AppTheme {
  const AppTheme._();

  static ThemeData light() {
    return ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(
        seedColor: AppColors.seedGreen,
        surface: AppColors.surfaceMint,
      ),
    );
  }
}
