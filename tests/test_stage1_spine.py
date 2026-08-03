"""Stage 1 DONE tests: envelope (incl. D4 whitespace), rulebook ja-0.1,
identity steps 0–3 + arbitration, evidence determinism (recompute==incremental).
"""
from __future__ import annotations

import copy

from app.core import evidence
from app.core.estimator import OVERALL, familiar_plus_count, p_known
from app.core.models import KnowledgeState, Lexeme, Sense, SurfaceMap
from app.engine import envelope, identity, rulebook

JA_ENV = {
    "text": "スーパーで野菜を買って、それから公園で散歩する予定だ。",
    "tokens": [
        {"surface": "スーパー", "reading": "スーパー", "lemma": "スーパー",
         "lemma_reading": "スーパー", "pos": "noun", "gloss_en": "supermarket",
         "function_word": False, "band": 1},
        {"surface": "で", "reading": "で", "lemma": "で", "lemma_reading": "で",
         "pos": "particle", "gloss_en": "at", "function_word": True},
        {"surface": "野菜", "reading": "やさい", "lemma": "野菜",
         "lemma_reading": "やさい", "pos": "noun", "gloss_en": "vegetables",
         "band": 1},
        {"surface": "を", "reading": "を", "lemma": "を", "lemma_reading": "を",
         "pos": "particle", "gloss_en": "object marker", "function_word": True},
        {"surface": "買って", "reading": "かって", "lemma": "買う",
         "lemma_reading": "かう", "pos": "verb", "gloss_en": "buy (te-form)",
         "band": 1, "sense_hint": "purchase"},
        {"surface": "、", "pos": "punct", "gloss_en": ""},
        {"surface": "それから", "reading": "それから", "lemma": "それから",
         "lemma_reading": "それから", "pos": "conjunction", "gloss_en": "and then"},
        {"surface": "公園", "reading": "こうえん", "lemma": "公園",
         "lemma_reading": "こうえん", "pos": "noun", "gloss_en": "park", "band": 1},
        {"surface": "で", "reading": "で", "lemma": "で", "lemma_reading": "で",
         "pos": "particle", "gloss_en": "at", "function_word": True},
        {"surface": "散歩", "reading": "さんぽ", "lemma": "散歩",
         "lemma_reading": "さんぽ", "pos": "noun", "gloss_en": "a walk",
         "band": 1, "mwe_id": 1},
        {"surface": "する", "reading": "する", "lemma": "する",
         "lemma_reading": "する", "pos": "verb", "gloss_en": "to do", "mwe_id": 1},
        {"surface": "予定", "reading": "よてい", "lemma": "予定",
         "lemma_reading": "よてい", "pos": "noun", "gloss_en": "plan", "band": 2},
        {"surface": "だ", "reading": "だ", "lemma": "だ", "lemma_reading": "だ",
         "pos": "copula", "gloss_en": "is", "function_word": True},
        {"surface": "。", "pos": "punct", "gloss_en": ""},
    ],
    "grammar_points": [{"id": "te-sequential", "surface_span": "買って、それから"}],
    "meta": {"language": "ja", "task": "test"},
}


# ---------------------------------------------------------------- envelope

def test_envelope_valid():
    assert envelope.validate(copy.deepcopy(JA_ENV), "ja") == []


def test_concat_exactness_fails_on_mismatch():
    env = copy.deepcopy(JA_ENV)
    env["tokens"][0]["surface"] = "スーパ"
    assert any("concat" in p for p in envelope.validate(env, "ja"))


def test_d4_whitespace_joiners_spaced_language():
    env = {
        "text": "Ich stehe früh auf.",
        "tokens": [
            {"surface": "Ich", "joiner": " ", "reading": "", "lemma": "ich",
             "lemma_reading": "ich", "pos": "pronoun", "gloss_en": "I"},
            {"surface": "stehe", "joiner": " ", "reading": "", "lemma": "aufstehen",
             "lemma_reading": "aufstehen", "pos": "verb", "gloss_en": "get up",
             "mwe_span": [1, 3]},
            {"surface": "früh", "joiner": " ", "reading": "", "lemma": "früh",
             "lemma_reading": "früh", "pos": "adverb", "gloss_en": "early"},
            {"surface": "auf", "joiner": "", "reading": "", "lemma": "aufstehen",
             "lemma_reading": "aufstehen", "pos": "verb", "gloss_en": "(particle of aufstehen)",
             "mwe_span": [1, 3]},
            {"surface": ".", "pos": "punct", "gloss_en": ""},
        ],
        "meta": {"language": "de"},
    }
    probs = [p for p in envelope.validate(env, "de") if "missing reading" not in p]
    assert not any("concat" in p for p in probs), probs


