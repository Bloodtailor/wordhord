"""The ja-0.1 conventions, rule by rule.

These lived in `tests/test_stage1_spine.py` while the rulebook lived in
`app/engine/`. They are Japanese's, so they are deleted with this folder —
and core keeps only the seam test: an envelope is stamped with whichever
conventions normalized it, and a language with none still validates.
"""
from __future__ import annotations

import importlib

rulebook = importlib.import_module("modules.lang-ja.rulebook")


def test_rule1_readings_are_hiragana_unless_the_surface_says_otherwise():
    assert rulebook.valid_reading_script(
        {"surface": "先生", "reading": "せんせい"})
    assert not rulebook.valid_reading_script(
        {"surface": "先生", "reading": "センセイ"})
    # katakana in the surface earns katakana in the reading
    assert rulebook.valid_reading_script(
        {"surface": "ジョージ先生", "reading": "ジョージせんせい"})
    # rule 11: a numeral may read as a loanword (０ → ゼロ)
    assert rulebook.valid_reading_script({"surface": "０", "reading": "ゼロ"})


def test_rule2_ii_lemma():
    tok = {"surface": "良かった", "reading": "よかった", "lemma": "良い",
           "lemma_reading": "よい", "pos": "adjective", "gloss_en": "good"}
    rulebook.canonicalize_token(tok)
    assert tok["lemma"] == "いい" and tok["lemma_reading"] == "いい"


def test_rule3_conjunction_function_word():
    tok = {"surface": "それから", "lemma": "それから", "pos": "conjunction",
           "reading": "それから", "lemma_reading": "それから", "gloss_en": "then"}
    assert rulebook.is_function_word(tok)


def test_rule4_suru_pairs_are_one_word():
    toks = [{"lemma": "散歩", "pos": "noun", "mwe_id": 1},
            {"lemma": "する", "pos": "verb", "mwe_id": 1}]
    assert rulebook.suru_verb_mwe(toks) == [(0, 1)]


def test_rule6_proper_noun():
    tok = {"surface": "アーロン", "reading": "アーロン", "lemma": "アーロン",
           "lemma_reading": "アーロン", "pos": "proper_noun", "gloss_en": "Aaron"}
    rulebook.canonicalize_token(tok)
    assert tok["non_study"]


def test_rule7_decontract():
    assert rulebook.decontract("食べちゃった") == "てしまう-past"


def test_kana_normalization():
    assert rulebook.normalize_kana("ヤサイ") == "やさい"
    assert rulebook.normalize_kana("ｶﾞｯｺｳ") == "がっこう"
