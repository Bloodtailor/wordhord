"""Local-first annotation: localtok segmentation + DB matching + gap-only
LLM (engine/localtok, engine/annotate). No network — the LLM is a fake."""
from __future__ import annotations

import re
from contextlib import contextmanager

import pytest

from app.core.models import Lexeme, Sense, SurfaceMap
from app.engine import annotate, localtok

ja = pytest.mark.skipif(not localtok.available("ja"),
                        reason="sudachipy not installed")


# ------------------------------------------------------------- localtok

@ja
def test_ja_tokens_rebuild_text_exactly():
    for text in ("昨日、友達と散歩しました。", "３対０で勝った！",
                 "Hello、元気ですか？ 😊", "こんにちは 世界"):
        toks = localtok.tokenize(text, "ja")
        assert "".join(t["surface"] + t.get("joiner", "") for t in toks) == text


@ja
def test_ja_rulebook_conventions():
    toks = localtok.tokenize("ジョージ先生は散歩します。", "ja")
    by = {t["surface"]: t for t in toks}
    assert by["は"]["reading"] == "は"            # rule 10: orthographic
    assert by["先生"]["reading"] == "せんせい"     # rule 1: hiragana
    assert by["ジョージ"]["reading"] == "ジョージ"  # rule 1: loanwords keep katakana
    assert by["し"]["lemma"] == "する" and by["し"]["lemma_reading"] == "する"
    # rule 4: suru-verb pair shares an mwe_id
    assert by["散歩"].get("mwe_id") is not None
    assert by["散歩"]["mwe_id"] == by["し"].get("mwe_id")
    assert by["は"]["function_word"] is True
    assert by["。"]["pos"] == "punct"


@ja
def test_ja_foreign_and_emoji():
    toks = localtok.tokenize("Hello、元気？😊", "ja")
    by = {t["surface"]: t for t in toks}
    assert by["Hello"]["pos"] == "foreign"
    assert by["Hello"]["gloss_en"] == "Hello"
    assert by["😊"]["pos"] == "punct"


def test_spaced_tokenize_de():
    text = "Der Hund läuft schnell, oder?"
    toks = localtok.tokenize(text, "de")
    assert "".join(t["surface"] + t["joiner"] for t in toks) == text
    words = [t["surface"] for t in toks if t["pos"] != "punct"]
    assert words == ["Der", "Hund", "läuft", "schnell", "oder"]


def test_no_tokenizer_language():
    assert localtok.tokenize("안녕하세요", "ko") is None
    assert annotate.annotate_texts(["안녕하세요"], "ko") is None


# ------------------------------------------------------------- matching

def _seed(s, surface, reading, lemma, lemma_reading, pos, gloss,
          band=1, function_word=False):
    lx = Lexeme(language="ja", lemma=lemma, lemma_reading=lemma_reading,
                pos_class=pos, band=band, is_function_word=function_word,
                spellings=[lemma], verified_status="unverified")
    s.add(lx)
    s.flush()
    s.add(Sense(lexeme=lx.id, gloss_native=gloss))
    s.add(SurfaceMap(language="ja", surface=surface, reading=reading,
                     lexeme_id=lx.id))
    s.flush()
    return lx


def _seed_sentence(s):
    """Every word of 友達と散歩した。 so the whole text matches locally."""
    _seed(s, "友達", "ともだち", "友達", "ともだち", "noun", "friend")
    _seed(s, "と", "と", "と", "と", "particle", "with", function_word=True)
    _seed(s, "散歩", "さんぽ", "散歩", "さんぽ", "noun", "a walk")
    _seed(s, "し", "し", "する", "する", "verb", "to do", function_word=False)
    _seed(s, "た", "た", "た", "た", "auxiliary", "past tense",
          function_word=True)


@pytest.fixture()
def local_scope(db_session, monkeypatch):
    @contextmanager
    def scope():
        yield db_session
    monkeypatch.setattr(annotate, "session_scope", scope)
    return db_session


@ja
def test_zero_llm_when_everything_matches(local_scope):
    _seed_sentence(local_scope)

    def boom(_messages):
        raise AssertionError("LLM called although every token matched")

    envs = annotate.annotate_texts(["友達と散歩した。"], "ja", llm=boom)
    env = envs[0]
    assert env is not None
    by = {t["surface"]: t for t in env["tokens"]}
    assert by["友達"]["gloss_en"] == "friend"     # gloss came from the DB
    assert by["友達"]["band"] == 1
    assert env["meta"]["annotator"] == "local"


@ja
def test_gap_call_covers_only_strangers(local_scope):
    _seed(local_scope, "友達", "ともだち", "友達", "ともだち", "noun", "friend")
    seen = {}

    def fake_llm(messages):
        seen["prompt"] = messages[0]["content"]
        idxs = re.findall(r"^(\d+)\. 「(.+?)」", seen["prompt"], re.M)
        toks = [{"i": int(i), "gloss_en": f"gloss-{surf}", "band": 2}
                for i, surf in idxs]
        return ('{"tokens": ' + repr(toks).replace("'", '"')
                .replace("True", "true").replace("False", "false")
                + ', "grammar_points": [{"text": 0, "id": "ta-past",'
                  ' "surface_span": "した"}]}')

    envs = annotate.annotate_texts(["友達と散歩した。"], "ja", llm=fake_llm)
    env = envs[0]
    assert env is not None
    gap_surfaces = {m[1] for m in
                    re.findall(r"^(\d+)\. 「(.+?)」", seen["prompt"], re.M)}
    assert "友達" not in gap_surfaces          # matched → not sent to the LLM
    assert "散歩" in gap_surfaces              # stranger → sent
    by = {t["surface"]: t for t in env["tokens"]}
    assert by["友達"]["gloss_en"] == "friend"
    assert by["散歩"]["gloss_en"] == "gloss-散歩"
    assert env["grammar_points"] == [{"id": "ta-past", "surface_span": "した"}]


@ja
def test_failed_gap_call_flags_not_guesses(local_scope):
    def bad_llm(_messages):
        return '{"tokens": []}'   # answers nothing, thrice

    envs = annotate.annotate_texts(["友達と散歩した。"], "ja", llm=bad_llm)
    assert envs == [None]         # invalid envelope is flagged, never guessed
