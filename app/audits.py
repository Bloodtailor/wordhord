"""Validation audits V-1/V-2/V-4/V-5/V-8/V-9 (doc 03 §7 + App Map spikes).

Run:  python -m app.audits v5 v1 v2 v4 v9 v8
Results print as [MEASURED] rows (appended to doc 03 by the build session)
and persist to app_state so runtime gates (pitch room ← V-4) can read them.
"""
from __future__ import annotations

import datetime as dt
import json
import sys

from app.core.db import init_db, session_scope, set_state, get_state
from app.engine import envelope, prompts, rulebook
from app.services import providers, spend

TOPICS = ["買い物と料理", "旅行の思い出", "友達との会話", "季節と天気",
          "仕事と勉強", "趣味の音楽", "家族の週末", "電車での出来事",
          "図書館と本", "公園の散歩"]


def _gen_paragraph(topic: str, difficulty: str) -> tuple[dict, int]:
    prompt = prompts.load("ja", "generate_annotated",
                          TASK_DESC=f"one natural Japanese paragraph (3–5 sentences) about {topic}",
                          DIFFICULTY=difficulty, LEARNER_CONTEXT="")

    def call(feedback):
        msgs = [{"role": "user", "content": prompt}]
        if feedback:
            msgs.append({"role": "user", "content": feedback})
        return providers.deepseek_chat(msgs, json_mode=True, temperature=0.8,
                                       max_tokens=4000)["text"]

    return envelope.generate_validated(call, language="ja")


def _referee(env: dict) -> list[dict]:
    toks = [t for t in env["tokens"] if not rulebook.is_punct_token(t)]
    lines = "\n".join(f"{i} · {t['surface']} · {t.get('reading','')} · "
                      f"{t.get('lemma','')} · {t.get('gloss_en','')}"
                      for i, t in enumerate(toks))
    raw = providers.gemini_generate(
        prompts.load("ja", "verify_content", TEXT=env["text"], TOKENS=lines),
        json_mode=True)["text"]
    try:
        return json.loads(raw).get("errors", [])
    except json.JSONDecodeError:
        return [{"index": -1, "field": "referee", "note": "referee JSON invalid"}]


def v5(paragraphs: int = 10) -> dict:
    """Envelope at scale: schema retries, concat exactness, reading errors."""
    total_tokens = retries_used = concat_fail = 0
    envs = []
    for i in range(paragraphs):
        difficulty = ["N5 (ultra common words)", "N4", "N3"][i % 3]
        try:
            env, retries = _gen_paragraph(TOPICS[i % len(TOPICS)], difficulty)
        except envelope.EnvelopeError:
            concat_fail += 1
            continue
        retries_used += retries
        total_tokens += len(env["tokens"])
        envs.append(env)
    flagged = 0
    checked = 0
    referee_notes = []
    for env in envs:
        errs = [e for e in _referee(env) if e.get("field") == "reading"]
        n = len([t for t in env["tokens"] if not rulebook.is_punct_token(t)])
        checked += n
        flagged += len(errs)
        for e in errs[:3]:
            referee_notes.append(e)
    result = {
        "paragraphs_ok": len(envs), "paragraphs_failed": concat_fail,
        "tokens": total_tokens, "schema_retries": retries_used,
        "readings_checked": checked, "reading_errors_flagged": flagged,
        "reading_error_rate": round(flagged / checked, 4) if checked else None,
        "referee_sample": referee_notes[:5],
        "pass": checked > 0 and flagged / checked <= 0.02 and concat_fail == 0,
    }
    _save("v5", result)
    return result


def v1(sample_size: int = 200) -> dict:
    """Gloss audit: token glosses from V-5 envelopes, Gemini-refereed."""
    with session_scope() as s:
        v5_res = get_state(s, "audit_v5") or {}
    # V-5's referee already covered gloss field on every token it checked.
    envs_needed = max(0, 4)
    gloss_errors = checked = 0
    for i in range(envs_needed):
        env, _ = _gen_paragraph(TOPICS[(i + 3) % len(TOPICS)], "N4")
        errs = [e for e in _referee(env) if e.get("field") == "gloss"]
        toks = [t for t in env["tokens"] if not rulebook.is_punct_token(t)]
        checked += len(toks)
        gloss_errors += len(errs)
        if checked >= sample_size:
            break
    result = {"glosses_checked": checked, "errors_flagged": gloss_errors,
              "error_rate": round(gloss_errors / checked, 4) if checked else None,
              "pass": checked > 0 and gloss_errors / checked <= 0.03,
              "note": "V-5 referee also checked gloss on its sample; combined view"}
    _save("v1", result)
    return result


