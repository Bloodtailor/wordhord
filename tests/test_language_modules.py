"""The LanguageModule seam: a hook is asked for, never assumed.

Core used to ask "is this Japanese?" in six places. It now asks the active
language's module whether it provides a hook, and does a documented generic
thing when it does not. Both halves are tested here — that ja still behaves
exactly as it did, and that a language with no module degrades instead of
breaking (Aaron, A3).
"""
from __future__ import annotations

import importlib

import pytest

from app.engine import localtok
from app.platform import language_modules
from app.services import script_service, tts_cache


@pytest.fixture()
def no_modules(monkeypatch):
    """The world with `modules/lang-ja/` deleted."""
    monkeypatch.setattr(language_modules, "_provider", lambda _lang: None)


# ------------------------------------- the generic / Japanese token split

def test_punctuation_needs_no_script_ranges():
    """`is_punct_token` used to carry kana and kanji ranges. `isalnum()` is
    Unicode-aware and already covers every script we support, so the ranges
    were dead weight that made a generic predicate look Japanese."""
    from app.engine.tokens import is_punct_token
    for surface in ("。", "、", "「", "!", "…"):
        assert is_punct_token({"surface": surface, "pos": ""}), surface
    for surface in ("あ", "一", "가", "é", "word", "７"):
        assert not is_punct_token({"surface": surface, "pos": "noun"}), surface
    assert is_punct_token({"surface": "x", "pos": "punct"})


def test_a_japanese_conjunction_is_a_function_word_only_after_ja_says_so():
    """The mechanism the split rests on. `でも` is a function word by rule 5,
    but that is a Japanese fact — the generic predicate cannot know it. The
    ja rulebook stamps `function_word` during canonicalization, and every
    reader downstream sees the verdict without knowing the language."""
    from app.engine.tokens import is_content_word, is_function_word

    rulebook = importlib.import_module("modules.lang-ja.rulebook")

    tok = {"surface": "でも", "lemma": "でも", "pos": "adverb", "reading": "でも"}
    assert is_function_word(tok) is False          # core cannot know
    assert rulebook.is_function_word(tok) is True  # Japanese can

    rulebook.canonicalize_token(tok)
    assert tok["function_word"] is True
    assert is_function_word(tok) is True           # now core can see it
    assert is_content_word(tok) is False           # and known-rate skips it


def test_content_words_exclude_foreign_and_non_study():
    from app.engine.tokens import is_content_word
    assert is_content_word({"surface": "犬", "pos": "noun"}) is True
    assert is_content_word({"surface": "dog", "pos": "foreign"}) is False
    assert is_content_word({"surface": "田中", "pos": "noun",
                            "non_study": True}) is False
    assert is_content_word({"surface": "を", "pos": "particle"}) is False


# ------------------------------------------------------- ja is installed

def test_the_ja_module_is_wired_in_this_test_run():
    """The gate for a real miss: the seam landed, nothing wired the
    provider outside `create_app`, and seventeen Japanese tests started
    reporting themselves as 'sudachipy not installed' — a silent loss of
    coverage that looked exactly like a clean run."""
    assert language_modules.for_language("ja") is not None, \
        "the ja module is not wired — see the top of conftest.py"
    for name in ("tokenize", "tokenizer_ready", "tts_preprocess",
                 "script_curriculum", "unlock_gates", "top_up"):
        assert language_modules.hook("ja", name) is not None, \
            f"lang-ja stopped providing {name}"


def test_a_language_with_no_module_gets_no_hooks():
    for name in ("tokenize", "tts_preprocess", "script_curriculum"):
        assert language_modules.hook("de", name) is None


def test_an_unknown_hook_name_is_just_absent():
    assert language_modules.hook("ja", "teleport") is None


# ---------------------------------------------------- tokenize / respell

def test_the_ja_tokenizer_arrives_through_the_hook():
    if not localtok.available("ja"):
        pytest.skip("sudachipy not installed")
    toks = localtok.tokenize("今日は公園で遊びました。", "ja")
    assert "".join(t["surface"] + t.get("joiner", "") for t in toks) \
        == "今日は公園で遊びました。"


