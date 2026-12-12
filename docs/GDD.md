# Quest Builder v2 — GDD / Product Design

Офлайн-редактор квестових дерев для **будь-якої гри**, не лише Have it all.  
Клієнт: **Mac / Windows / планшети**. Сервер — опція **в майбутньому**, не в v1.

Перший споживач / референс-проєкт: дерево квестів Have it all. Схема й UI лишаються **game-agnostic**.

Стек: **Dart / Flutter**. Старий Python Quest Builder (`quest_builder`) — read-only / мігратор, поки не закриємо паритет.

---

## 1. Мета

Дати авторам інструмент, який:

1. Швидко відкриває й зберігає квести без псування кнопок / slug / path.
2. Тримає **одну structured модель** (не HTML-як-дані).
3. Експортує артефакти під конкретну гру (`quest.game.json`, md/html за потреби) через адаптер export.
4. Має модулі з чіткими API: лагодиш Export — не сиплеться Editor.

Не-мета v1: Notion-клоун, хмарний колаб, портабельний Windows runtime у `site-packages`.

---

## 2. Користувачі й сценарії

| Хто | Що робить |
|-----|-----------|
| Автор квестів | Відкриває папку проєкту → NPC → квест → править кроки/кнопки/нагороди → Save |
| Автор NPC | Картка, розклад, індекс квестів/івентів |
| Тех / агент | Legacy import, validate, export; тести на фікстурах |

**Happy path v1 (референс Have it all):** відкрити проєкт квестів → Cherie → `01_animator` → змінити діалог і чайові → save → reload → текст і кнопки ті самі.

---

## 3. Платформи

| Платформа | v1 | Пізніше |
|-----------|----|---------|
| macOS desktop | так | — |
| Windows desktop | так | — |
| iPad / Android tablet | layout-ready | touch polish |
| Server / sync API | ні | Storage-адаптер `RemoteApiStorage` |

---

## 4. Архітектура шарів

```
App shell (Flutter UI)
  → Features (project tree, quest editor, npc card, media, export UI)
  → Use-cases (saveQuest, loadProject, exportQuest, importLegacy)
    → Domain (Quest, Step, Action, NpcHome, Flag…)
    → Adapters: LocalFolderStorage | (future RemoteApiStorage)
                 MediaService | ExportService (per-game optional)
```

**Правила:**

- UI не пише файли й не парсить HTML заради when/stats.
- Domain не знає про Flutter-віджети й не хардкодить одну гру.
- Export — односторонній: Model → файли (профіль гри може підміняти формат).
- Майбутній сервер = ті самі use-cases за HTTP; клієнт лишається тоншим.

Мова: **~100% Dart**. Опційно зовнішній **ffmpeg** для thumbs. JSON Schema для контракту даних.

---

## 5. Модель даних (схема v2)

### 5.1 Проєкт на диску (папка = проєкт)

```
<QuestProject>/
  quest.project.json
  docs/locations.json          ← опційно, залежить від гри
  10_some_home/
    SomeNpc/
      npc.json
      schedule.json
      quests.json
      events.json
      media/
      quests/
        01_slug/
          quest.json      ← v2 structured (або legacy → import)
          media/
```

### 5.2 QuestDocument (логічна модель)

| Поле | Опис |
|------|------|
| `schemaVersion` | `2` |
| `id` | plain slug папки, напр. `01_animator` |
| `title` | видима назва (стиль лише в UI; у JSON — plain або окремий `titleRich`) |
| `contentId` | game id, напр. `cherieAnimator_01` |
| `ownerId` | `cherie` |
| `start` | StartBlock |
| `steps` | `List<QuestStep>` |
| `meta` | stub flags, notes |

**StartBlock:** owner, contentId, placeId?, prerequisites, parameters, variables, when (days/time), extraInfo.

**QuestStep:** index (`01`, `01.01`), tapLabel (священний), dialog, bodyButtons[], media[], end? (rewards).

**StepEnd / Rewards:** minutes, teleport (`up` \| roomId), alex/owner stats, money, flags, moneyBanner?.

**When:** `days[]` або `weekdays`/`weekends`; `from`/`to` як `HH:mm`.

**Інваріанти:**

1. id / path / caption — без HTML.
2. Title кнопки не замінювати на «Кнопка» при renumber/save.
3. tapLabel і bodyButtons — незалежні списки.
4. Лише відносні `media/...`.
5. Quest ≠ Event (різні корені папок).
6. Atomic save; битий JSON не затирати порожнім документом.

Детальний JSON-приклад — `docs/schema_v2_example.json`.

---

## 6. Модулі (внутрішні «сервіси»)

| Модуль | API (приклади) | Тестується без UI |
|--------|----------------|-------------------|
| `domain` | моделі, `validateQuest`, `slugify` | так |
| `storage` | `loadProject`, `saveQuest`, `listNpcs` | так |
| `legacy` | `importLegacyQuestJson` | так |
| `export` | `exportGameJson`, `exportMarkdown` | так |
| `media` | `ensureThumb`, `resolveRelative` | так |
| `features/*` | екрани | widget/golden за потреби |

---

## 7. Фази поставки

| Фаза | Результат |
|------|-----------|
| **0** | GDD + схема + каркас репо (цей документ) |
| **1** | Domain + LocalStorage + legacy import + тести ✅ |
| **2** | MVP UI: дерево + редактор квесту (форми) + save ✅ |
| **3** | Export + media preview |
| **4** | NPC card + events |
| **5** | Windows + tablet polish; опційний remote storage |

---

## 8. UX (паритет із QB v1)

Layout **один в один** зі старим Quest Builder:

| Зона | Вміст |
|------|--------|
| Header | File / Open Project / Info |
| Ліва колонка | «дерево NPC» \| «Редактор блоків» + кнопка «Зібрати квест» |
| Центр | вкладка + canvas (зараз форми кроків; згодом блок-редактор) |
| Права колонка | **два** провідники вертикально |

**Єдина зміна vs v1:** верхній провідник (**Каталог 1**) завжди відкритий на `media/` поточного NPC (пін + ⌂). Нижній (**Каталог 2**) — вільний огляд проєкту.

- Save явний + debounced autosave.
- Помилки validate — смуга зверху, не тихий wipe.

---

## 9. Нефункційні вимоги

- Відкриття квесту < 1 s на SSD для типового розміру.
- Save atomic (`*.tmp` → replace).
- Працює офлайн.
- Немає обов’язкової мережі в v1.

---

## 10. Міграція зі старого QB

1. Detect `schemaVersion` відсутній / blocks[] HTML → legacy.
2. `importLegacy` → QuestDocument v2 (best-effort).
3. Save v2 поруч або overwrite з `.bak`.
4. Старий Python QB не змінюємо в цьому репо.

---

## 11. Відкриті рішення (зафіксувати під час фази 1–2)

- [ ] Точна семантика `teleport: up` у game.json vs room id.
- [ ] Чи тримаємо `quest.md`/`quest.html` обов’язковими в v1, чи лише `quest.json` + `quest.game.json`.
- [ ] Формат `titleRich` vs plain title only.
- [x] Ім’я продукту: **Quest Builder v2** (без прив’язки до однієї гри).

---

## 12. Успіх фази 0–1

- [x] Репо Flutter `quest_builder_v2`
- [x] Цей GDD
- [x] Domain типи + slug/validate тести
- [x] `QuestDocument` серіалізується в JSON v2 (unit tests)
- [x] LocalFolderStorage + legacy import
