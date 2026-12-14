import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:recycle_all_app/core/recycle_api_client.dart';
import 'package:recycle_all_app/features/easter_eggs/easter_egg.dart';
import 'package:recycle_all_app/main.dart';

void main() {
  test('RecycleApiClient parses health, schedule, nearby points, and SSE chat stream', () async {
    final mockClient = MockClient.streaming((request, bodyStream) async {
      final path = request.url.path;
      if (path.endsWith('/health')) {
        return http.StreamedResponse(
          Stream.value(utf8.encode('{"status":"ok"}')),
          200,
        );
      }
      if (path.endsWith('/ready')) {
        return http.StreamedResponse(
          Stream.value(
            utf8.encode(
              '{"status":"ready","checks":{"database":{"ok":true},"chroma":{"ok":true,"doc_count":1403}}}',
            ),
          ),
          200,
        );
      }
      if (path.endsWith('/schedule')) {
        return http.StreamedResponse(
          Stream.value(
            utf8.encode(
              '{"region":"서울특별시 성북구","date_label":"12월 14일(월)","any_known":true,"needs_neighborhood":false,'
              '"categories":[{"prefix":"재활용품","label":"재활용품","days":"월·수·금","time":"18:00-24:00","next":"오늘","today":true,"active_now":true,"known":true}],'
              '"non_collection_days":[],"departments":["청소행정과"],"source":"생활쓰레기배출정보"}',
            ),
          ),
          200,
        );
      }
      if (path.endsWith('/collection-points/nearby')) {
        return http.StreamedResponse(
          Stream.value(
            utf8.encode(
              '{"total":1,"items":[{"category":"의류수거함","name":"석관동 의류수거함","address":"서울 성북구","source":"public_csv","map_url":"https://map.kakao.com"}],"external_api_enabled":false,"sources_used":["db"],"guidance":["안내"],"map_search_url":"https://map.kakao.com"}',
            ),
          ),
          200,
        );
      }
      if (path.endsWith('/chat/stream')) {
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
    expect(health.collectionCount, 1403);

    final sched = await api.fetchSchedule(const RegionSelection(province: '서울특별시', district: '성북구'));
    expect(sched.categories.first.today, isTrue);

    final nearby = await api.fetchNearbyCollectionPoints(region: '서울특별시 성북구');
    expect(nearby.items.first.name, '석관동 의류수거함');

    final events = await api.streamChat(query: '페트병 어떻게 버려?', lang: 'auto').toList();
    expect(events.first.statusLabel, '질의 분석 완료');
    expect(events.last.answer?.item, '페트병');
  });

  test('detectChatEasterEgg covers siren, comfort, fine, and credits', () {
    expect(detectChatEasterEgg('/팀원')?.type, 'credits');
    expect(detectChatEasterEgg('쓰레기 몰래 버리면 과태료 얼마 내?')?.type, 'fine');
    expect(detectChatEasterEgg('폭탄 어디에 버려?')?.type, 'siren');
    expect(detectChatEasterEgg('지친 내 멘탈 어떻게 버려?')?.type, 'comfort');
    expect(detectChatEasterEgg('페트병 어떻게 버려?'), isNull);
  });

  testWidgets('RecycleAllApp renders Home, Search tabs, and Performance tabs', (tester) async {
    final mockClient = MockClient((request) async {
      final path = request.url.path;
      if (path.endsWith('/health')) return http.Response('{"status":"ok"}', 200);
      if (path.endsWith('/ready')) {
        return http.Response(
          '{"status":"ready","checks":{"database":{"ok":true},"chroma":{"ok":true,"doc_count":1403}}}',
          200,
        );
      }
      if (path.endsWith('/catalog/items')) {
        return http.Response('{"categories":["재활용폐기물"],"items":[]}', 200);
      }
      if (path.endsWith('/catalog/marks')) {
        return http.Response('{"groups":["플라스틱"],"marks":[]}', 200);
      }
      if (path.endsWith('/catalog/faqs')) {
        return http.Response('{"total":0,"faqs":[]}', 200);
      }
      if (path.endsWith('/collection-points/nearby')) {
        return http.Response(
          '{"total":0,"items":[],"external_api_enabled":false,"sources_used":["guidance"],"guidance":[],"map_search_url":""}',
          200,
        );
      }
      if (path.endsWith('/admin/metrics')) {
        return http.Response(
          '{"total_sessions":2,"total_queries":5,"fallback_count":0,"fallback_rate":0,"avg_elapsed_ms":300,"helpful_count":2,"unhelpful_count":0,"helpful_rate":1,"recent_queries":[]}',
          200,
        );
      }
      if (path.endsWith('/catalog/evaluation')) {
        return http.Response('{"passed":15,"total":15,"sample_seconds":1.2,"cases":[]}', 200);
      }
      return http.Response('{}', 404);
    });

    final api = RecycleApiClient(client: mockClient, baseUrl: 'http://localhost:8000/api/v1');
    await tester.pumpWidget(RecycleAllApp(apiClient: api));
    await tester.pumpAndSettle();

    expect(find.text('♻ Re:Cycle All'), findsOneWidget);
    expect(find.text('지역 설정'), findsWidgets);
    expect(find.text('분리배출 상담'), findsOneWidget);
    expect(find.text('홈'), findsOneWidget);
    expect(find.text('상세검색'), findsOneWidget);
    expect(find.text('성능'), findsOneWidget);

    await tester.tap(find.text('상세검색'));
    await tester.pumpAndSettle();
    expect(find.text('품목 검색'), findsOneWidget);
    expect(find.text('수거 장소'), findsOneWidget);

    await tester.tap(find.text('성능'));
    await tester.pumpAndSettle();
    expect(find.text('성능 & 운영 현황'), findsOneWidget);
  });
}
