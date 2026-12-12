import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:quest_builder_v2/app/builder_session.dart';
import 'package:quest_builder_v2/domain/domain.dart';
import 'package:quest_builder_v2/storage/storage.dart';

void main() {
  test('session opens fixture, edits, saves to temp package', () async {
    final session = BuilderSession();
    final root = Directory('test/fixtures/sample_project');
    await session.openProject(root.path);

    expect(session.npcs, isNotEmpty);
    final npc = session.npcs.first;
    final pack = session.questsFor(npc).firstWhere((q) => q.id == '01_animator');

    await session.selectQuest(npc, pack);
    expect(session.document?.contentId, 'cherieAnimator_01');
    expect(session.pane, EditorPane.start);

    session.selectStep(0);
    expect(session.pane, EditorPane.step);
    session.updateStep(
      0,
      session.document!.steps[0].copyWith(tapLabel: 'кабінет'),
    );
    expect(session.dirty, isTrue);
    expect(session.document!.steps[0].tapLabel, 'кабінет');

    final tmp = await Directory.systemTemp.createTemp('qb_session_');
    addTearDown(() => tmp.delete(recursive: true));
    final dest = Directory('${tmp.path}/01_animator')..createSync();
    final questFile = File('${dest.path}/quest.json');
    await File(pack.questFile.path).copy(questFile.path);

    final tempPack = QuestPackageRef(
      id: '01_animator',
      directory: dest,
      questFile: questFile,
    );
    const storage = LocalFolderStorage();
    await storage.saveQuest(tempPack, session.document!);
    final reloaded = await storage.loadQuest(tempPack, ownerHint: 'Cherie');
    expect(reloaded.steps[0].tapLabel, 'кабінет');
    expect(reloaded.schemaVersion, kQuestSchemaVersion);
    expect(File('${questFile.path}.bak').existsSync(), isTrue);
  });
}
