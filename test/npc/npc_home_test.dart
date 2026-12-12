import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:quest_builder_v2/npc/npc_home.dart';
import 'package:quest_builder_v2/storage/storage.dart';

void main() {
  test('loads Cherie home with 4 sections from Desktop if present', () async {
    final homeDir = Directory(
      '${Platform.environment['HOME']}/Desktop/Have_it_all Quests/10_cherri_home/Cherie',
    );
    if (!homeDir.existsSync()) {
      return;
    }
    final npc = NpcHomeRef(
      houseId: '10_cherri_home',
      npcName: 'Cherie',
      directory: homeDir,
    );
    final doc = await loadNpcHome(
      npc,
      projectRoot: homeDir.parent.parent,
    );
    expect(doc.title.toLowerCase(), contains('cherie'));
    expect(doc.card.displayName.toLowerCase(), contains('cherie'));
    expect(doc.card.avatarPath, isNotEmpty);
    expect(doc.card.spritePath, isNotEmpty);
    expect(doc.card.bio, isNotEmpty);
    expect(doc.card.items, isNotEmpty);
    expect(doc.locations, isNotEmpty);
    expect(doc.quests, isNotEmpty);
    // events may be empty note
    expect(doc.eventsNote.isNotEmpty || doc.events.isNotEmpty, isTrue);
  });
}
