import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:recycle_all_app/core/recycle_api_client.dart';
import 'package:recycle_all_app/main.dart';

void main() {
  test('RecycleApiClient checks health and parses SSE chat stream', () async {
    final mockClient = MockClient.streaming((request, bodyStream) async {
      if (request.url.path.endsWith('/health')) {
        return http.StreamedResponse(
          Stream.value(utf8.encode('{"status":"ok"}')),
          200,
        );
      }
      if (request.url.path.endsWith('/ready')) {
        return http.StreamedResponse(
          Stream.value(
            utf8.encode(
              '{"status":"ready","checks":{"database":{"ok":true},"chroma":{"ok":true,"doc_count":320}}}',
            ),
          ),
          200,
        );
      }
      if (request.url.path.endsWith('/chat/stream')) {
        const sse = 'event: status\n'
            'data: {"node":"parse_query","label":"질의 분석 완료"}\n\n'
            'event: answer\n'
            'data: {"item":"페트병","disposal_category":"플라스틱류","steps":["라벨 제거 후 압착 배출"],"warnings":[],"citations":[],"is_fallback":false}\n\n'
            'event: done\n'
            'data: {"ok":true}\n\n';
        return http.StreamedResponse(Stream.value(utf8.encode(sse)), 200);
      }
      return http.StreamedResponse(Stream.value(utf8.encode('{}')), 404);
    });

    final api = RecycleApiClient(client: mockClient, baseUrl: 'http://localhost:8000/api/v1');
    final health = await api.checkHealth();
    expect(health.isHealthy, isTrue);
    expect(health.collectionCount, 320);

    final events = await api.streamChat(query: '페트병 어떻게 버려?', lang: 'auto').toList();
    expect(events.first.statusLabel, '질의 분석 완료');
    expect(events.last.answer?.item, '페트병');
    expect(events.last.answer?.disposalCategory, '플라스틱류');
  });

  testWidgets('RecycleAllApp renders health badge and 4 tabs', (tester) async {
    final mockClient = MockClient((request) async {
      if (request.url.path.endsWith('/health')) {
        return http.Response('{"status":"ok"}', 200);
      }
      if (request.url.path.endsWith('/ready')) {
        return http.Response(
          '{"status":"ready","database_ok":true,"chroma_ok":true,"chroma_count":150}',
          200,
        );
      }
      return http.Response('{}', 404);
    });

    final api = RecycleApiClient(client: mockClient, baseUrl: 'http://localhost:8000/api/v1');
    await tester.pumpWidget(RecycleAllApp(apiClient: api));
    await tester.pumpAndSettle();

    expect(find.text('♻ Re:Cycle All'), findsOneWidget);
    expect(find.text('FastAPI 연결됨 (150건)'), findsOneWidget);
    expect(find.text('AI 상담'), findsOneWidget);
    expect(find.text('수거 장소'), findsOneWidget);
  });
}
