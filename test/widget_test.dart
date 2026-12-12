import 'package:flutter_test/flutter_test.dart';
import 'package:quest_builder_v2/app/builder_session.dart';
import 'package:quest_builder_v2/main.dart';

void main() {
  testWidgets('home shows v1-style chrome', (tester) async {
    await tester.pumpWidget(QuestBuilderApp(session: BuilderSession()));
    expect(find.text('Quest Builder v2'), findsWidgets);
    expect(find.text('Open Project'), findsWidgets);
    expect(find.text('File'), findsOneWidget);
  });
}