def test_d4_missing_joiners_mechanically_repaired():
    """Whitespace joiners a model forgot are machine-derived (D4: the
    convention is enforced, not trusted) — non-whitespace gaps still fail."""
    env = {
        "text": "Ich stehe auf.",
        "tokens": [
            {"surface": "Ich", "reading": "x", "lemma": "ich",
             "lemma_reading": "x", "pos": "pronoun", "gloss_en": "I"},
            {"surface": "stehe", "reading": "x", "lemma": "aufstehen",
             "lemma_reading": "x", "pos": "verb", "gloss_en": "get up"},
            {"surface": "auf.", "pos": "punct", "gloss_en": ""},
        ],
        "meta": {"language": "de"},
    }
    assert not any("concat" in p for p in envelope.validate(env, "de"))
    assert env["tokens"][0]["joiner"] == " " and env["tokens"][2]["joiner"] == ""
    # a non-whitespace gap (dropped character) is NOT repairable
    bad = {
        "text": "Ich stehe auf.",
        "tokens": [
            {"surface": "Ic", "reading": "x", "lemma": "ich",
             "lemma_reading": "x", "pos": "pronoun", "gloss_en": "I"},
            {"surface": "stehe auf.", "pos": "punct", "gloss_en": ""},
        ],
        "meta": {"language": "de"},
    }
    assert any("concat" in p for p in envelope.validate(bad, "de"))


def test_reading_script_rule():
    env = copy.deepcopy(JA_ENV)
    env["tokens"][2]["reading"] = "ヤサイ"  # katakana reading on non-loanword
    problems = envelope.validate(env, "ja")
    assert any("reading script" in p for p in problems)
    # the retry feedback names the rulebook that rejected it
    assert any("ja-0.1" in p for p in problems)
    # But katakana loanword keeping katakana is fine (token 0).


def test_a_language_with_no_rulebook_does_not_fail_reading_validation():
    """Core must not invent a script rule it was never taught: German
    readings are the words themselves, and nothing may reject them."""
    env = {"text": "der Hund läuft",
           "tokens": [{"surface": "der Hund läuft", "joiner": "",
                       "reading": "der Hund läuft", "lemma": "laufen",
                       "lemma_reading": "laufen", "pos": "verb",
                       "gloss_en": "the dog runs"}],
           "meta": {"language": "de"}}
    assert not [p for p in envelope.validate(env, "de") if "reading" in p]


def test_retry_loop_converges():
    calls = []

    def flaky(feedback):
        calls.append(feedback)
        if len(calls) == 1:
            return "not json at all"
        if len(calls) == 2:
            bad = copy.deepcopy(JA_ENV)
            bad["tokens"][3]["gloss_en"] = ""
            bad["tokens"][3]["function_word"] = False
            bad["tokens"][3]["pos"] = "noun"
            bad["tokens"][3]["lemma"] = ""
            import json
            return json.dumps(bad, ensure_ascii=False)
        import json
        return json.dumps(JA_ENV, ensure_ascii=False)

    env, retries = envelope.generate_validated(flaky, language="ja")
    assert retries == 2 and env["meta"]["rulebook_version"] == "ja-0.1"
    # Every retry must build a DIFFERENT prompt. `providers.pay_once`
    # answers an identical call from the one it just made, so a repeated
    # correction would spend a retry without actually retrying.
    sent = [f for f in calls if f is not None]
    assert len(set(sent)) == len(sent), f"a retry reused its prompt: {sent}"


# ---------------------------------------------------------------- rulebook

def test_rule2_ii_lemma():
    tok = {"surface": "良かった", "reading": "よかった", "lemma": "良い",
           "lemma_reading": "よい", "pos": "adjective", "gloss_en": "good"}
    rulebook.canonicalize_token(tok)
    assert tok["lemma"] == "いい" and tok["lemma_reading"] == "いい"


def test_rule3_conjunction_function_word():
    tok = {"surface": "それから", "lemma": "それから", "pos": "conjunction",
           "reading": "それから", "lemma_reading": "それから", "gloss_en": "then"}
    assert rulebook.is_function_word(tok)


def test_rule5_known_rate_content_words_only():
    env = copy.deepcopy(JA_ENV)
    rate = envelope.known_rate(env, lambda t: t["surface"] != "予定")
    # content words: スーパー 野菜 買って 公園 散歩 する 予定 → 6/7
    assert abs(rate - 6 / 7) < 1e-6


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


