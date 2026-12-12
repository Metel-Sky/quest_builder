import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:quest_builder_v2/domain/domain.dart';

void main() {
  test('QuestDocument roundtrip matches schema example shape', () {
    final doc = QuestDocument(
      id: '01_animator',
      title: '01 animator',
      contentId: 'cherieAnimator_01',
      ownerId: 'cherie',
      start: const StartBlock(
        owner: 'Cherie',
        placeId: 'city.mall.gift.office',
        parameters: 'сила ≥150, масаж ≥ 50',
      ),
      steps: [
        const QuestStep(
          key: 'step_01',
          index: '01',
          tapLabel: 'Спитати про роботу',
          dialog: '— Добрий день.',
          bodyButtons: ['Спитати про роботу', 'Піти'],
          media: [MediaRef(kind: 'video', path: 'media/tc_1.webm')],
        ),
        const QuestStep(
          key: 'step_04',
          index: '04',
          tapLabel: 'Погодитись',
          dialog: 'Чудово!',
          bodyButtons: ['Піти'],
          end: StepRewards(
            minutes: 30,
            teleport: 'up',
            flags: {'hiredGiftStore': true},
          ),
        ),
      ],
    );

    final report = validateQuest(doc);
    expect(report.hasErrors, isFalse);

    final encoded = jsonEncode(doc.toJson());
    final decoded = QuestDocument.fromJson(
      jsonDecode(encoded) as Map<String, dynamic>,
    );
    expect(decoded.id, doc.id);
    expect(decoded.steps[0].tapLabel, 'Спитати про роботу');
    expect(decoded.steps[1].end?.minutes, 30);
    expect(decoded.steps[1].end?.teleport, 'up');
    expect(decoded.schemaVersion, kQuestSchemaVersion);
  });

  test('validate flags dirty id and absolute media', () {
    final doc = QuestDocument(
      id: 'span style= color rgb(1,2,3); bad',
      title: 'x',
      contentId: 'ok_01',
      ownerId: 'cherie',
      start: const StartBlock(owner: 'Cherie'),
      steps: const [
        QuestStep(
          key: 'step_01',
          index: '01',
          tapLabel: 'Кнопка',
          media: [
            MediaRef(kind: 'video', path: r'C:\Users\djkif\a.webm'),
          ],
        ),
      ],
    );
    final report = validateQuest(doc);
    expect(report.hasErrors, isTrue);
    expect(report.errors.any((e) => e.code == 'dirty_id'), isTrue);
    expect(report.errors.any((e) => e.code == 'absolute_media'), isTrue);
  });

  test('renumber-safe: tapLabel survives copy with new index', () {
    const step = QuestStep(
      key: 'step_01',
      index: '01',
      tapLabel: 'Працювати аніматором',
      bodyButtons: ['Закінчити зміну'],
    );
    final renumbered = QuestStep(
      key: 'step_02',
      index: '02',
      tapLabel: step.tapLabel,
      dialog: step.dialog,
      bodyButtons: step.bodyButtons,
      media: step.media,
      end: step.end,
    );
    expect(renumbered.tapLabel, 'Працювати аніматором');
    expect(renumbered.bodyButtons, ['Закінчити зміну']);
  });
}
