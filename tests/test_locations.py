"""docs/locations.json parser for the Місце picker."""

from __future__ import annotations

import json
from pathlib import Path

from quest_builder.locations import load_project_locations, parse_locations


# Mirrors the flattened Have_it_all Quests/docs/locations.json shape.
SAMPLE = {
    "Вулиця Шевченка": {
        "id": "street.front",
        "Дім": {
            "Коридор": "home.corridor",
            "Кухня": "home.kitchen",
            "Моя кімната": "home.room_gg",
        },
        "Дім Sem": {
            "Коридор": "street.sem.corridor",
            "Кухня": "street.sem.kitchen",
        },
    },
    "Коледж": {
        "Хол": "college.hall",
        "Кабінет декана": "college.director",
    },
    "Місто": {
        "id": "city.center",
        "Бізнес-центр": {
            "id": "city.bc",
            "Колл-центр": {
                "id": "city.bc.call",
                "Зал операторів": "city.bc.call.operators",
            },
        },
        "ТРЦ": {
            "id": "city.mall",
            "Магазин": {"id": "city.mall.shop"},
            "Аптека": {"id": "city.mall.pharmacy"},
        },
    },
    "Набережна": {
        "id": "promenade.center",
        "Набережна": {"id": "promenade.walk"},
        "Пляж": {"id": "promenade.beach"},
    },
}


def test_flat_street_and_idless_house():
    roots = parse_locations(SAMPLE)
    street = next(r for r in roots if r.label == "Вулиця Шевченка")
    assert street.id == "street.front"
    assert all(c.label != "Вулиця Шевченка" for c in street.children)
    house = next(c for c in street.children if c.label == "Дім")
    assert house.id == ""  # folder only
    assert {c.id for c in house.children} >= {"home.corridor", "home.kitchen", "home.room_gg"}


def test_college_has_no_root_id():
    college = next(r for r in parse_locations(SAMPLE) if r.label == "Коледж")
    assert college.id == ""
    assert any(c.id == "college.director" for c in college.children)


def test_id_only_object_leaf():
    city = next(r for r in parse_locations(SAMPLE) if r.label == "Місто")
    mall = next(c for c in city.children if c.label == "ТРЦ")
    shop = next(c for c in mall.children if c.label == "Магазин")
    assert shop.id == "city.mall.shop"
    assert shop.children == []


def test_same_label_promenade_collapsed():
    prom = next(r for r in parse_locations(SAMPLE) if r.label == "Набережна")
    assert prom.id == "promenade.walk"
    assert "promenade.center" in prom.alias_ids
    assert all(c.label != "Набережна" for c in prom.children)
    assert any(c.id == "promenade.beach" for c in prom.children)


def test_load_and_index(tmp_path: Path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "locations.json").write_text(json.dumps(SAMPLE, ensure_ascii=False), encoding="utf-8")
    tree, by_id = load_project_locations(tmp_path)
    assert tree
    assert by_id["street.front"]["label"] == "Вулиця Шевченка"
    assert by_id["home.kitchen"]["label"] == "Кухня"
    assert by_id["promenade.center"]["path"] == "Набережна"
    assert by_id["city.mall.shop"]["label"] == "Магазин"


def test_missing_file_is_empty(tmp_path: Path):
    tree, by_id = load_project_locations(tmp_path)
    assert tree == []
    assert by_id == {}
