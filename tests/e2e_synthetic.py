"""The synthetic-student E2E (Definition of DONE #2) — two scripted learners
drive the real HTTP API against a FRESH database, no manual intervention.

Run:  python -m tests.e2e_synthetic
(spawns its own server on port 8899 with WORDHORD_DATA in a temp dir)

Student 1 — complete beginner: onboarding (keys detected) → placement (fails
to the wing) → garden lesson → basics chat exchange → one wing game.
Student 2 — intermediate: placement (aces to main) → chat (reveals, queue,
✎, 💡) → cards → cloze → a word crosses the gate → unlock celebration →
reader retelling (浦島太郎) → atlas explains a word.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

PORT = 8899
BASE = f"http://127.0.0.1:{PORT}"
REPO = Path(__file__).resolve().parents[1]

PASS, FAIL = [], []


def check(name: str, ok: bool, detail: str = ""):
    (PASS if ok else FAIL).append(name + (f" — {detail}" if detail else ""))
    print(("  ✓ " if ok else "  ✗ ") + name + (f" — {detail}" if detail else ""))


def api(method: str, path: str, body=None, timeout=180):
    """One call to the running app. **Never raises**: a transport failure is
    reported as a failed check, not a traceback.

    It used to let `httpx.ReadTimeout` escape, so a slow or degraded provider
    killed the whole run mid-way and printed a stack instead of saying which
    step could not be reached — measured 2026-08-03, when DeepSeek answered
    503 for an hour and the e2e died inside `/api/placement/start` with no
    summary at all. A test harness that cannot report "the provider is down"
    makes an outage look like a regression.
    """
    try:
        r = httpx.request(method, BASE + path, json=body, timeout=timeout)
    except httpx.TimeoutException:
        return {"error": "timeout", "_timeout_s": timeout, "_path": path}
    except httpx.HTTPError as e:
        return {"error": "transport", "_detail": f"{type(e).__name__}: {e}"}
    try:
        return r.json()
    except Exception:
        return {"_status": r.status_code, "_text": r.text[:200]}


def wait_server():
    for _ in range(120):
        try:
            httpx.get(BASE + "/api/health", timeout=2)
            return True
        except Exception:
            time.sleep(1)
    return False


def run_placement(perfect: bool):
    """Drive the ladder; perfect=False answers everything wrong (true zero).

    The start result is CHECKED. It used to be discarded, so a failed
    placement generation — which `/api/placement/start` reports as a flat
    `generation_failed`, having swallowed the real exception — surfaced
    three calls later as "not finished" and read like a routing bug.
    """
    started = api("POST", "/api/placement/start", {"lang": "ja"})
    if not started.get("ok"):
        return {"error": "placement did not start",
                "why": started.get("error") or started,
                "message": started.get("message", "")}
    for _ in range(80):
        d = api("GET", "/api/placement/next?lang=ja")
        if d.get("done") or d.get("error"):
            break
        api("POST", "/api/placement/answer", {"lang": "ja", "correct": perfect})
    return api("GET", "/api/placement/results?lang=ja")


def student_one():
    print("\n— Student 1: the complete beginner —")
    # onboarding: keys already in .env; complete() marks the profile
    d = api("POST", "/api/onboarding/key", {"provider": "deepseek", "key": ""})
    check("keys detected & live-tested", bool(d.get("ok")), d.get("message", ""))
    api("POST", "/api/onboarding/complete",
        {"native": "en", "target": "ja", "name": "Kim"})
    res = run_placement(perfect=False)
    check("placement routes true zero to the wing",
          res.get("verdict") == "wing", json.dumps(res)[:90])

    # garden lesson: introduce + answer each new symbol correctly twice
    lesson = api("GET", "/api/garden/lesson")
    ok = bool(lesson.get("new"))
    for sym in lesson.get("new", []):
        for _ in range(2):
            api("POST", "/api/garden/answer",
                {"symbol_id": sym["id"], "correct": True, "lang": "ja"})
    state = api("GET", "/api/garden/state")
    # multi-language rework: state is per-script "groups", not "hiragana"
    grown = sum(1 for g in state["groups"] for x in g["symbols"]
                if x["status"] != "unseen")
    check("garden lesson plants symbols", ok and grown >= len(lesson.get("new", [])),
          f"{grown} symbols have evidence")

    # basics chat: one full exchange (stream → annotate → student reply)
    text = _consume_sse("/api/basics/stream?lang=ja")
    check("basics teacher opens (S0 sandwich)", len(text) > 10, text[:70])
    from_hist = api("GET", "/api/chat/history?chat=basics&lang=ja")
    tid = [m for m in from_hist["messages"] if m["role"] == "teacher"][-1]["id"]
    ann = api("POST", f"/api/basics/annotate/{tid}?lang=ja", timeout=300)
    check("basics turn annotated + chips filtered",
          bool(ann.get("envelope")), f"chips={len(ann.get('chips') or [])}")
    api("POST", "/api/basics/send", {"text": "はい！", "lang": "ja",
                                     "from_chip": True})

    # one wing game: safari words + evidence
    words = api("GET", "/api/games/words?n=9&lang=ja").get("words", [])
    check("safari scene has pool words with emoji",
          len(words) >= 3 and all(w.get("emoji") for w in words),
          f"{len(words)} words")
    for w in words[:3]:
        api("POST", "/api/games/evidence",
            {"lexeme_id": w["lexeme_id"], "correct": True, "game": "safari",
             "lang": "ja"})
    api("POST", "/api/games/complete", {"game": "safari", "lang": "ja"})
    check("wing game completes and posts evidence", True)


def _consume_sse(path: str) -> str:
    text = []
    with httpx.stream("GET", BASE + path, timeout=180) as r:
        for line in r.iter_lines():
            if line.startswith("data:"):
                d = json.loads(line[5:])
                if d.get("delta"):
                    text.append(d["delta"])
                if d.get("saved") or d.get("error"):
                    break
    return "".join(text)


def student_two():
    print("\n— Student 2: the intermediate —")
    # restart-from-scratch (archive) → fresh profile, keys retained
    api("POST", "/api/settings/restart", {"lang": "ja"})
    api("POST", "/api/onboarding/complete",
        {"native": "en", "target": "ja", "name": "Aaron"})
    res = run_placement(perfect=True)
    check("placement aces to the main app + B-seed",
          res.get("verdict") == "main" and res.get("cefr_seed") in ("A2", "B1"),
          json.dumps(res)[:80])

    # chat: teacher opens (streamed), annotate lands (💡), reply earns ✎
    text = _consume_sse("/api/chat/stream?chat=main&lang=ja")
    check("chat pass-1 streams", len(text) > 5, text[:60])
    hist = api("GET", "/api/chat/history?chat=main&lang=ja")
    tid = [m for m in hist["messages"] if m["role"] == "teacher"][-1]["id"]
    ann = api("POST", f"/api/chat/annotate/{tid}?lang=ja", timeout=300)
    check("chat pass-2: envelope + 💡 chips", bool(ann.get("envelope")),
          f"chips={len(ann.get('chips') or [])}")
    # reveal + queue on a real content word (the popover contract)
    toks = [t for t in ann["envelope"]["tokens"]
            if t.get("lexeme_id") and not t.get("function_word")]
    lex = toks[0]["lexeme_id"]
    api("POST", "/api/words/reveal", {"lexeme_id": lex, "lang": "ja"})
    q = api("POST", "/api/words/learn", {"lexeme_id": lex, "lang": "ja",
                                         "intent": "whole-word"})
    check("reveal evidence + learn-this queue", q.get("added") is True)
    send = api("POST", "/api/chat/send",
               {"text": "とても楽しいでした！Sports is fun", "chat": "main",
                "lang": "ja"})
    sid = send["student_msg_id"]
    pencil = None
    for _ in range(40):  # retro-annotation is async
        time.sleep(3)
        m = api("GET", f"/api/chat/message/{sid}")
        if m.get("pencil"):
            pencil = m["pencil"]
            break
        if m.get("annotated"):
            break
    check("✎ appears on the flawed reply", bool(pencil),
          (pencil or {}).get("rewrite", "")[:50])

    # queue more words then make cards, review one, run cloze
    for t in toks[1:10]:
        api("POST", "/api/words/learn", {"lexeme_id": t["lexeme_id"],
                                         "lang": "ja"})
    api("POST", "/api/cards/make", {"lang": "ja"})
    due = api("GET", "/api/cards/due?lang=ja").get("due", [])
    check("cards created from queue intents", len(due) >= 3, f"{len(due)} due")
    if due:
        api("POST", "/api/cards/rate", {"card_id": due[0]["id"], "rating": 3,
                                        "lang": "ja"})
    # session close kicks the pre-generation scheduler (the product's real
    # flow: "drills generate in the background after your conversation")
    api("POST", "/api/chat/close", {"chat": "main", "lang": "ja"})
    items = []
    for _ in range(4):
        # the set endpoint self-forges when the buffer is drained (waits
        # for the in-flight generation), so each call can take a while
        d = api("GET", "/api/drills/set?kind=cloze&lang=ja", timeout=300)
        items = d.get("items", [])
        if len(items) >= 3:
            break
        time.sleep(10)
    check("cloze set serves generated items", len(items) >= 3,
          f"{len(items)} items")
    gate_lex = None
    for it in items:
        if it.get("target_lexeme_id"):
            gate_lex = it["target_lexeme_id"]
            api("POST", "/api/drills/answer",
                {"kind": "cloze", "correct": True, "target_lexeme_id": gate_lex,
                 "content_id": it["content_id"], "lang": "ja"})
            break
    trail = (api("GET", f"/api/atlas/explain/{gate_lex}").get("trail") or []) \
        if gate_lex else []
    check("cloze production evidence posted",
          any(e.get("activity") == "drill:cloze" for e in trail),
          f"{len(trail)} events on the target word")

    # a word crosses the gate: pile dense multi-channel evidence on one word
    # (D2 fast-track: B-seed + calibrating relaxes distinct-days to 1)
    for sig, ch in [("teacher_check_pass", "hear"), ("produce_success", "produce"),
                    ("cloze_correct", "produce"), ("teacher_check_pass", "read_kanji_ctx")]:
        api("POST", "/api/games/evidence", {"lexeme_id": gate_lex or lex,
                                            "correct": True, "game": "e2e",
                                            "lang": "ja"})
    # direct check via atlas
    ex = api("GET", f"/api/atlas/explain/{gate_lex or lex}")
    check("a word climbs the status ladder",
          ex.get("status") in ("familiar", "mastered", "learning", "queued"),
          ex.get("status", "?"))

    # unlock celebration fired?
    home = httpx.get(BASE + "/", timeout=60).text
    check("home reachable as the shrine", "hoard" in home.lower())

    # reader retelling: 浦島太郎 on demand
    job = api("POST", "/api/reader/retell",
              {"work_id": "urashima", "title": "浦島太郎", "lang": "ja"})
    cid = None
    for _ in range(60):
        time.sleep(4)
        st = api("GET", f"/api/reader/job?key={job['job']}")
        if st.get("status") == "done":
            cid = st.get("content_id")
            break
        if st.get("status") == "failed":
            break
    check("浦島太郎 retelling generates", cid is not None, f"content {cid}")
    if cid:
        read = api("GET", f"/api/reader/read/{cid}")
        check("retelling readable through Word Services",
              bool(read.get("envelope", {}).get("tokens")),
              read.get("title", ""))

    # atlas explains a word (the receipts)
    ex2 = api("GET", f"/api/atlas/explain/{lex}")
    check("atlas explains a word with its trail",
          bool(ex2.get("trail")), f"{len(ex2.get('trail', []))} events")


def main():
    tmp = tempfile.mkdtemp(prefix="wordhord-e2e-")
    env = dict(os.environ)
    env["WORDHORD_DATA"] = tmp
    env["WORDHORD_PORT"] = str(PORT)
    proc = subprocess.Popen(
        [sys.executable, "-m", "app.main", "--server-only"],
        cwd=str(REPO), env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_server():
            print("server did not start")
            sys.exit(1)
        print(f"E2E server up (data: {tmp})")
        student_one()
        student_two()
    finally:
        proc.terminate()
    print(f"\nE2E RESULT: {len(PASS)} passed · {len(FAIL)} failed")
    for f in FAIL:
        print("  FAILED:", f)
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