# ---------------------------------------------------------------- identity

def test_identity_pipeline(db_session, stub_arbiter):
    s = db_session
    env = envelope.canonicalize(copy.deepcopy(JA_ENV), "ja")
    identity.resolve_envelope(s, env, "ja", arbiter=stub_arbiter, count=True)
    s.commit()
    # every non-punct token got a lexeme id
    for tok in env["tokens"]:
        if not rulebook.is_punct_token(tok):
            assert tok.get("lexeme_id"), tok["surface"]
    # step 1 memo now warm: same envelope resolves to same ids
    env2 = envelope.canonicalize(copy.deepcopy(JA_ENV), "ja")
    identity.resolve_envelope(s, env2, "ja", arbiter=stub_arbiter, count=True)
    for t1, t2 in zip(env["tokens"], env2["tokens"]):
        assert t1.get("lexeme_id") == t2.get("lexeme_id")
    # suru-verb MWE auto-registered (rule 4)
    mwe = s.query(Lexeme).filter_by(lemma="散歩する").one()
    assert mwe.mwe
    # corpus counters incremented twice
    yasai = s.query(Lexeme).filter_by(lemma="野菜").one()
    assert yasai.occurrences == 2


def test_identity_reading_variant_merge(db_session, stub_arbiter):
    s = db_session
    t1 = {"surface": "行く", "reading": "いく", "lemma": "行く",
          "lemma_reading": "いく", "pos": "verb", "gloss_en": "to go"}
    t2 = {"surface": "行く", "reading": "ゆく", "lemma": "行く",
          "lemma_reading": "ゆく", "pos": "verb", "gloss_en": "to go (literary)"}
    id1 = identity.resolve_token(s, "ja", t1, stub_arbiter)
    id2 = identity.resolve_token(s, "ja", t2, stub_arbiter)
    assert id1 == id2  # merge: one word, variant readings
    lx = s.get(Lexeme, id1)
    assert "ゆく" in lx.variant_readings


def test_identity_homograph_split(db_session, stub_arbiter):
    s = db_session
    t1 = {"surface": "辛い", "reading": "からい", "lemma": "辛い",
          "lemma_reading": "からい", "pos": "adjective", "gloss_en": "spicy"}
    t2 = {"surface": "辛い", "reading": "つらい", "lemma": "辛い",
          "lemma_reading": "つらい", "pos": "adjective", "gloss_en": "painful"}
    id1 = identity.resolve_token(s, "ja", t1, stub_arbiter)
    id2 = identity.resolve_token(s, "ja", t2, stub_arbiter)
    assert id1 != id2  # split: two words


def test_identity_kana_homophone_many_to_many(db_session, stub_arbiter):
    s = db_session
    hiku_play = {"surface": "ひく", "reading": "ひく", "lemma": "弾く",
                 "lemma_reading": "ひく", "pos": "verb", "gloss_en": "to play (instrument)"}
    hiku_pull = {"surface": "ひく", "reading": "ひく", "lemma": "引く",
                 "lemma_reading": "ひく", "pos": "verb", "gloss_en": "to pull"}
    id1 = identity.resolve_token(s, "ja", hiku_play, stub_arbiter)
    id2 = identity.resolve_token(s, "ja", hiku_pull, stub_arbiter)
    assert id1 != id2
    rows = s.query(SurfaceMap).filter_by(surface="ひく", reading="ひく").all()
    assert len(rows) == 2  # the memo stores the candidate set
    # ピアノをひく → declared lemma 弾く selects among candidates
    again = {"surface": "ひく", "reading": "ひく", "lemma": "弾く",
             "lemma_reading": "ひく", "pos": "verb", "gloss_en": "to play"}
    assert identity.resolve_token(s, "ja", again, stub_arbiter) == id1


def test_sense_accretion_kakeru(db_session, stub_arbiter):
    s = db_session
    hang = {"surface": "かける", "reading": "かける", "lemma": "かける",
            "lemma_reading": "かける", "pos": "verb", "gloss_en": "to hang",
            "sense_hint": "壁に絵をかける"}
    call = {"surface": "かける", "reading": "かける", "lemma": "かける",
            "lemma_reading": "かける", "pos": "verb", "gloss_en": "to make (a phone call)",
            "sense_hint": "電話をかける"}
    id1 = identity.resolve_token(s, "ja", hang, stub_arbiter)
    identity.resolve_token(s, "ja", call, stub_arbiter)
    senses = s.query(Sense).filter_by(lexeme=id1).all()
    assert len(senses) == 2 and call.get("new_sense")
    # memoized: same collocation resolves without a new sense
    call2 = dict(call)
    identity.resolve_token(s, "ja", call2, stub_arbiter)
    assert len(s.query(Sense).filter_by(lexeme=id1).all()) == 2


