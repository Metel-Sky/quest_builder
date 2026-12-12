import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:quest_builder_v2/domain/domain.dart';
import 'package:quest_builder_v2/legacy/legacy.dart';
import 'package:quest_builder_v2/storage/storage.dart';

void main() {
  final sample = Directory('test/fixtures/sample_project');
  const storage = LocalFolderStorage();

  test('openProject + listNpcs + listQuests', () async {
    final project = await storage.openProject(sample.path);
    expect(project.version, 1);

    final npcs = await storage.listNpcs(project);
    expect(npcs, isNotEmpty);
    expect(npcs.first.npcName, 'Cherie');

    final quests = await storage.listQuests(npcs.first);
    expect(quests.map((q) => q.id), containsAll(['01_animator', '99_v2_sample']));
  });

  test('loadQuest imports legacy and loads v2', () async {
    final project = await storage.openProject(sample.path);
    final npc = (await storage.listNpcs(project)).first;
    final quests = await storage.listQuests(npc);
    final legacy = quests.firstWhere((q) => q.id == '01_animator');
    final v2 = quests.firstWhere((q) => q.id == '99_v2_sample');

    final imported = await storage.loadQuest(legacy, ownerHint: 'Cherie');
    expect(imported.contentId, 'cherieAnimator_01');
    expect(imported.steps.length, 2);

    final native = await storage.loadQuest(v2);
    expect(native.id, '99_v2_sample');
    expect(native.steps.single.tapLabel, 'Hi');
  });

  test('saveQuest writes v2 atomically and keeps .bak for legacy', () async {
    final tmp = await Directory.systemTemp.createTemp('qb_v2_save_');
    addTearDown(() => tmp.delete(recursive: true));

    final questDir = Directory('${tmp.path}/01_animator')..createSync();
    final legacySrc = File('test/fixtures/legacy_animator_min.json');
    final questFile = File('${questDir.path}/quest.json');
    await legacySrc.copy(questFile.path);

    final package = QuestPackageRef(
      id: '01_animator',
      directory: questDir,
      questFile: questFile,
    );
    final doc = await storage.loadQuest(package, ownerHint: 'Cherie');
    await storage.saveQuest(package, doc);

    expect(File('${questFile.path}.bak').existsSync(), isTrue);
    final saved =
        jsonDecode(await questFile.readAsString()) as Map<String, dynamic>;
    expect(isV2QuestMap(saved), isTrue);
    expect(isLegacyQuestMap(saved), isFalse);
    expect(saved['schemaVersion'], kQuestSchemaVersion);
    expect(saved['contentId'], 'cherieAnimator_01');
  });
}