def test_without_the_module_ja_falls_back_to_llm_annotation(no_modules):
    """Not an error — `available` says no and the caller uses the LLM path.
    Japanese is unspaced, so core has nothing to segment it with."""
    assert localtok.available("ja") is False
    assert localtok.tokenize("今日は公園で遊びました。", "ja") is None


def test_a_spaced_language_still_segments_with_no_module(no_modules):
    toks = localtok.tokenize("der Hund läuft", "de")
    assert [t["surface"] for t in toks if t["pos"] != "punct"] == \
        ["der", "Hund", "läuft"]


def test_respell_passes_text_through_without_a_module(no_modules):
    text = "今日は公園で遊びました。"
    assert tts_cache.respell_for_tts(text, "ja") == text
    assert tts_cache.respell_for_tts("guten Tag", "de") == "guten Tag"


# ------------------------------------------------------------- curriculum

def test_the_kana_curriculum_keeps_its_ids():
    """`knowledge_state.item_id` values written since the first build.
    The module supplies characters; core numbers them, and the numbers must
    come out where they always were."""
    script = script_service.ensure_script("ja")
    groups = script["groups"]
    assert [g["name"] for g in groups] == ["Hiragana", "Katakana"]
    assert groups[0]["symbols"][0] == {"id": 1000, "char": "い",
                                       "sound": "いー。"}
    assert groups[1]["symbols"][0]["id"] == 1100
    assert groups[1]["symbols"][0]["char"] == "ア"
    assert script["learner_knows_script"] is False


def test_ids_are_stamped_by_core_not_by_the_module(monkeypatch):
    """A module cannot collide with core's id space, because it never gets
    to choose. Even if it tries, the numbers are overwritten."""
    monkeypatch.setattr(
        language_modules, "_provider",
        lambda lang: type("M", (), {"script_curriculum": staticmethod(
            lambda: {"groups": [{"name": "G", "symbols": [
                {"id": 99, "char": "x"}, {"char": "y"}]}]})})())
    out = script_service.ensure_script("xx")
    assert [s["id"] for s in out["groups"][0]["symbols"]] == [1000, 1001]


def test_an_authored_curriculum_is_read_from_the_module(monkeypatch,
                                                        no_modules, tmp_path):
    """The path a content-only language module takes (lang-ko is the real
    one): the curriculum is authored data in `content/script.json`, and
    core numbers it exactly as it numbers every other source."""
    import json

    from app.platform import language_content
    d = tmp_path / "lang-zz" / "content"
    d.mkdir(parents=True)
    (d / "script.json").write_text(json.dumps(
        {"groups": [{"name": "One", "symbols": [{"char": "a"},
                                                {"char": "b"}]},
                    {"name": "Two", "symbols": [{"char": "c"}]}]}),
        encoding="utf-8")
    monkeypatch.setattr(language_content, "MODULES_DIR", tmp_path)
    out = script_service.ensure_script("zz")
    assert [s["id"] for s in out["groups"][0]["symbols"]] == [1000, 1001]
    assert [s["id"] for s in out["groups"][1]["symbols"]] == [1100]


def test_no_curriculum_is_an_honest_absence_not_a_generation(monkeypatch,
                                                             no_modules,
                                                             tmp_path):
    """Q2 (Aaron): the wing does not generate its own content on demand any
    more — the generated Korean curriculum taught 그 with a sound that
    synthesized as Japanese, and nobody had checked it. No hook, no authored
    file, no legacy cache → ScriptUnavailable, and the callers that can
    degrade honestly do: placement's P1 pool is empty, so the probe is
    skipped upstream."""
    from app.core.db import init_db
    from app.platform import language_content, providers
    monkeypatch.setattr(language_content, "MODULES_DIR", tmp_path)
    monkeypatch.setattr(
        providers, "deepseek_chat",
        lambda *a, **k: pytest.fail("a curriculum was generated"))
    init_db()                      # app_state exists and has no zw cache
    with pytest.raises(script_service.ScriptUnavailable):
        script_service.ensure_script("zw")
    assert script_service.first_group_symbols("zw") == []
    assert script_service.learner_knows_script("zw") is False