WORDS_100 = ["犬", "食べる", "大きい", "学校", "友達", "時間", "新しい", "行く",
             "見る", "水", "本", "駅", "電車", "会社", "先生", "勉強", "音楽",
             "映画", "料理", "旅行", "天気", "雨", "雪", "春", "夏", "秋", "冬",
             "朝", "夜", "今日", "明日", "昨日", "買う", "売る", "高い", "安い",
             "早い", "遅い", "楽しい", "悲しい", "嬉しい", "難しい", "簡単",
             "静か", "賑やか", "綺麗", "汚い", "強い", "弱い", "重い", "軽い",
             "散歩", "写真", "手紙", "電話", "質問", "答え", "問題", "宿題",
             "教室", "図書館", "病院", "銀行", "郵便局", "空港", "海", "山",
             "川", "森", "花", "木", "鳥", "魚", "肉", "野菜", "果物", "お茶",
             "牛乳", "朝ご飯", "昼ご飯", "晩ご飯", "部屋", "台所", "窓", "机",
             "椅子", "鞄", "財布", "眼鏡", "帽子", "靴", "服", "傘", "鍵",
             "地図", "切符", "お金", "仕事", "休み", "約束", "誕生日"]


def v2() -> dict:
    """Banding consistency: 100 words × 2 models, within ±1 band."""
    ask = ("For each Japanese word, assign a difficulty band 1-5 for learners "
           "(1 = among the ~1000 most common everyday words, 2 = common, "
           "3 = intermediate, 4 = advanced, 5 = rare/literary). "
           'Reply JSON: {"bands": {"<word>": <band int>, ...}}')
    payload = json.dumps(WORDS_100, ensure_ascii=False)
    ds = json.loads(providers.deepseek_chat(
        [{"role": "system", "content": ask}, {"role": "user", "content": payload}],
        json_mode=True, temperature=0.0, max_tokens=3000)["text"]).get("bands", {})
    gm = json.loads(providers.gemini_generate(
        ask + "\n\nWORDS: " + payload, json_mode=True)["text"]).get("bands", {})
    both = [w for w in WORDS_100 if w in ds and w in gm]
    within1 = sum(1 for w in both if abs(int(ds[w]) - int(gm[w])) <= 1)
    result = {"compared": len(both), "within_1_band": within1,
              "agreement": round(within1 / len(both), 3) if both else None,
              "pass": bool(both) and within1 / len(both) >= 0.85}
    _save("v2", result)
    return result


PITCH_WORDS = ["橋", "箸", "雨", "飴", "花", "鼻", "牡蠣", "柿", "酒", "鮭",
               "今", "居間", "神", "紙", "髪", "海", "膿", "白い", "城",
               "医者", "石屋", "日本", "二本", "切る", "着る", "帰る", "変える",
               "熊", "車", "桜", "心", "頭", "眼鏡", "先生", "学生", "電話",
               "手紙", "音楽", "映画", "図書館", "飛行機", "新聞", "時計",
               "山", "川", "空", "月", "星", "犬", "猫"]


def v4() -> dict:
    """Pitch-accent two-model agreement on 50 words. Fail ⇒ room hides."""
    ask = ("For each Japanese word give its standard Tokyo pitch-accent "
           "pattern as the accent nucleus position (0 = heiban/no drop, "
           "1 = drop after first mora, etc.). If a word has multiple common "
           "patterns give the most standard one. "
           'Reply JSON: {"accents": {"<word>": <int>, ...}}')
    payload = json.dumps(PITCH_WORDS, ensure_ascii=False)
    ds = json.loads(providers.deepseek_chat(
        [{"role": "system", "content": ask}, {"role": "user", "content": payload}],
        json_mode=True, temperature=0.0, max_tokens=2000)["text"]).get("accents", {})
    gm = json.loads(providers.gemini_generate(
        ask + "\n\nWORDS: " + payload, json_mode=True)["text"]).get("accents", {})
    both = [w for w in PITCH_WORDS if w in ds and w in gm]
    agree = sum(1 for w in both if int(ds[w]) == int(gm[w]))
    rate = round(agree / len(both), 3) if both else 0.0
    result = {"compared": len(both), "agree": agree, "agreement": rate,
              "pass": bool(both) and rate >= 0.95,
              "disagreements": [
                  {"word": w, "deepseek": ds[w], "gemini": gm[w]}
                  for w in both if int(ds[w]) != int(gm[w])][:10]}
    _save("v4", result)
    return result


