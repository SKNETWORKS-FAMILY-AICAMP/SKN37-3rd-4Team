import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:recycle_all_app/admin_main.dart';
import 'package:recycle_all_app/core/auth_controller.dart';
import 'package:recycle_all_app/core/location_service.dart';
import 'package:recycle_all_app/core/recycle_api_client.dart';
import 'package:recycle_all_app/features/easter_eggs/easter_egg.dart';
import 'package:recycle_all_app/features/home/app_loading_screen.dart';
import 'package:recycle_all_app/features/home/chat_section.dart';
import 'package:recycle_all_app/main.dart';
import 'package:shared_preferences/shared_preferences.dart';

http.Response _jsonOk(String body, [int status = 200]) => http.Response.bytes(
      utf8.encode(body),
      status,
      headers: const {'content-type': 'application/json; charset=utf-8'},
    );

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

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
      if (path.endsWith('/meta/reverse-geocode')) {
        return http.StreamedResponse(
          Stream.value(
            utf8.encode(
              '{"matched":true,"province":"서울특별시","district":"성북구","neighborhood":"석관동","source":"db_nearest","distance_m":24,"message":"현재 위치가 서울특별시 성북구 석관동으로 감지되었습니다."}',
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

    final rev = await api.reverseGeocode(37.6137, 127.0626);
    expect(rev.matched, isTrue);
    expect(rev.province, '서울특별시');
    expect(rev.district, '성북구');
    expect(rev.neighborhood, '석관동');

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

  testWidgets('AppLoadingScreen switches from Stage 1 empathy copy to Stage 2 after 3s', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: AppLoadingScreen(stageTwoDelay: Duration(seconds: 3)),
      ),
    );
    await tester.pump();

    expect(find.text('Re:Cycle All'), findsOneWidget);
    expect(find.text(AppLoadingScreen.stageTwoMessage), findsNothing);

    await tester.pump(const Duration(seconds: 3, milliseconds: 100));
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.text(AppLoadingScreen.stageTwoMessage), findsOneWidget);
  });

  testWidgets('RecycleAllApp renders Home dashboard, 4 bottom tabs, center FAB chat, and Settings', (tester) async {
    final mockClient = MockClient((request) async {
      final path = request.url.path;
      if (path.endsWith('/health')) return _jsonOk('{"status":"ok"}');
      if (path.endsWith('/ready')) {
        return _jsonOk(
          '{"status":"ready","checks":{"database":{"ok":true},"chroma":{"ok":true,"doc_count":1403}}}',
        );
      }
      if (path.endsWith('/tips/random')) {
        return _jsonOk(
          '{"id":1,"category":"common","title":"영수증은 일반쓰레기예요","body":"감열지 영수증은 종량제 봉투에 버려주세요.","tag":"종이류","is_active":true}',
        );
      }
      if (path.endsWith('/sessions')) {
        return _jsonOk('{"items":[]}');
      }
      if (path.endsWith('/catalog/items')) {
        return _jsonOk('{"categories":["재활용폐기물"],"items":[]}');
      }
      if (path.endsWith('/catalog/marks')) {
        return _jsonOk('{"groups":["플라스틱"],"marks":[]}');
      }
      if (path.endsWith('/catalog/faqs')) {
        return _jsonOk('{"total":0,"faqs":[]}');
      }
      if (path.endsWith('/collection-points/nearby')) {
        return _jsonOk(
          '{"total":0,"items":[],"external_api_enabled":false,"sources_used":["guidance"],"guidance":[],"map_search_url":""}',
        );
      }
      return _jsonOk('{}', 404);
    });

    final api = RecycleApiClient(client: mockClient, baseUrl: 'http://localhost:8000/api/v1');
    await tester.pumpWidget(
      RecycleAllApp(
        apiClient: api,
        initialGuestMode: true,
        locationFetcher: () async => const GpsCoordinates(lat: 37.5665, lng: 126.9780),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Re:Cycle All'), findsOneWidget);
    expect(find.text('지역 설정'), findsWidgets);
    expect(find.text('영수증은 일반쓰레기예요'), findsOneWidget);
    expect(find.text('상세검색'), findsOneWidget);
    expect(find.text('대화기록'), findsOneWidget);
    expect(find.text('주변수거함'), findsOneWidget);
    expect(find.text('환경설정'), findsOneWidget);
    expect(find.byTooltip('분리배출 AI 대화 시작'), findsOneWidget);

    await tester.tap(find.text('상세검색'));
    await tester.pumpAndSettle();
    expect(find.text('품목 검색'), findsOneWidget);
    expect(find.text('재활용 품목'), findsOneWidget);
    expect(find.text('Q&A'), findsOneWidget);
    expect(find.byTooltip('홈으로 돌아가기'), findsOneWidget);

    await tester.tap(find.text('주변수거함'));
    await tester.pumpAndSettle();
    expect(find.text('내 위치 갱신'), findsOneWidget);
    expect(find.text('카카오 API 검색'), findsOneWidget);

    await tester.tap(find.text('환경설정'));
    await tester.pumpAndSettle();
    expect(find.text('내 공간 관리 (집 · 직장 · 자주 가는 곳)'), findsOneWidget);
    await tester.drag(find.byType(ListView).last, const Offset(0, -420));
    await tester.pumpAndSettle();
    expect(find.text('알림함'), findsOneWidget);
    expect(find.text('고객문의 · 개발자 피드백'), findsOneWidget);
    expect(find.byTooltip('알림'), findsOneWidget);

    // 중앙 로고 FAB로 AI 채팅 화면 진입 확인
    await tester.tap(find.byTooltip('분리배출 AI 대화 시작'));
    await tester.pumpAndSettle();
    expect(find.text('분리배출 AI 상담'), findsOneWidget);
    expect(find.byTooltip('분리배출 AI 대화 시작'), findsNothing);

    // 상단 홈 버튼으로 홈 대시보드 복귀 확인
    await tester.tap(find.byTooltip('홈으로 돌아가기'));
    await tester.pumpAndSettle();
    expect(find.text('Re:Cycle All'), findsOneWidget);
  });

  testWidgets('RecycleAllAdminApp renders 4 admin management tabs', (tester) async {
    final mockClient = MockClient((request) async {
      final path = request.url.path;
      if (path.endsWith('/health')) return _jsonOk('{"status":"ok"}');
      if (path.endsWith('/ready')) {
        return _jsonOk(
          '{"status":"ready","checks":{"database":{"ok":true},"chroma":{"ok":true,"doc_count":1403}}}',
        );
      }
      if (path.endsWith('/admin/metrics')) {
        return _jsonOk(
          '{"total_sessions":2,"total_queries":5,"fallback_count":0,"fallback_rate":0,"avg_elapsed_ms":300,"helpful_count":2,"unhelpful_count":0,"helpful_rate":1,"recent_queries":[]}',
        );
      }
      if (path.endsWith('/catalog/evaluation')) {
        return _jsonOk('{"passed":15,"total":15,"sample_seconds":1.2,"cases":[]}');
      }
      if (path.endsWith('/admin/spaces/verifications')) {
        return _jsonOk('{"total":0,"pending_count":0,"verified_count":0,"items":[]}');
      }
      if (path.endsWith('/admin/tips')) {
        return _jsonOk('{"total":1,"active_count":1,"items":[{"id":1,"category":"common","title":"테스트 팁","body":"본문 내용입니다.","tag":"공통","is_active":true}]}');
      }
      if (path.endsWith('/admin/inquiries')) {
        return _jsonOk('{"total":0,"open_count":0,"in_progress_count":0,"resolved_count":0,"items":[]}');
      }
      return _jsonOk('{}', 404);
    });

    final api = RecycleApiClient(client: mockClient, baseUrl: 'http://localhost:8000/api/v1');
    await tester.pumpWidget(RecycleAllAdminApp(apiClient: api));
    await tester.pumpAndSettle();

    expect(find.text('ADMIN'), findsOneWidget);
    expect(find.text('성능 현황'), findsOneWidget);
    expect(find.text('공간 인증'), findsOneWidget);
    expect(find.text('팁 관리'), findsOneWidget);
    expect(find.text('고객문의'), findsOneWidget);

    await tester.tap(find.text('팁 관리'));
    await tester.pumpAndSettle();
    expect(find.text('테스트 팁'), findsOneWidget);

    await tester.tap(find.text('고객문의'));
    await tester.pumpAndSettle();
    expect(find.text('접수된 고객문의가 없습니다.'), findsOneWidget);
  });

  testWidgets('GPS button detects region in RegionPickerSheet and loads nearby GPS points', (tester) async {
    double? requestedNearbyLat;
    double? requestedNearbyLng;

    final mockClient = MockClient((request) async {
      final path = request.url.path;
      if (path.endsWith('/health')) return _jsonOk('{"status":"ok"}');
      if (path.endsWith('/ready')) {
        return _jsonOk(
          '{"status":"ready","checks":{"database":{"ok":true},"chroma":{"ok":true,"doc_count":1403}}}',
        );
      }
      if (path.endsWith('/tips/random')) {
        return _jsonOk(
          '{"id":1,"category":"common","title":"팁","body":"본문 내용입니다.","is_active":true}',
        );
      }
      if (path.endsWith('/sessions')) return _jsonOk('{"items":[]}');
      if (path.endsWith('/meta/regions')) {
        return _jsonOk(
          '{"domain":"schedule","total_sido":1,"total_regions":1,"sido_map":{"서울특별시":["성북구"]},"regions":["서울특별시 성북구"]}',
        );
      }
      if (path.endsWith('/meta/neighborhoods')) {
        return _jsonOk(
          '{"province":"서울특별시","district":"성북구","total":1,"neighborhoods":["석관동"]}',
        );
      }
      if (path.endsWith('/meta/reverse-geocode')) {
        return _jsonOk(
          '{"matched":true,"province":"서울특별시","district":"성북구","neighborhood":"석관동","source":"db_nearest","distance_m":15,"message":"현재 위치가 \'서울특별시 성북구 석관동\'(으)로 감지되었습니다."}',
        );
      }
      if (path.endsWith('/schedule')) {
        return _jsonOk(
          '{"region":"서울특별시 성북구","date_label":"12월 14일(월)","any_known":true,"needs_neighborhood":false,'
          '"categories":[{"prefix":"재활용품","label":"재활용품","days":"월·수·금","time":"18:00-24:00","next":"오늘","today":true,"active_now":true,"known":true}],'
          '"non_collection_days":[],"departments":["청소행정과"],"source":"생활쓰레기배출정보"}',
        );
      }
      if (path.endsWith('/catalog/items')) {
        return _jsonOk('{"categories":["재활용폐기물"],"items":[]}');
      }
      if (path.endsWith('/collection-points/nearby')) {
        if (request.url.queryParameters['lat'] != null) {
          requestedNearbyLat = double.tryParse(request.url.queryParameters['lat']!);
          requestedNearbyLng = double.tryParse(request.url.queryParameters['lng']!);
        }
        return _jsonOk(
          '{"total":1,"items":[{"category":"의류수거함","name":"석관동 GPS 의류수거함","address":"서울특별시 성북구 석관동","source":"public_csv","map_url":"https://map.kakao.com"}],"external_api_enabled":false,"sources_used":["db"],"guidance":[],"map_search_url":""}',
        );
      }
      return _jsonOk('{}', 404);
    });

    final api = RecycleApiClient(client: mockClient, baseUrl: 'http://localhost:8000/api/v1');
    await tester.pumpWidget(
      RecycleAllApp(
        apiClient: api,
        initialGuestMode: true,
        locationFetcher: () async => const GpsCoordinates(lat: 37.6137, lng: 127.0626),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('지역 설정').first);
    await tester.pumpAndSettle();

    await tester.tap(find.text('현재 위치(GPS)로 우리 동네 찾기'));
    await tester.pumpAndSettle();

    expect(find.textContaining('석관동'), findsWidgets);

    await tester.tap(find.text('지역 적용'));
    await tester.pumpAndSettle();

    expect(find.text('석관동'), findsWidgets);

    await tester.tap(find.text('주변수거함'));
    await tester.pumpAndSettle();

    // 탭 진입 시 자동으로 GPS 조회가 실행됨
    expect(requestedNearbyLat, closeTo(37.6137, 0.0001));
    expect(requestedNearbyLng, closeTo(127.0626, 0.0001));
    expect(find.text('내 현재 위치(GPS) 기준'), findsOneWidget);
    expect(find.text('내 위치 갱신'), findsOneWidget);
    expect(find.byTooltip('내 현재 위치'), findsOneWidget);

    await tester.drag(find.text('내 위치 갱신'), const Offset(0, -350));
    await tester.pumpAndSettle();
    expect(find.textContaining('석관동 GPS 의류수거함'), findsOneWidget);
  });

  testWidgets('Photo attachment opens camera, gallery, and file sheet options in Chat', (tester) async {
    PhotoSourceOption? selectedSource;
    final samplePng = base64Decode(
      'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
    );

    final mockClient = MockClient((request) async {
      final path = request.url.path;
      if (path.endsWith('/health')) return _jsonOk('{"status":"ok"}');
      if (path.endsWith('/ready')) {
        return _jsonOk(
          '{"status":"ready","checks":{"database":{"ok":true},"chroma":{"ok":true,"doc_count":1403}}}',
        );
      }
      if (path.endsWith('/tips/random')) {
        return _jsonOk('{"id":1,"category":"common","title":"팁","body":"본문 내용입니다.","is_active":true}');
      }
      if (path.endsWith('/sessions')) return _jsonOk('{"items":[]}');
      return _jsonOk('{}', 404);
    });

    final api = RecycleApiClient(client: mockClient, baseUrl: 'http://localhost:8000/api/v1');
    await tester.pumpWidget(
      RecycleAllApp(
        apiClient: api,
        initialGuestMode: true,
        photoPicker: (source) async {
          selectedSource = source;
          return PickedPhotoData(bytes: samplePng, name: 'camera_shot.png');
        },
      ),
    );
    await tester.pumpAndSettle();

    // 중앙 FAB 눌러 채팅 화면 진입
    await tester.tap(find.byTooltip('분리배출 AI 대화 시작'));
    await tester.pumpAndSettle();

    await tester.tap(find.byTooltip('사진 첨부'));
    await tester.pumpAndSettle();

    expect(find.text('카메라로 바로 찍기'), findsOneWidget);
    expect(find.text('갤러리에서 선택'), findsOneWidget);
    expect(find.text('내 파일에서 선택'), findsOneWidget);

    await tester.tap(find.text('카메라로 바로 찍기'));
    await tester.pumpAndSettle();

    expect(selectedSource, PhotoSourceOption.camera);
    expect(find.text('사진만 보내기'), findsOneWidget);
  });

  testWidgets('Auth sheet supports email login and Kakao OAuth login with region sync', (tester) async {
    String? lastAuthHeader;
    String? openedKakaoUrl;

    final mockClient = MockClient((request) async {
      final path = request.url.path;
      if (request.headers['Authorization'] != null) {
        lastAuthHeader = request.headers['Authorization'];
      }
      if (path.endsWith('/health')) return _jsonOk('{"status":"ok"}');
      if (path.endsWith('/ready')) {
        return _jsonOk(
          '{"status":"ready","checks":{"database":{"ok":true},"chroma":{"ok":true,"doc_count":1403}}}',
        );
      }
      if (path.endsWith('/tips/random')) {
        return _jsonOk('{"id":1,"category":"common","title":"팁","body":"본문 내용입니다.","is_active":true}');
      }
      if (path.endsWith('/sessions')) return _jsonOk('{"items":[]}');
      if (path.endsWith('/me/spaces')) return _jsonOk('{"total":0,"items":[]}');
      if (path.endsWith('/me/managed-spaces')) return _jsonOk('{"total":0,"items":[]}');
      if (path.endsWith('/me/settings')) return _jsonOk('{"default_language":"auto"}');
      if (path.endsWith('/auth/login')) {
        return _jsonOk(
          '{"access_token":"jwt-email-token","token_type":"bearer","user":{"id":1,"provider":"local","email":"user@test.com","nickname":"재현","province":"서울특별시","district":"서초구","neighborhood":"서초동","custom_space_name":"우리집","custom_rules":["수요일 배출"]}}',
        );
      }
      if (path.endsWith('/auth/sessions/claim')) {
        return _jsonOk('{"claimed_count":1}');
      }
      if (path.endsWith('/auth/kakao/start')) {
        return _jsonOk(
          '{"state":"kakao-state-1","authorize_url":"https://kauth.kakao.com/oauth/authorize?client_id=abc","redirect_uri":"http://localhost:8000/api/v1/auth/kakao/callback"}',
        );
      }
      if (path.endsWith('/auth/kakao/status/kakao-state-1')) {
        return _jsonOk(
          '{"state":"kakao-state-1","status":"completed","access_token":"jwt-kakao-token","token_type":"bearer","user":{"id":2,"provider":"kakao","kakao_linked":true,"has_password":false,"nickname":"카카오유저","province":"서울특별시","district":"강남구","neighborhood":"역삼동","custom_rules":[]}}',
        );
      }
      if (path.endsWith('/auth/kakao/link/start')) {
        return _jsonOk(
          '{"state":"kakao-link-state","authorize_url":"https://kauth.kakao.com/oauth/authorize?client_id=abc","redirect_uri":"http://localhost:8000/api/v1/auth/kakao/callback"}',
        );
      }
      if (path.endsWith('/auth/kakao/status/kakao-link-state')) {
        return _jsonOk(
          '{"state":"kakao-link-state","status":"completed","access_token":"jwt-email-linked","token_type":"bearer","user":{"id":1,"provider":"local","kakao_linked":true,"has_password":true,"email":"user@test.com","nickname":"재현","province":"서울특별시","district":"서초구","neighborhood":"서초동","custom_space_name":"우리집","custom_rules":["수요일 배출"]}}',
        );
      }
      if (path.endsWith('/auth/kakao/link') && request.method == 'DELETE') {
        return _jsonOk(
          '{"id":1,"provider":"local","kakao_linked":false,"has_password":true,"email":"user@test.com","nickname":"재현","province":"서울특별시","district":"서초구","neighborhood":"서초동","custom_space_name":"우리집","custom_rules":["수요일 배출"]}',
        );
      }
      if (path.endsWith('/schedule')) {
        return _jsonOk(
          '{"region":"서울특별시 서초구","date_label":"12월 15일(화)","any_known":true,"needs_neighborhood":false,"categories":[],"non_collection_days":[],"departments":[],"source":"생활쓰레기배출정보"}',
        );
      }
      return _jsonOk('{}', 404);
    });

    final api = RecycleApiClient(client: mockClient, baseUrl: 'http://localhost:8000/api/v1');
    final authCtrl = AuthController(
      apiClient: api,
      enablePersistence: false,
      urlOpener: (uri) async {
        openedKakaoUrl = uri.toString();
        return true;
      },
    );

    await tester.pumpWidget(RecycleAllApp(apiClient: api, authController: authCtrl));
    await tester.pumpAndSettle();

    // 첫 진입 화면(WelcomeGatePage): 카카오 / 이메일 / 게스트 선택
    expect(find.text('카카오로 시작하기'), findsOneWidget);
    expect(find.text('이메일로 로그인 / 회원가입'), findsOneWidget);
    expect(find.text('게스트로 사용하기'), findsOneWidget);

    await tester.tap(find.text('게스트로 사용하기'));
    await tester.pumpAndSettle();

    // 환경설정 탭에서 계정 관리 시트 열기
    await tester.tap(find.text('환경설정'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('게스트 모드'));
    await tester.pumpAndSettle();

    expect(find.text('카카오 로그인'), findsOneWidget);
    expect(find.text('이메일로 로그인'), findsOneWidget);

    await tester.enterText(find.widgetWithText(TextField, '이메일'), 'user@test.com');
    await tester.enterText(find.widgetWithText(TextField, '비밀번호'), 'pass1234');
    await tester.tap(find.text('이메일로 로그인'));
    await tester.pumpAndSettle();

    expect(find.text('재현'), findsOneWidget);
    expect(find.text('서초동'), findsWidgets);
    expect(lastAuthHeader, 'Bearer jwt-email-token');

    await tester.tap(find.text('재현'));
    await tester.pumpAndSettle();

    // 이메일 계정에 카카오 계정 연동하기 -> 연동 해제 확인
    expect(find.text('카카오 계정 연동하기'), findsOneWidget);
    await tester.tap(find.text('카카오 계정 연동하기'));
    await tester.pumpAndSettle(const Duration(seconds: 2));
    expect(find.text('카카오 연동 해제'), findsOneWidget);

    await tester.tap(find.text('카카오 연동 해제'));
    await tester.pumpAndSettle();
    expect(find.text('카카오 계정 연동하기'), findsOneWidget);

    await tester.tap(find.text('로그아웃'));
    await tester.pumpAndSettle();

    // 로그아웃 시 첫 진입 화면으로 복귀 후, 첫 화면에서 바로 카카오 로그인 가능
    expect(find.text('카카오로 시작하기'), findsOneWidget);
    await tester.tap(find.text('카카오로 시작하기'));
    await tester.pumpAndSettle(const Duration(seconds: 2));

    expect(openedKakaoUrl, contains('kauth.kakao.com/oauth/authorize'));
    await tester.tap(find.text('환경설정'));
    await tester.pumpAndSettle();
    expect(find.text('카카오유저'), findsOneWidget);
  });
}
