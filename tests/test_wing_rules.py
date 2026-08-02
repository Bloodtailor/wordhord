"""Wing hard rules: Basics-Chat chips use ONLY known words (App Map §9 —
generation-time filter + THIS fixture)."""
from app.web.routes.basics_chat import filter_chips


def test_chips_known_words_only():
    known = {"犬", "いぬ", "水", "みず", "元気", "げんき"}
    chips = [
        {"text": "はい", "stretch": False},                 # always-ok
        {"text": "いぬが すき です", "stretch": False},      # known + glue
        {"text": "冒険が だいすき です", "stretch": False},  # 冒険 unknown → drop
        {"text": "元気です", "stretch": False},              # known
        {"text": "図書館に いきます", "stretch": True},      # 図書館 unknown → drop
    ]
    out = filter_chips(chips, known, "ja")
    texts = [c["text"] for c in out]
    assert "はい" in texts and "元気です" in texts
    assert all("冒険" not in t and "図書館" not in t for t in texts)


def test_empty_known_set_keeps_universals():
    out = filter_chips([{"text": "はい"}, {"text": "犬です"}], set(), "ja")
    assert [c["text"] for c in out] == ["はい"]