def test_a_pre_authored_cached_curriculum_is_still_served(monkeypatch,
                                                          no_modules,
                                                          tmp_path):
    """A curriculum the deleted generator left in `script_config:*` is the
    learner's data — their symbol evidence points into it — so it is served
    as-is, and an authored file beats it the day one is dropped in."""
    import json

    from app.core.db import init_db, session_scope, set_state
    from app.platform import language_content
    monkeypatch.setattr(language_content, "MODULES_DIR", tmp_path)
    init_db()
    legacy = {"groups": [{"name": "Legacy",
                          "symbols": [{"id": 1000, "char": "x"}]}]}
    with session_scope() as s:
        set_state(s, "script_config:zy", legacy)
    assert script_service.ensure_script("zy")["groups"][0]["name"] == "Legacy"

    d = tmp_path / "lang-zy" / "content"
    d.mkdir(parents=True)
    (d / "script.json").write_text(json.dumps(
        {"groups": [{"name": "Authored", "symbols": [{"char": "y"}]}]}),
        encoding="utf-8")
    out = script_service.ensure_script("zy")
    assert out["groups"][0]["name"] == "Authored"
    assert out["groups"][0]["symbols"][0]["id"] == 1000


# ----------------------------------------------------------- unlock gates

def test_a_module_gate_is_measured_by_the_module(db_session, monkeypatch):
    """`kanji_bearing` is not a thing core knows. The room names it, the
    language answers it."""
    from app.services import unlocks
    monkeypatch.setattr(unlocks, "_rules_provider",
                        lambda: {"kanji_genesis": {"familiar_plus": 0,
                                                   "kanji_bearing": 25}})
    monkeypatch.setattr(language_modules, "_provider",
                        lambda lang: type("M", (), {"unlock_gates": staticmethod(
                            lambda s, u, l: {"kanji_bearing": 30})})())
    assert unlocks.unlocked(db_session, 1, "ja")["kanji_genesis"] is True

    monkeypatch.setattr(language_modules, "_provider",
                        lambda lang: type("M", (), {"unlock_gates": staticmethod(
                            lambda s, u, l: {"kanji_bearing": 24})})())
    assert unlocks.unlocked(db_session, 1, "ja")["kanji_genesis"] is False


def test_an_unmeasurable_gate_stays_shut(db_session, monkeypatch, no_modules):
    """With no module to answer it, the requirement is unmet — not waived.
    A room whose precondition cannot be checked must not open by default."""
    from app.services import unlocks
    monkeypatch.setattr(unlocks, "_rules_provider",
                        lambda: {"kanji_genesis": {"familiar_plus": 0,
                                                   "kanji_bearing": 25},
                                 "atlas": {}})
    state = unlocks.unlocked(db_session, 1, "ja")
    assert state["kanji_genesis"] is False
    assert state["atlas"] is True         # no precondition, unaffected


def test_gates_are_measured_only_when_a_room_asks(db_session, monkeypatch):
    """Measuring costs a query, and most languages have no gates at all."""
    from app.services import unlocks
    calls = []
    monkeypatch.setattr(language_modules, "_provider",
                        lambda lang: type("M", (), {"unlock_gates": staticmethod(
                            lambda s, u, l: calls.append(1) or {})})())
    monkeypatch.setattr(unlocks, "_rules_provider",
                        lambda: {"reader": {"familiar_plus": 150},
                                 "atlas": {}})
    unlocks.unlocked(db_session, 1, "ja")
    assert calls == []


# -------------------------------------------------- envelope conventions

def test_the_envelope_is_stamped_with_the_rulebook_that_normalized_it():
    from app.engine import envelope
    ja = envelope.canonicalize({"tokens": []}, "ja")
    assert ja["meta"]["rulebook_version"] == "ja-0.1"
    de = envelope.canonicalize({"tokens": []}, "de")
    assert de["meta"]["rulebook_version"] == "de-0.0"   # no conventions


def test_canonicalization_is_the_languages_and_is_skipped_without_one():
    from app.engine import envelope
    def tok():
        return {"surface": "田中", "lemma": "田中", "pos": "proper_noun",
                "reading": "たなか"}

    ja = envelope.canonicalize({"tokens": [tok()]}, "ja")
    assert ja["tokens"][0]["non_study"] is True    # ja rule 6

    de = envelope.canonicalize({"tokens": [tok()]}, "de")
    assert "non_study" not in de["tokens"][0]      # nobody taught us that


