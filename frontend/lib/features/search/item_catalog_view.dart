import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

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
                  Text(
                    _selectedItemName!,
                    style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
                  ),
                  Text(
                    _selectedCategory ?? '',
                    style: const TextStyle(fontSize: 12, color: Colors.black54),
                  ),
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
