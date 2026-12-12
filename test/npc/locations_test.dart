import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:quest_builder_v2/npc/locations.dart';

void main() {
  test('parses nested locations with path breadcrumbs', () {
    final catalog = catalogFromRaw({
      'Багатий район': {
        'id': 'rich.center',
        'Дім Cherie': {
          'id': 'rich.cherie',
          'Спальня': 'rich.cherie.bedroom',
          'Кухня': 'rich.cherie.kitchen',
        },
      },
      'Коледж': {
        'Хол': 'college.hall',
      },
    });

    expect(catalog.roots.map((n) => n.label), ['Багатий район', 'Коледж']);
    final rich = catalog.roots.first;
    expect(rich.id, 'rich.center');
    expect(rich.children, hasLength(1));
    final house = rich.children.first;
    expect(house.label, 'Дім Cherie');
    expect(house.id, 'rich.cherie');
    expect(house.path, 'Багатий район / Дім Cherie');
    expect(
      house.children.map((c) => c.label).toList(),
      ['Спальня', 'Кухня'],
    );
    expect(
      catalog.labelFor('rich.cherie.bedroom'),
      'Багатий район / Дім Cherie / Спальня',
    );
  });

  test('filter keeps ancestor chain', () {
    final roots = parseLocations({
      'Місто': {
        'ТРЦ': {
          'Магазин подарунків': {
            'Офіс Cherie': 'city.mall.gift.office',
          },
        },
      },
    });
    final filtered = filterLocationNodes(roots, 'офіс');
    expect(filtered, hasLength(1));
    expect(filtered.first.label, 'Місто');
    expect(filtered.first.children.first.label, 'ТРЦ');
  });

  test('loads Desktop locations.json if present', () async {
    final root = Directory(
      '${Platform.environment['HOME']}/Desktop/Have_it_all Quests',
    );
    if (!root.existsSync()) return;
    final catalog = await loadLocationCatalog(root);
    expect(catalog.roots, isNotEmpty);
    expect(
      catalog.roots.map((n) => n.label),
      containsAll(['Вулиця Шевченка', 'Коледж', 'Багатий район']),
    );
    expect(catalog.byId.containsKey('rich.cherie.bedroom'), isTrue);
  });
}
