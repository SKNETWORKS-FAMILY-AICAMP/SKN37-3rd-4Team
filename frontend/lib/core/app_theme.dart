import 'package:material_ui/material_ui.dart';

/// 앱 전역 색상·테마 토큰 (당근 스타일 라이트 UI + 눈이 편안한 세이지 그린 베이스).
/// 추후 UI 리디자인 시 이 파일의 색상/테마만 변경해도 전체 화면 톤이 일괄 반영됩니다.
class AppColors {
  const AppColors._();

  // Brand Greens (기존 #2F6B57 베이스, 눈이 편안하고 선명한 세이지 에메랄드 톤)
  static const Color seedGreen = Color(0xFF2D7A5E);
  static const Color deepForest = Color(0xFF1F5A45);
  static const Color primarySoft = Color(0xFFECF6F1);
  static const Color primaryBorder = Color(0xFFCDE5DA);

  // Neutral Surfaces (당근 스타일 화이트 캔버스 + 부드러운 쿨/웜 그레이 레이어)
  static const Color bgCanvas = Color(0xFFFFFFFF);
  static const Color bgSubtle = Color(0xFFF7F8FA);
  static const Color bgInput = Color(0xFFF2F3F6);
  static const Color surfaceMint = Color(0xFFF7F8FA);
  static const Color softGreenBg = Color(0xFFECF6F1);
  static const Color softSlateBg = Color(0xFFF7F8FA);
  static const Color borderGray = Color(0xFFEAECEF);
  static const Color borderStrong = Color(0xFFD8DCE2);

  // Text Hierarchy (순수 검정 대신 눈의 피로를 줄이는 다크 차콜 그레이)
  static const Color textPrimary = Color(0xFF212124);
  static const Color textSecondary = Color(0xFF4D5159);
  static const Color textTertiary = Color(0xFF868B94);
  static const Color textDisabled = Color(0xFFADB1B8);

  // Semantic Status
  static const Color statusHealthy = Color(0xFF207A4C);
  static const Color statusHealthyBg = Color(0xFFECFDF3);
  static const Color statusWarning = Color(0xFFB45309);
  static const Color statusWarningBg = Color(0xFFFEF7E6);
  static const Color statusWarningBorder = Color(0xFFF5D89A);
  static const Color statusOffline = Color(0xFFC92A2A);
  static const Color dangerText = Color(0xFFC92A2A);
  static const Color dangerBg = Color(0xFFFFF5F5);
  static const Color sirenBg = Color(0xFFFFF0F0);
  static const Color sirenBorder = Color(0xFFFFA8A8);

  // Kakao Brand
  static const Color kakaoYellow = Color(0xFFFEE500);
  static const Color kakaoText = Color(0xFF191919);

  // Map & Collection Pins
  static const Color gpsMarkerBlue = Color(0xFF2563EB);
  static const Color defaultPinGray = Color(0xFF6B7280);

  static const Map<String, Color> collectionPinColors = {
    '의류수거함': Color(0xFF2D7A5E),
    '폐건전지': Color(0xFFE07A2F),
    '폐의약품': Color(0xFFD64550),
    '폐형광등': Color(0xFFC99A12),
    '소형가전': Color(0xFF3B82F6),
    '종이팩': Color(0xFF10B981),
  };
}

class AppTheme {
  const AppTheme._();