def test_multiword_spans_come_from_the_language(no_modules):
    """する-compounds are a Japanese rule. Without a module every token
    stands alone, which is right for a language that has no such rule."""
    rulebook = importlib.import_module("modules.lang-ja.rulebook")
    toks = [{"lemma": "勉強", "pos": "noun", "mwe_id": 1},
            {"lemma": "する", "pos": "verb", "mwe_id": 1}]
    assert rulebook.suru_verb_mwe(toks) == [(0, 1)]
    assert language_modules.hook("de", "multiword_spans") is None


def test_comparison_folding_falls_back_to_casefold(no_modules):
    assert language_modules.normalize_for_compare("de", "  Straße ") \
        == "strasse"
    assert language_modules.normalize_for_compare("ja", "ダメ") == "ダメ".lower()


def test_japanese_folds_katakana_onto_hiragana():
    """The Dojo compares what the learner said against the script, and an
    IME may give either kana."""
    assert language_modules.normalize_for_compare("ja", "タベル") == "たべる"


# ------------------------------------------------------------ render policy

def test_japanese_words_get_their_reading_layer(db_session):
    """The headline feature, end to end through the hook: a kanji token
    comes back with a ruby layer and its reading showing, a kana token with
    neither. Nothing tested this before — disabling the hook entirely left
    the whole suite green."""
    from app.services import words
    env = {"tokens": [{"surface": "公園", "reading": "こうえん"},
                      {"surface": "で", "reading": "で"}]}
    out = words.decorate_envelope(db_session, 1, env, "ja")
    kanji, kana = out["tokens"]
    assert kanji["ruby"] is True and kanji["furigana_show"] is True
    assert kana["ruby"] is False and kana["furigana_show"] is False


def test_a_new_japanese_word_joins_the_kanji_index(db_session):
    """`index_lexeme` is what puts a word on the kanji map. The engine used
    to write those rows itself, so it knew `kanji` was a table; now it asks
    the language, and this is the test that the language still answers."""
    from app.engine import identity
    from sqlalchemy import select

    ja_models = importlib.import_module("modules.lang-ja.models")
    Kanji, LexemeKanji = ja_models.Kanji, ja_models.LexemeKanji

    tok = {"surface": "公園", "lemma": "公園", "lemma_reading": "こうえん",
           "pos": "noun", "reading": "こうえん", "gloss_en": "park"}
    lexeme_id = identity.resolve_token(db_session, "ja", tok)
    assert lexeme_id is not None

    chars = set(db_session.execute(select(Kanji.char)).scalars())
    assert chars == {"公", "園"}
    rows = db_session.execute(select(LexemeKanji).where(
        LexemeKanji.lexeme == lexeme_id)).scalars().all()
    assert sorted((r.char, r.position) for r in rows) == \
        [("公", 0), ("園", 1)]


def test_a_new_word_in_a_language_with_no_module_indexes_nothing(
        db_session, no_modules):
    from app.engine import identity
    from sqlalchemy import select

    Kanji = importlib.import_module("modules.lang-ja.models").Kanji

    identity.resolve_token(db_session, "de", {
        "surface": "Hund", "lemma": "Hund", "lemma_reading": "Hund",
        "pos": "noun", "reading": "Hund", "gloss_en": "dog"})
    assert list(db_session.execute(select(Kanji.char)).scalars()) == []


def test_the_popover_offers_the_kanji_view_only_where_there_is_kanji(db_session):
    """The server tells the client which extra actions this word has. The
    shared renderer used to decide by testing `lang === "ja"` itself, which
    put one language's rules inside every language's popover."""
    from app.engine import identity
    from app.services import words

    def sections(surface, reading, language="ja"):
        lexeme_id = identity.resolve_token(db_session, language, {
            "surface": surface, "lemma": surface, "lemma_reading": reading,
            "pos": "noun", "reading": reading, "gloss_en": "x"})
        return words.popover(db_session, 1, language, lexeme_id)["sections"]

    assert [s["id"] for s in sections("公園", "こうえん")] == ["kanji"]
    assert sections("ここ", "ここ") == []           # kana-only word
    assert sections("Hund", "Hund", "de") == []    # no module, no sections


