import 'package:material_ui/material_ui.dart';

import '../core/app_theme.dart';

/// 레이아웃 시프트를 방지하는 부드러운 펄스형 스켈레톤 박스.
class SkeletonBox extends StatefulWidget {
  const SkeletonBox({
    super.key,
    this.width,
    required this.height,
    this.borderRadius = 10,
  });

  final double? width;
  final double height;
  final double borderRadius;

  @override
  State<SkeletonBox> createState() => _SkeletonBoxState();
}

class _SkeletonBoxState extends State<SkeletonBox>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1100),
    )..repeat(reverse: true);
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, _) {
        final color = Color.lerp(
          AppColors.bgInput,
          AppColors.borderGray,
          _controller.value,
        );
        return Container(
          width: widget.width,
          height: widget.height,
          decoration: BoxDecoration(
            color: color,
            borderRadius: BorderRadius.circular(widget.borderRadius),
          ),
        );
      },
    );
  }
}

/// 카드 형태의 고정 높이 스켈레톤 플레이스홀더.
class SkeletonCard extends StatelessWidget {
  const SkeletonCard({
    super.key,
    this.height = 112,
    this.padding = const EdgeInsets.all(16),
  });

  final double height;
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) {
    return Container(
      height: height,
      padding: padding,
      decoration: BoxDecoration(
        color: AppColors.bgCanvas,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.borderGray),
      ),
      child: const Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          SkeletonBox(width: 120, height: 14, borderRadius: 6),
          SizedBox(height: 10),
          SkeletonBox(height: 16, borderRadius: 6),
          SizedBox(height: 8),
          SkeletonBox(width: 200, height: 13, borderRadius: 6),
        ],
      ),
    );
  }
}
