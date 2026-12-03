"""Rebuild the partial dean-house quest from the Notion page."""

from __future__ import annotations

import html
import json
from pathlib import Path

from quest_builder.colors import FG
from quest_builder.markup import code, colored, paragraph
from quest_builder.models import Block, Document

ROOT = Path("/Users/haron/Desktop/будинки/06 Дім декана/02 lisa")
QUESTS = ROOT / "!quests" / "2"
POOL = ROOT / "pool"
OUT = Path(__file__).with_name("vidpratsyuvannya-dekan.quest.json")


def line(name: str, label: str, rest: str = "") -> Block:
    body = colored(name, "- ") + colored(name, html.escape(label), bold=True)
    if rest:
        piece = rest if "<" in rest else html.escape(rest)
        body += colored(name, " " + piece)
    return Block(type="text", markdown=paragraph(body))


def plain(label: str, rest: str = "") -> Block:
    tail = (" " + rest) if rest else ""
    return Block(type="text", markdown=paragraph(f"- <b>{html.escape(label)}</b>{tail}"))


def say(text: str) -> Block:
    return Block(type="text", markdown=paragraph(colored("green", html.escape(text))))


def note(text: str) -> Block:
    return Block(type="text", markdown=paragraph(html.escape(text)))


def video(path: Path, width: int) -> Block:
    return Block(type="video", path=str(path), caption="Media", media_width=width)


def step(title: str, *children: Block) -> Block:
    return Block(type="dropdown", title=title, open=True, color=FG["orange"], children=list(children))


def stats() -> Block:
    rows = []
    for label, amount in (("Хтивість", "+2"), ("Відносини", "+10"), ("Поведінка", "+5"), ("Збудження", "+1")):
        rows.append(
            paragraph(
                colored("pink", "- ")
                + colored("pink", html.escape(label), bold=True)
                + colored("pink", f"  {amount}  (за крок)")
            )
        )
    return Block(type="text", markdown="".join(rows))


def ending(save: str) -> list[Block]:
    return [
        Block(type="heading", level=3, text="Кінець кроку", color=FG["red"]),
        plain("Час:", code("+60 хв") + " (подія)"),
        stats(),
        plain("Телепорт:", code("багатий район")),
        plain("Сейв:", code(save)),
    ]


document = Document(
    title="Відпрацювання в будинку декана",
    blocks=[
        step(
            "Старт квесту",
            note("Івент, спрацьовує на кожних вихідних. Один раз на добу з десятої до шістнадцятої."),
            line("yellow", "Де:", code("багатий район")),
            line("purple", "Кого клікаємо:", code("<Будинок декана>") + " (Відкривається фон будинку на все вікно.)"),
            line("blue", "Кнопка", code("Дзвонити у двері")),
            line("green", "Dialog (uk):"),
            say("«Це будинок ректора. Тут живе Армін зі своєю дружиною Лізою, по сумісництву завуч нашого коледжу і донькою, котра теж вчиться в цьому коледжі.»"),
            Block(type="text", markdown=paragraph("Передумова " + code("visits == 0"))),
        ),
        step(
            "Step 1 — <прибирання басейну>",
            line("yellow", "Place:", code("будинок декана")),
            line("blue", "Start trigger:", "клік по " + code("<будинку декана>")),
            line("yellow", "Entry conditions:", code("step == 0")),
            say("день;"),
            note("вихідні."),
            line("yellow", "час;", "з 10 до 16."),
            line("red", "прапорці:", "знайомство з Деном = true."),
            Block(type="heading", level=3, text="tap на «Дзвонити в двері.»", color=FG["blue"]),
            video(QUESTS / "open_door.webm", 360),
            line("green", "Dialog (uk):"),
            say("- О, привіт, Алекс. Відкрила двері заучка."),
            say("- Сьогодні треба зайнятися басейном. Офіційно видала жінка."),
            say("- Я зрозумів, Єлизавета Андріївна. Жодних проблем."),
            say("- Я зайшов всередину і зразу пішов на задній двір."),
            line("blue", "Кнопки:", "Відпрацьовувати"),
            Block(type="heading", level=3, text="tap на «Відпрацьовувати»", color=FG["blue"]),
            video(POOL / "clean_pool.webm", 640),
            line("green", "Dialog (uk):"),
            say("Я взяв сачок і став чистити басейн ректора."),
            say("А от нічого робити, насвистував мелодію і розмірковував, як я відмщу гні директору."),
            say("І у мене дружииина, дві дооочки. Учииись, Бондаренко. Передразнював я його мисленно."),
            say("Хорошо було б зробити так щоб я ним командував, а не він мною."),
            say("Я стояв і думав, як же його змусити грати по моїм правилам."),
            line("yellow", "Якщо", "відносини з ліза ≥300 & Сила ≥250."),
            video(POOL / "clean_pool_new.webm", 640),
            line("blue", "Кнопки:", "Піти"),
            *ending("visits +1"),
        ),
        step(
            "Step 2 — <прибирання басейну>",
            Block(type="text", markdown=paragraph("Передумова " + code("visits == 1"))),
            Block(type="heading", level=3, text="tap на «Дзвонити в двері.»", color=FG["blue"]),
            video(QUESTS / "open_door_valik_1.webm", 420),
            line("green", "Dialog (uk):"),
            say("-О, привіт, Алекс, — посміхнулася мені жінка, відкриваючи двері."),
            say("-Сьогодні я хочу дати тобі іншу роботу. Підем, підем!"),
            say("- Добрый день, Єлизавета Андріївна. Добре. - І я послідував за завучкою в будинок."),
            line("blue", "Кнопки:", "Відпрацьовувати"),
            Block(type="heading", level=3, text="tap на «Відпрацьовувати»", color=FG["blue"]),
            video(QUESTS / "open_door_valik_2.webm", 420),
            line("green", "Dialog (uk):"),
            say("-Ось кімната. Моя старша донька одружена, і вони зараз знімають квартиру."),
            say("-Ми подумали, що це не дуже зручно, і вирішили підготувати кімнату до їх переїзду."),
            say("Тобі треба перефарбувати тут всі стіни."),
            say("- Я все зрозумів  -прийняв я валик з рук Лізи, відкрив банку фарби і почав наводити красу у кімнаті."),
            line("blue", "Кнопки:", "Піти"),
            *ending("visits ++1"),
        ),
        step(
            "Step 3 — <прибирання басейну>",
            Block(type="text", markdown=paragraph("Передумова " + code("visits == 2"))),
            Block(type="heading", level=3, text="tap на «Дзвонити в двері.»", color=FG["blue"]),
            line("purple", "Media:"),
        ),
    ],
)

OUT.write_text(json.dumps(document.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
print(OUT)
