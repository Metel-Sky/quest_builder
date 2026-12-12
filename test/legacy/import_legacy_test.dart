import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:quest_builder_v2/domain/domain.dart';
import 'package:quest_builder_v2/legacy/legacy.dart';

void main() {
  final fixtures = Directory('test/fixtures');

  test('imports minimal animator legacy fixture', () {
    final file = File('${fixtures.path}/legacy_animator_min.json');
    final map = jsonDecode(file.readAsStringSync()) as Map<String, dynamic>;
    expect(isLegacyQuestMap(map), isTrue);

    final doc = importLegacyQuestJson(
      map,
      folderId: '01_animator',
      ownerHint: 'Cherie',
    );

    expect(doc.schemaVersion, kQuestSchemaVersion);
    expect(doc.id, '01_animator');
    expect(doc.contentId, 'cherieAnimator_01');
    expect(doc.ownerId, 'cherie');
    expect(doc.start.owner.toLowerCase(), 'cherie');
    expect(doc.start.placeId, 'city.mall.gift.office');
    expect(doc.start.parameters, contains('сила'));
    expect(doc.start.when.weekends, isTrue);
    expect(doc.start.when.from, '11:00');
    expect(doc.start.when.to, '15:59'); // 16:00 → previous minute

    expect(doc.steps.length, 2);
    expect(doc.steps[0].key, 'step_01');
    expect(doc.steps[0].tapLabel, 'на кабінет чері');
    expect(doc.steps[0].bodyButtons, ['Спитати про роботу', 'Піти']);
    expect(doc.steps[0].media.first.path, 'media/tc_1.webm');
    expect(doc.steps[0].end, isNull);

    expect(doc.steps[1].key, 'step_04');
    expect(doc.steps[1].tapLabel, 'Погодитись');
    expect(doc.steps[1].end?.minutes, 30);
    expect(doc.steps[1].end?.teleport, 'up');
    expect(doc.steps[1].end?.flags['hiredGiftStore'], isTrue);
    expect(doc.steps[1].end?.alex['energy'], -10);

    final report = validateQuest(doc);
    expect(report.hasErrors, isFalse);
  });

  test('imports real Cherie masseur legacy quest', () {
    final file = File('${fixtures.path}/cherie_02_masseur_legacy.json');
    if (!file.existsSync()) {
      // Optional heavy fixture — skip if missing.
      return;
    }
    final map = jsonDecode(file.readAsStringSync()) as Map<String, dynamic>;
    final doc = importLegacyQuestJson(
      map,
      folderId: '02_masazhyst',
      ownerHint: 'Cherie',
    );
    expect(doc.ownerId, 'cherie');
    expect(doc.steps, isNotEmpty);
    expect(doc.steps.any((s) => s.tapLabel.trim().isNotEmpty), isTrue);
    expect(
      doc.steps.last.end?.flags.containsKey('cheriePersMassager') == true ||
          doc.steps.any((s) => s.end != null),
      isTrue,
      reason: 'expected at least one end/rewards block',
    );
    // Dirty HTML ids must not appear.
    expect(looksLikeDirtyId(doc.id), isFalse);
  });
}