  static ThemeData light() {
    final baseScheme = ColorScheme.fromSeed(
      seedColor: AppColors.seedGreen,
      brightness: Brightness.light,
    ).copyWith(
      primary: AppColors.seedGreen,
      onPrimary: Colors.white,
      primaryContainer: AppColors.primarySoft,
      onPrimaryContainer: AppColors.deepForest,
      secondary: AppColors.deepForest,
      onSecondary: Colors.white,
      secondaryContainer: AppColors.bgInput,
      onSecondaryContainer: AppColors.textPrimary,
      surface: AppColors.bgCanvas,
      onSurface: AppColors.textPrimary,
      onSurfaceVariant: AppColors.textSecondary,
      outline: AppColors.borderStrong,
      outlineVariant: AppColors.borderGray,
      error: AppColors.dangerText,
    );

    return ThemeData(
      useMaterial3: true,
      colorScheme: baseScheme,
      scaffoldBackgroundColor: AppColors.bgCanvas,
      canvasColor: AppColors.bgCanvas,
      dividerColor: AppColors.borderGray,
      dividerTheme: const DividerThemeData(
        color: AppColors.borderGray,
        thickness: 1,
        space: 1,
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: AppColors.bgCanvas,
        foregroundColor: AppColors.textPrimary,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        titleTextStyle: TextStyle(
          color: AppColors.textPrimary,
          fontSize: 18,
          fontWeight: FontWeight.w800,
          letterSpacing: -0.3,
        ),
      ),
      cardTheme: CardThemeData(
        color: AppColors.bgCanvas,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        margin: const EdgeInsets.only(bottom: 10),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: const BorderSide(color: AppColors.borderGray, width: 1),
        ),
      ),
      bottomSheetTheme: const BottomSheetThemeData(
        backgroundColor: AppColors.bgCanvas,
        surfaceTintColor: Colors.transparent,
        dragHandleColor: Color(0xFFD1D5DB),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
        ),
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: AppColors.bgCanvas,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
        ),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: AppColors.bgCanvas,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        height: 64,
        indicatorColor: AppColors.primarySoft,
        labelTextStyle: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return TextStyle(
            fontSize: 11.5,
            fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
            color: selected ? AppColors.textPrimary : AppColors.textTertiary,
          );
        }),
        iconTheme: WidgetStateProperty.resolveWith((states) {
          final selected = states.contains(WidgetState.selected);
          return IconThemeData(
            size: 24,
            color: selected ? AppColors.seedGreen : AppColors.textTertiary,
          );
        }),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: AppColors.seedGreen,
          foregroundColor: Colors.white,
          elevation: 0,
          minimumSize: const Size(0, 48),
          padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 12),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
          ),
          textStyle: const TextStyle(
            fontSize: 15,
            fontWeight: FontWeight.w700,
            letterSpacing: -0.2,
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: AppColors.textPrimary,
          backgroundColor: AppColors.bgCanvas,
          side: const BorderSide(color: AppColors.borderStrong, width: 1),
          minimumSize: const Size(0, 44),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
          ),
          textStyle: const TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.w600,
            letterSpacing: -0.2,
          ),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          foregroundColor: AppColors.seedGreen,
          textStyle: const TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: AppColors.bgInput,
        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        hintStyle: const TextStyle(
          color: AppColors.textTertiary,
          fontSize: 14,
        ),
        labelStyle: const TextStyle(
          color: AppColors.textSecondary,
          fontSize: 13.5,
        ),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: Colors.transparent),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: AppColors.borderGray),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: AppColors.seedGreen, width: 1.5),
        ),
      ),
      chipTheme: ChipThemeData(
        backgroundColor: AppColors.bgInput,
        selectedColor: AppColors.primarySoft,
        showCheckmark: false,
        side: WidgetStateBorderSide.resolveWith((states) {
          if (states.contains(WidgetState.selected)) {
            return const BorderSide(color: AppColors.seedGreen, width: 1.1);
          }
          return const BorderSide(color: Colors.transparent);
        }),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
        ),
        labelStyle: const TextStyle(
          color: AppColors.textPrimary,
          fontSize: 13,
          fontWeight: FontWeight.w600,
        ),
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      ),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: AppColors.textPrimary,
        contentTextStyle: const TextStyle(color: Colors.white, fontSize: 13.5),
        behavior: SnackBarBehavior.floating,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
        ),
      ),
      textTheme: const TextTheme(
        headlineSmall: TextStyle(
          color: AppColors.textPrimary,
          fontWeight: FontWeight.w800,
          letterSpacing: -0.4,
        ),
        titleLarge: TextStyle(
          color: AppColors.textPrimary,
          fontWeight: FontWeight.w800,
          letterSpacing: -0.3,
        ),
        titleMedium: TextStyle(
          color: AppColors.textPrimary,
          fontWeight: FontWeight.w700,
          letterSpacing: -0.2,
        ),
        bodyLarge: TextStyle(
          color: AppColors.textPrimary,
          fontSize: 15,
          height: 1.5,
        ),
        bodyMedium: TextStyle(
          color: AppColors.textPrimary,
          fontSize: 14,
          height: 1.48,
        ),
        bodySmall: TextStyle(
          color: AppColors.textSecondary,
          fontSize: 12.5,
          height: 1.4,
        ),
      ),
    );
  }
}
