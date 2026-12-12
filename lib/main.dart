import 'package:flutter/material.dart';
import 'package:media_kit/media_kit.dart';

import 'app/builder_session.dart';
import 'features/shell/workspace_page.dart';
import 'theme/qb_colors.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  MediaKit.ensureInitialized();
  runApp(QuestBuilderApp(session: BuilderSession()));
}

class QuestBuilderApp extends StatelessWidget {
  const QuestBuilderApp({super.key, required this.session});

  final BuilderSession session;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Quest Builder v2',
      debugShowCheckedModeBanner: false,
      theme: qbTheme(),
      home: WorkspacePage(session: session),
    );
  }
}
