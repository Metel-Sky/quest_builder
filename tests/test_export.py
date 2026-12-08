from __future__ import annotations

import base64
import json
from pathlib import Path
import tempfile
import unittest
from quest_builder.export_game import export_game_quest
from quest_builder.export_quest import (
    _dialog_text,
    assemble,
    quest_media_base,
    safe_folder_name,
)
from quest_builder.thumbs import exported_preview, resolve_media_path
from quest_builder.models import Block, Document, ListNode, reidentify
from quest_builder.ui.file_browser import _nested

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


class ExportTests(unittest.TestCase):
    def test_folder_name_strips_windows_junk(self) -> None:
        self.assertEqual(safe_folder_name("Квест: один"), "Квест один")
        self.assertEqual(safe_folder_name("CON"), "CON_")
        self.assertEqual(safe_folder_name("   "), "Квест")

    def test_assemble_copies_media_and_writes_page(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / "кадр.png"
            image.write_bytes(PNG)
            video = root / "door.webm"
            video.write_bytes(b"not a real video")
            parent = root / "out"
            parent.mkdir()
            document = Document(
                title="A <b>",
                blocks=[
                    Block(type="heading", level=1, text="Розділ"),
                    Block(type="text", markdown="Привіт **світ**"),
                    Block(
                        type="list",
                        ordered=False,
                        items=[ListNode("Батько", [ListNode("Дитина <x>")])],
                    ),
                    Block(
                        type="list",
                        ordered=True,
                        items=[ListNode("Перший\nдругий рядок")],
                    ),
                    Block(
                        type="dropdown",
                        title="Умови",
                        open=True,
                        children=[Block(type="text", markdown="Всередині")],
                    ),
                    Block(type="divider"),
                    Block(type="image", path=str(image), caption="Кадр"),
                    Block(type="video", path=str(video), caption="Двері"),
                    Block(type="video", path=str(root / "немає.webm")),
                ],
            )
            folder = assemble(document, parent)
            self.assertTrue((folder / "quest.md").is_file())
            self.assertTrue((folder / "page" / "quest.html").is_file())
            self.assertTrue((folder / "page" / "quest.json").is_file())
            self.assertTrue((folder / "page" / "quest.game.json").is_file())
            self.assertFalse((folder / "quest.html").exists())
            self.assertTrue((folder / "media" / "кадр.png").is_file())
            self.assertTrue((folder / "media" / "door.webm").is_file())
            self.assertFalse((folder / "media" / "previews").exists())
            html = (folder / "page" / "quest.html").read_text(encoding="utf-8")
            markdown = (folder / "quest.md").read_text(encoding="utf-8")
            self.assertIn('<video controls', html)
            self.assertIn('src="../media/door.webm"', html)
            self.assertIn("<img", html)
            self.assertIn("&lt;b&gt;", html)
            self.assertIn("&lt;x&gt;", html)
            self.assertIn("<summary>Умови</summary>", html)
            self.assertIn("# A <b>", markdown)
            self.assertIn("- Батько", markdown)
            self.assertIn("  - Дитина <x>", markdown)
            self.assertIn("1. Перший", markdown)
            self.assertIn("   другий рядок", markdown)
            self.assertIn("**Відео:** [door.webm](media/door.webm)", markdown)
            self.assertIn('class="quest-button">світ</span>', html)
            self.assertIn("Привіт **світ**", markdown)
            self.assertNotIn('quest-button">Відео', html)
            self.assertNotIn("перший кадр", markdown)
            saved = json.loads((folder / "page" / "quest.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["title"], "A <b>")
            self.assertEqual(Document.from_dict(saved).blocks[2].items[0].children[0].text, "Дитина <x>")

    def test_color_and_media_width_survive_export(self) -> None:
        from quest_builder.colors import FG

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / "кадр.png"
            image.write_bytes(PNG)
            parent = root / "out"
            parent.mkdir()
            colored = (
                f'<p><span style="color:{FG["green"]};">Діалог</span></p>'
            )
            document = Document(
                title="Кольори",
                blocks=[
                    Block(type="text", markdown=colored),
                    Block(type="heading", level=3, text="Кінець кроку", color=FG["red"]),
                    Block(type="image", path=str(image), media_width=240),
                ],
            )
            folder = assemble(document, parent)
            html_text = (folder / "page" / "quest.html").read_text(encoding="utf-8")
            markdown = (folder / "quest.md").read_text(encoding="utf-8")
            self.assertIn(FG["green"], html_text)
            self.assertIn(FG["red"], html_text)
            self.assertIn("width:240px", html_text)
            self.assertIn(FG["green"], markdown)
            self.assertNotIn("&lt;span", html_text)

    def test_launch_copies_photo_and_names_the_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / "кадр.png"
            image.write_bytes(PNG)
            parent = root / "out"
            parent.mkdir()
            document = Document(
                title="Запуск",
                blocks=[
                    Block(type="launch", path=str(image)),
                    Block(type="text", markdown=f"Дивись {image}"),
                ],
            )
            folder = assemble(document, parent)
            html_text = (folder / "page" / "quest.html").read_text(encoding="utf-8")
            markdown = (folder / "quest.md").read_text(encoding="utf-8")
            self.assertIn("Запуск медіа", html_text)
            self.assertIn("Запуск медіа", markdown)
            self.assertIn("`media/кадр.png`", markdown)
            self.assertIn(">../media/кадр.png<", html_text)
            self.assertNotIn(str(image), markdown)
            self.assertNotIn(str(image), html_text)
            saved = json.loads((folder / "page" / "quest.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["blocks"][0]["path"], "media/кадр.png")
            self.assertIn("media/кадр.png", saved["blocks"][1]["markdown"])
            self.assertNotIn(str(image), json.dumps(saved))
            self.assertIn("Дивись media/кадр.png", markdown)
            self.assertTrue((folder / "media" / "кадр.png").is_file())
            self.assertIn("<img", html_text)
            self.assertIn('src="../media/', html_text)

    def test_dialog_is_one_block_without_entities(self) -> None:
        stored = (
            '<p><span style="color:#4dab9a;"><b>Діалог:</b></span>'
            '<span style="color:#4dab9a;"> </span></p>'
            "<p>сім&#x27;я декана</p>"
            "<p>**  Піти  **</p>"
        )
        text = _dialog_text(stored)
        self.assertEqual(text, "Діалог:\nсім'я декана\n**Піти**")
        self.assertNotIn("&#", text)
        self.assertNotIn("<p", text)

    def test_open_finds_media_next_to_the_quest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "media" / "door.webm"
            video.parent.mkdir()
            video.write_bytes(b"video")
            shot = root / "media" / "previews" / "door.webm.png"
            shot.parent.mkdir()
            shot.write_bytes(PNG)
            page_json = root / "page" / "quest.json"
            page_json.parent.mkdir()
            page_json.write_text("{}", encoding="utf-8")
            self.assertEqual(resolve_media_path("media/door.webm", str(root)), str(video))
            self.assertEqual(exported_preview("media/door.webm", str(root)), str(shot))
            self.assertEqual(resolve_media_path(str(video), ""), str(video))
            self.assertEqual(quest_media_base(page_json), str(root.resolve()))
            self.assertEqual(
                resolve_media_path("media/door.webm", quest_media_base(page_json)),
                str(video.resolve()),
            )

    def test_flat_game_export_maps_dialog_media_buttons_and_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "lisa_room.png"
            image.write_bytes(PNG)
            document = Document(
                title="lisa_quest_cab",
                blocks=[
                    Block(
                        type="dropdown",
                        title="Старт квесту owner: lisa id: lisa_quest_cab",
                        open=True,
                        children=[
                            Block(type="text", markdown="<p><b>Де:</b> cab</p>"),
                        ],
                    ),
                    Block(
                        type="dropdown",
                        title="Крок_01",
                        open=True,
                        children=[
                            Block(type="text", markdown="<p><b>Місце:</b> cab</p>"),
                            Block(
                                type="text",
                                markdown="<p><b>Коли:</b> weekdays 10:00-18:00 npc: lisa</p>",
                            ),
                            Block(
                                type="text",
                                markdown="<p><b>Передумова:</b> met_lisa flag_a</p>",
                            ),
                            Block(
                                type="dropdown",
                                title="Дія: tap on-> **Говорити**",
                                open=True,
                                bare=True,
                                children=[
                                    Block(
                                        type="text",
                                        markdown=(
                                            '<p><span style="color:#4dab9a;"><b>Діалог:</b></span></p>'
                                            "<p>Привіт, це Ліза.</p>"
                                        ),
                                    ),
                                    Block(
                                        type="image",
                                        path=str(image),
                                    ),
                                    Block(
                                        type="text",
                                        markdown=(
                                            '<p><span style="color:#5c7cfa;"><b>Кнопки:</b></span> '
                                            "**Далі** cab_1_2 **Піти**</p>"
                                        ),
                                    ),
                                ],
                            ),
                            Block(
                                type="dropdown",
                                title="Кінець кроку",
                                open=True,
                                children=[
                                    Block(
                                        type="text",
                                        markdown=(
                                            "<p><b>Стати (lisa):</b> "
                                            "Хтивість +1 Відносини +2</p>"
                                        ),
                                    ),
                                    Block(
                                        type="text",
                                        markdown="<p><b>Час:</b> 15 хв</p>",
                                    ),
                                    Block(
                                        type="text",
                                        markdown="<p><b>Телепорт:</b> dorm</p>",
                                    ),
                                    Block(
                                        type="text",
                                        markdown="<p><b>Сейв:</b> met_lisa=1 gg_money=5</p>",
                                    ),
                                ],
                            ),
                        ],
                    ),
                ],
            )
            game = export_game_quest(document)
            self.assertEqual(game["id"], "lisa_quest_cab")
            self.assertEqual(game["owner"], "lisa")
            self.assertEqual(len(game["steps"]), 1)
            step = game["steps"][0]
            self.assertEqual(step["where"], "cab")
            self.assertEqual(step["when"]["weekdays"], True)
            self.assertEqual(step["when"]["from"], "10:00")
            # Round end hour (18:00) exports as previous minute.
            self.assertEqual(step["when"]["to"], "17:59")
            self.assertEqual(step["when"]["npcPresent"], "lisa")
            self.assertEqual(step["requires"], ["met_lisa", "flag_a"])
            self.assertEqual(step["dialog"]["uk"], "Привіт, це Ліза.")
            self.assertEqual(step["image"], "lisa_room.png")
            self.assertNotIn("/", step["image"])
            self.assertEqual(step["buttons"][0]["uk"], "Далі")
            self.assertEqual(step["buttons"][0]["goto"], "cab_1_2")
            leave = step["buttons"][1]
            self.assertEqual(leave["uk"], "Піти")
            self.assertTrue(leave["end"])
            self.assertEqual(leave["minutes"], 15)
            self.assertEqual(leave["teleport"], "dorm")
            self.assertEqual(leave["flags"]["met_lisa"], 1)
            self.assertIn("lisa", leave)
            self.assertEqual(leave["lisa"]["lust"], 1)
            self.assertEqual(leave["lisa"]["relationship"], 2)
            self.assertEqual(leave.get("gg", {}).get("money"), 5)

            parent = Path(tmp) / "out"
            parent.mkdir()
            folder = assemble(document, parent)
            written = json.loads((folder / "page" / "quest.game.json").read_text(encoding="utf-8"))
            self.assertEqual(written["steps"][0]["image"], "lisa_room.png")
            self.assertEqual(written["steps"][0]["dialog"]["uk"], "Привіт, це Ліза.")

    def test_pasted_block_gets_new_ids(self) -> None:
        block = Block(
            type="dropdown",
            id="same",
            title="Дія",
            children=[Block(type="text", id="child", markdown="ряд")],
            items=[ListNode("пункт", blocks=[Block(type="text", id="inner")])],
        )
        reidentify(block)
        self.assertNotEqual(block.id, "same")
        self.assertNotEqual(block.children[0].id, "child")
        self.assertNotEqual(block.items[0].blocks[0].id, "inner")
        self.assertFalse(_nested(Path("/a/file.webm"), Path("/a")))
        self.assertTrue(_nested(Path("/a/folder"), Path("/a/folder/inside")))

    def test_drive_mirror_keeps_project_relative_path(self) -> None:
        from quest_builder.ui.main_window import drive_mirror_destination

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "Have_it_all Quests"
            local_quest = project / "акти" / "день 1" / "Мій квест"
            project.mkdir(parents=True)
            local_quest.mkdir(parents=True)
            drive = root / "My Drive"
            drive.mkdir()

            dest = drive_mirror_destination(local_quest, project, drive)
            self.assertEqual(
                dest,
                (drive / "Have_it_all Quests" / "акти" / "день 1" / "Мій квест").resolve(),
            )

            # User already pointed Drive root at the project-named folder.
            drive_project = drive / "Have_it_all Quests"
            drive_project.mkdir()
            dest2 = drive_mirror_destination(local_quest, project, drive_project)
            self.assertEqual(
                dest2,
                (drive_project / "акти" / "день 1" / "Мій квест").resolve(),
            )


if __name__ == "__main__":
    unittest.main()