def test_reading_evidence_lands_on_the_languages_own_channel(db_session):
    """A room says HOW the word was met; the language says what that
    channel is called. Core used to write `read_kanji_ctx` at ten sites, so
    a Korean learner's reading evidence carried a Japanese label — and one
    wing game wrote `read`, the stub languages' name, against Japanese.

    Nothing computed a wrong number (`CHANNEL_SKILLS` maps every name to a
    skill), which is exactly why it survived: only a gate could see it.
    """
    from app.core.models import Evidence
    from app.platform.language_registry import channel
    from app.services import words
    from sqlalchemy import select

    assert channel("ja") == "read_kanji_ctx"
    assert channel("ko") == "read_hangul"
    assert channel("de") == "read"
    assert channel("ja", "read_alone") == "read_kanji_alone"
    # a sense every language shares is its own name, everywhere
    assert channel("ja", "hear") == channel("ko", "hear") == "hear"
    assert channel("de", "produce") == "produce"

    for lang in ("ja", "de"):
        words.reveal(db_session, 1, lang, lexeme_id=1)
    db_session.flush()
    rows = {e.language: e.channel for e in db_session.execute(
        select(Evidence).where(Evidence.signal == "reveal_click")).scalars()}
    assert rows == {"ja": "read_kanji_ctx", "de": "read"}


def test_a_card_back_carries_what_the_language_adds(db_session):
    """Flashcards used to import the ja kanji service by name to put
    `kanji: 食（eat）物（thing）` on a card back. It appends what the language
    hands it now, and gets "" from a language that has nothing to add —
    the reason this is a hook and not a branch."""
    from app.core.models import Lexeme
    from app.engine import identity
    from sqlalchemy import select

    lexeme_id = identity.resolve_token(db_session, "ja", {
        "surface": "食物", "lemma": "食物", "lemma_reading": "しょくもつ",
        "pos": "noun", "reading": "しょくもつ", "gloss_en": "food"})
    ja_models = importlib.import_module("modules.lang-ja.models")
    for char, meanings in (("食", ["eat"]), ("物", ["thing"])):
        k = db_session.execute(select(ja_models.Kanji).where(
            ja_models.Kanji.char == char)).scalars().first()
        k.core_meanings = meanings
    db_session.flush()

    lexeme = db_session.get(Lexeme, lexeme_id)
    extra = language_modules.hook("ja", "card_back_extra")
    assert extra(db_session, 1, "ja", lexeme, "kanji") == \
        "\nkanji: 食（eat） 物（thing）"
    # every other intent, and every other language, adds nothing
    assert extra(db_session, 1, "ja", lexeme, "whole-word") == ""
    assert language_modules.hook("de", "card_back_extra") is None


def test_furigana_is_off_for_a_language_with_no_reading_layer(no_modules):
    """Spanish has no ruby. Every token comes back explicitly not-furigana
    rather than missing the field, so the renderer never has to guess."""
    from app.services import words
    env = {"tokens": [{"surface": "perro", "reading": "perro"}]}
    out = words.decorate_envelope(_NoSession(), 1, env, "es")
    assert out["tokens"][0]["furigana_show"] is False
    assert out["tokens"][0].get("ruby") is None


class _NoSession:
    """decorate_envelope only queries when a token carries a lexeme_id."""
    def execute(self, *a, **k):                        # pragma: no cover
        raise AssertionError("should not query for tokens with no lexeme_id")


# --------------------------------------------------------- the scheduler

def test_the_module_gets_its_turn_on_the_top_up_pass(monkeypatch):
    from app.services import scheduler
    seen = []
    monkeypatch.setattr(scheduler, "ensure", lambda *a: 0)
    monkeypatch.setattr(language_modules, "_provider",
                        lambda lang: type("M", (), {"top_up": staticmethod(
                            lambda language: seen.append(language))})())
    scheduler.top_up("ja")
    assert seen == ["ja"]


def test_a_failing_module_never_takes_the_loop_down(monkeypatch):
    from app.services import scheduler

    def boom(_language):
        raise RuntimeError("dictionary on fire")

    monkeypatch.setattr(scheduler, "ensure", lambda *a: 0)
    monkeypatch.setattr(language_modules, "_provider",
                        lambda lang: type("M", (), {
                            "top_up": staticmethod(boom)})())
    scheduler.top_up("ja")      # must not raise
