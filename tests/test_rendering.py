"""What a query prints as JSON when front matter holds what JSON cannot."""

import datetime
import json

from obsidian_powertool.query.rendering import as_json


class TestAsJson:
    def test_text_is_kept_with_its_accents(self):
        assert as_json({"name": "ABA problém"}) == '{\n  "name": "ABA problém"\n}'

    def test_a_date_is_written_as_its_text(self):
        assert json.loads(as_json({"date": datetime.date(2024, 12, 20)})) == {"date": "2024-12-20"}

    def test_a_field_named_by_something_other_than_a_text_is_named_by_its_text(self):
        assert json.loads(as_json({datetime.date(2024, 1, 1): "x", 7: "y"})) == {"2024-01-01": "x", "7": "y"}

    def test_a_number_that_is_not_one_is_written_as_its_text(self):
        assert json.loads(as_json({"n": float("nan"), "i": float("inf"), "f": 1.5})) == {"n": "nan", "i": "inf", "f": 1.5}

    def test_a_set_becomes_a_list_and_anything_else_its_text(self):
        assert json.loads(as_json({"s": {"q"}, "b": b"hi", "nested": [{"d": datetime.date(2024, 1, 1)}]})) == {
            "s": ["q"], "b": "b'hi'", "nested": [{"d": "2024-01-01"}],
        }
