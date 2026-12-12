import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:quest_builder_v2/npc/schedule_presence.dart';

void main() {
  test('days overlap Пн–Пт with Пт', () {
    expect(daysOverlap('Пн–Пт', 'Пт'), isTrue);
    expect(daysOverlap('Пн–Пт', 'Сб'), isFalse);
    expect(daysOverlap('Сб–Нд', 'Сб'), isTrue);
  });

  test('time ranges overlap including wrap', () {
    expect(timeRangesOverlap('10:00–18:59', '17:00–19:00'), isTrue);
    expect(timeRangesOverlap('10:00–12:00', '13:00–14:00'), isFalse);
    expect(timeRangesOverlap('23:00–06:59', '01:00–02:00'), isTrue);
    expect(timeRangesOverlap('23:00–06:59', '10:00–11:00'), isFalse);
  });

  test('builds index from Desktop Quests if present', () async {
    final root = Directory(
      '${Platform.environment['HOME']}/Desktop/Have_it_all Quests',
    );
    if (!root.existsSync()) return;
    final db = await SchedulePresenceDb.build(root);
    expect(db.entries, isNotEmpty);
    // Cherie office weekdays should be in index.
    expect(
      db.entries.any((e) => e.locationId == 'city.mall.gift.office'),
      isTrue,
    );
    // Cori visits Cherie's bedroom Sat afternoon → who-else for Cherie weekend.
    final who = db.whoElseFor(
      selfNpcId: 'cherie',
      locationId: 'rich.cherie.bedroom',
      days: 'Сб–Нд',
      time: '00:00–23:59',
    );
    expect(who, contains('Сori'));
  });
}
