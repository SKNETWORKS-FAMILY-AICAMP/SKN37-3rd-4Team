import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/app_theme.dart';
import '../../core/recycle_api_client.dart';

/// 폐기물 분류·세부 품목 사전 조회 화면.
class ItemCatalogView extends StatefulWidget {
  const ItemCatalogView({super.key, required this.apiClient});

  final RecycleApiClient apiClient;

  @override
  State<ItemCatalogView> createState() => _ItemCatalogViewState();
}

class _ItemCatalogViewState extends State<ItemCatalogView> {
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
    if (_loading) {
      return const Center(
        child: CircularProgressIndicator(color: AppColors.seedGreen),
      );
    }
    if (_error != null) {
      return Center(
        child: Text(
          _error!,
          style: const TextStyle(color: AppColors.dangerText),
        ),
      );
    }

    final uniqueNames = _items.map((e) => e.item).toSet().toList()..sort();
    final matchedRows = _selectedItemName == null
        ? const <CatalogItem>[]
        : _items.where((e) => e.item == _selectedItemName).toList();

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        const Text(
          '폐기물 품목 사전',
          style: TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.w800,
            color: AppColors.textPrimary,
            letterSpacing: -0.3,
          ),
        ),
        const SizedBox(height: 4),
        const Text(
          '분류와 세부 품목을 선택하면 공식 분리배출 기준을 확인할 수 있어요.',
          style: TextStyle(fontSize: 13, color: AppColors.textSecondary),
        ),
        const SizedBox(height: 14),
        DropdownButtonFormField<String>(
          initialValue:
              _categories.contains(_selectedCategory) ? _selectedCategory : null,
          decoration: const InputDecoration(labelText: '폐기물 분류'),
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
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            initialValue:
                uniqueNames.contains(_selectedItemName) ? _selectedItemName : null,
            decoration: const InputDecoration(labelText: '세부 품목'),
            items: uniqueNames
                .map((n) => DropdownMenuItem(value: n, child: Text(n)))
                .toList(),
            onChanged: (name) => setState(() => _selectedItemName = name),
          ),
        ],
        if (matchedRows.isNotEmpty) ...[
          const SizedBox(height: 16),
          Container(
            padding: const EdgeInsets.all(18),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: AppColors.borderGray),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        _selectedItemName!,
                        style: const TextStyle(
                          fontSize: 19,
                          fontWeight: FontWeight.w800,
                          color: AppColors.textPrimary,
                          letterSpacing: -0.3,
                        ),
                      ),
                    ),
                    if (_selectedCategory != null)
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 10,
                          vertical: 4,
                        ),
                        decoration: BoxDecoration(
                          color: AppColors.primarySoft,
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: Text(
                          _selectedCategory!,
                          style: const TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                            color: AppColors.deepForest,
                          ),
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 12),
                for (var idx = 0; idx < matchedRows.length; idx++) ...[
                  if (idx > 0)
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 12),
                      child: Divider(height: 1),
                    ),
                  if (matchedRows[idx].categoryPath.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Text(
                        matchedRows[idx].categoryPath,
                        style: const TextStyle(
                          fontSize: 12,
                          color: AppColors.textTertiary,
                        ),
                      ),
                    ),
                  const Text(
                    '분리배출 방법',
                    style: TextStyle(
                      fontWeight: FontWeight.w700,
                      fontSize: 13.5,
                      color: AppColors.seedGreen,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    matchedRows[idx].disposalMethod.isEmpty
                        ? '등록된 정보가 없습니다.'
                        : matchedRows[idx].disposalMethod,
                    style: const TextStyle(
                      fontSize: 14.5,
                      height: 1.5,
                      color: AppColors.textPrimary,
                    ),
                  ),
                  if (matchedRows[idx].notice.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: AppColors.bgSubtle,
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: Text(
                        matchedRows[idx].notice,
                        style: const TextStyle(
                          fontSize: 12.5,
                          height: 1.45,
                          color: AppColors.textSecondary,
                        ),
                      ),
                    ),
                  ],
                  if (matchedRows[idx].sourceUrl.startsWith('http')) ...[
                    const SizedBox(height: 10),
                    OutlinedButton.icon(
                      onPressed: () =>
                          launchUrl(Uri.parse(matchedRows[idx].sourceUrl)),
                      icon: const Icon(Icons.open_in_new_rounded, size: 15),
                      label: const Text('출처 · 공식 품목사전'),
                    ),
                  ] else if (matchedRows[idx].source.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Text(
                      matchedRows[idx].source,
                      style: const TextStyle(
                        fontSize: 11.5,
                        color: AppColors.textTertiary,
                      ),
                    ),
                  ],
                ],
              ],
            ),
          ),
        ],
      ],
    );
  }
}