# ---------------------------------------------------------------- evidence

def test_evidence_incremental_and_recompute_agree(db_session, stub_arbiter):
    s = db_session
    tok = {"surface": "犬", "reading": "いぬ", "lemma": "犬",
           "lemma_reading": "いぬ", "pos": "noun", "gloss_en": "dog"}
    lex_id = identity.resolve_token(s, "ja", tok, stub_arbiter)
    signals = [("exposure", "read_kanji_ctx"), ("unclicked_comprehended", "read_kanji_ctx"),
               ("reveal_click", "read_kanji_ctx"), ("produce_success", "produce"),
               ("cloze_correct", "produce"), ("teacher_check_pass", "hear")]
    for sig, ch in signals:
        evidence.post(s, user=1, language="ja", item_type="lexeme", item_id=lex_id,
                      channel=ch, signal=sig, activity="test")
    s.commit()
    incremental = {(k.channel): (round(k.alpha, 6), round(k.beta, 6), k.status)
                   for k in s.query(KnowledgeState).filter_by(item_id=lex_id)}
    evidence.recompute(s, 1, "ja")
    s.commit()
    recomputed = {(k.channel): (round(k.alpha, 6), round(k.beta, 6), k.status)
                  for k in s.query(KnowledgeState).filter_by(item_id=lex_id)}
    assert incremental == recomputed  # AC-7 determinism


def test_status_ladder_and_familiar_count(db_session, stub_arbiter):
    s = db_session
    tok = {"surface": "猫", "reading": "ねこ", "lemma": "猫",
           "lemma_reading": "ねこ", "pos": "noun", "gloss_en": "cat"}
    lex_id = identity.resolve_token(s, "ja", tok, stub_arbiter)
    for _ in range(4):
        evidence.post(s, user=1, language="ja", item_type="lexeme", item_id=lex_id,
                      channel="read_kanji_ctx", signal="teacher_check_pass",
                      activity="test")
    s.commit()
    overall = s.query(KnowledgeState).filter_by(
        item_id=lex_id, channel=OVERALL).one()
    assert overall.status == "familiar"  # positive belief, but no produce leg
    assert familiar_plus_count(s, 1, "ja") == 1
    ch = s.query(KnowledgeState).filter_by(
        item_id=lex_id, channel="read_kanji_ctx").one()
    assert p_known(ch.alpha, ch.beta) > 0.85


def test_pool_store_persists_resolution(db_session, stub_arbiter):
    """Regression: JSON column reassignment with in-place-mutated content
    must still UPDATE (flag_modified) — resolved ids must survive commit."""
    from app.services import content_pool
    from app.core.models import Content
    s = db_session
    env = {"text": "犬が走る。", "tokens": [
        {"surface": "犬", "reading": "いぬ", "lemma": "犬", "lemma_reading": "いぬ",
         "pos": "noun", "gloss_en": "dog"},
        {"surface": "が", "reading": "が", "lemma": "が", "lemma_reading": "が",
         "pos": "particle", "gloss_en": "subj", "function_word": True},
        {"surface": "走る", "reading": "はしる", "lemma": "走る",
         "lemma_reading": "はしる", "pos": "verb", "gloss_en": "run"},
        {"surface": "。", "pos": "punct", "gloss_en": ""}], "meta": {}}
    row = content_pool.store(s, env, "test_kind", "ja", arbiter=stub_arbiter)
    s.commit()
    s.expire_all()
    fresh = s.get(Content, row.id)
    assert fresh.envelope["tokens"][0]["lexeme_id"] is not None
    assert fresh.envelope["tokens"][2]["lexeme_id"] is not None


def test_explain_trail(db_session, stub_arbiter):
    s = db_session
    tok = {"surface": "鳥", "reading": "とり", "lemma": "鳥",
           "lemma_reading": "とり", "pos": "noun", "gloss_en": "bird"}
    lex_id = identity.resolve_token(s, "ja", tok, stub_arbiter)
    evidence.post(s, user=1, language="ja", item_type="lexeme", item_id=lex_id,
                  channel="read_kanji_ctx", signal="reveal_click", activity="chat")
    s.commit()
    trail = evidence.explain(s, 1, "lexeme", lex_id)
    assert trail["trail"][0]["signal"] == "reveal_click"
    assert "read_kanji_ctx" in trail["beliefs"]
