import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:quest_builder_v2/npc/npc_card.dart';

void main() {
  test('numbered items keep space after dot', () {
    expect(formatNumberedItems(['Iphone', 'Ключі від будинку']),
        '1. Iphone\n2. Ключі від будинку');
    expect(parseNumberedItems('1.Iphone\n2. Ключі'), ['Iphone', 'Ключі']);
    expect(stripItemNumber('1. name'), 'name');
    expect(stripItemNumber('▸ 1. Iphone'), 'Iphone');
    expect(stripItemNumber('> Ключі'), 'Ключі');
    expect(formatNumberedItems(['▸ Iphone', '‹ Ключі']),
        '1. Iphone\n2. Ключі');
  });

  test('Cherie card flattens phone/keys into items list', () async {
    final f = File(
      '${Platform.environment['HOME']}/Desktop/Have_it_all Quests/10_cherri_home/Cherie/npc.json',
    );
    if (!f.existsSync()) return;
    final raw = jsonDecode(await f.readAsString()) as Map<String, dynamic>;
    final card = parseNpcCard(npcJson: raw, ownerFallback: 'Cherie');
    expect(
      card.items.any((e) => e.toLowerCase().contains('iphone')),
      isTrue,
    );
    expect(
      card.items.any((e) => e.toLowerCase().contains('ключ')),
      isTrue,
    );
    expect(formatNumberedItems(card.items), contains('1. '));
  });
}
