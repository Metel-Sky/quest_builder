# Quest Builder (Конструктор квестів)

Редактор квестів: блоки, медіа, умови та збірка готової папки для гри.

## Можливості

- Візуальний редактор кроків / дій / діалогів / кнопок
- Перетягування блоків і медіа з каталогів
- Умови, змінні, стати, час, телепорт
- Прев’ю відео (перший кадр) і відтворення в редакторі
- Збірка квесту: `quest.html`, `quest.md`, `quest.json`, `quest.game.json`, `media/`
- Збереження в локальну папку та (опційно) на Google Диск
- Portable-збірка для Windows

## Запуск

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # Windows
.venv/Scripts/python run.py
```

Або portable: `dist/portable/QuestBuilder/QuestBuilder.bat`.

## Ліцензія

Див. [`LICENSE`](LICENSE) — перегляд і особисте використання дозволені; комерція / продаж лише за угодою з автором.