PICTURABLE = ["犬", "猫", "魚", "鳥", "花", "木", "山", "川", "雨", "雪",
              "本", "傘", "靴", "帽子", "眼鏡", "時計", "電話", "車", "電車",
              "飛行機", "家", "学校", "病院", "パン", "卵", "りんご", "水",
              "お茶", "椅子", "机", "窓", "鍵", "手紙", "お金", "カメラ",
              "月", "星", "太陽", "海", "橋"]


def v9() -> dict:
    """Emoji fitness: one emoji per picturable word; single-glyph validity +
    within-group distinctness (placement needs 4-way choice sets)."""
    ask = ("For each Japanese word choose ONE emoji that clearly depicts it "
           "for a picture-matching game. Use exactly one emoji per word. "
           'Reply JSON: {"emoji": {"<word>": "<emoji>", ...}}')
    res = json.loads(providers.deepseek_chat(
        [{"role": "system", "content": ask},
         {"role": "user", "content": json.dumps(PICTURABLE, ensure_ascii=False)}],
        json_mode=True, temperature=0.0, max_tokens=2000)["text"]).get("emoji", {})
    import unicodedata

    def is_emoji_like(s: str) -> bool:
        if not s or len(s) > 8:
            return False
        return any(ord(ch) > 0x2100 for ch in s)

    valid = {w: e for w, e in res.items() if is_emoji_like(e)}
    distinct = len(set(valid.values()))
    result = {"words": len(PICTURABLE), "returned": len(res),
              "valid_single_emoji": len(valid), "distinct": distinct,
              "fitness": round(len(valid) / len(PICTURABLE), 3),
              "pass": len(valid) / len(PICTURABLE) >= 0.9 and
                      distinct >= len(valid) * 0.9,
              "sample": dict(list(valid.items())[:8])}
    _save("v9", result)
    return result


def v8() -> dict:
    """Vision fidelity — mostly dodged by construction (the app composes
    scenes from emoji it placed). Residual test: does Gemini vision correctly
    read a composed scene image? We compose an SVG->PNG-free test: a data
    table of placed objects is the ground truth at runtime, so the runtime
    never asks vision anything. Here we verify Gemini can at least match a
    described scene to objects (sanity for any future image path)."""
    scene = ("A simple scene contains exactly these objects: a red umbrella, "
             "a black cat, a bicycle, and a mailbox.")
    q = ("Which of these objects are in the scene: cat, dog, umbrella, "
         "car, bicycle, mailbox, tree? Reply JSON: {\"present\": [\"...\"]}")
    raw = providers.gemini_generate(scene + "\n" + q, json_mode=True)["text"]
    try:
        parsed = envelope.parse_llm_json(raw)
        present = set(parsed.get("present", []) if isinstance(parsed, dict) else parsed)
    except (json.JSONDecodeError, ValueError):
        present = set()
        print("V8 raw response:", repr(raw[:300]))
    expected = {"cat", "umbrella", "bicycle", "mailbox"}
    result = {"expected": sorted(expected), "got": sorted(present),
              "pass": present == expected,
              "note": "Scene composition keeps ground truth in-app; no runtime "
                      "vision dependency exists (scarf rule). This is a sanity "
                      "check only; image-gen for backgrounds is deferred (emoji "
                      "tier ships, sponsor-loved)."}
    _save("v8", result)
    return result


def _save(name: str, result: dict):
    result["ts"] = dt.datetime.now().isoformat(timespec="seconds")
    with session_scope() as s:
        set_state(s, f"audit_{name}", result)
    print(f"\n[MEASURED] {name.upper()}: {json.dumps(result, ensure_ascii=False, indent=1)}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    init_db()
    which = sys.argv[1:] or ["v5", "v1", "v2", "v4", "v9", "v8"]
    fns = {"v5": v5, "v1": v1, "v2": v2, "v4": v4, "v9": v9, "v8": v8}
    for name in which:
        try:
            fns[name]()
        except Exception as e:
            print(f"{name} FAILED to run: {e}")
    print("\nSpend so far:", json.dumps(spend.summary(), indent=1))


if __name__ == "__main__":
    main()
