# Quest Builder v2

Офлайн-редактор квестових дерев (Mac / Windows / планшети). Game-agnostic; перший референс — Have it all.

- Дизайн: [`docs/GDD.md`](docs/GDD.md)
- Приклад схеми v2: [`docs/schema_v2_example.json`](docs/schema_v2_example.json)
- Старий Python QB: `/Users/haron/development/quest_builder` (не цей репо)

## Стек

Dart / Flutter. Domain без UI; Storage/Export — адаптери.

## Запуск

```bash
cd /Users/haron/development/quest_builder_v2
flutter run -d macos
```

## Тести

```bash
flutter test
```

## Статус

Фаза 0–2: GDD + domain + storage/legacy + **MVP UI** (дерево, форми, Save).  
Наступне: export + media preview.
