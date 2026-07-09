"""Stage-2 plumbing spikes: SSE into the webview, mic getUserMedia.
The page runs its own tests and reports back; results land in app_state."""
from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, StreamingResponse

from app.core.db import get_state, session_scope, set_state

router = APIRouter()


@router.get("/api/health")
def health():
    return {"ok": True}


@router.get("/api/spike/sse")
async def spike_sse():
    async def gen():
        for i in range(20):
            yield f"data: {{\"i\": {i}, \"t\": {time.time()}}}\n\n"
            await asyncio.sleep(0.05)
        yield "data: [DONE]\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache",
                                      "X-Accel-Buffering": "no"})


@router.post("/api/spike/report")
async def spike_report(req: Request):
    body = await req.json()
    with session_scope() as s:
        res = get_state(s, "spike_results", {}) or {}
        res.update(body)
        set_state(s, "spike_results", res)
    return {"ok": True}


SPIKE_HTML = """<!doctype html><html><head><meta charset="utf-8">
<title>Wordhord plumbing spike</title></head>
<body style="font-family:sans-serif;background:#111;color:#eee">
<h2>Plumbing spike</h2><pre id="log"></pre>
<script>
const log = (m) => document.getElementById('log').textContent += m + "\\n";
const report = (data) => fetch('/api/spike/report', {method:'POST',
  headers:{'Content-Type':'application/json'}, body: JSON.stringify(data)});

// --- SSE: chunks must arrive spread over time (streaming, not buffered)
(function(){
  const times = [];
  const es = new EventSource('/api/spike/sse');
  es.onmessage = (e) => {
    if (e.data === '[DONE]') {
      es.close();
      const spread = times[times.length-1] - times[0];
      const verdict = {ok: times.length >= 20 && spread > 400,
                       chunks: times.length, spread_ms: Math.round(spread)};
      log('SSE: ' + JSON.stringify(verdict));
      report({sse: verdict});
    } else { times.push(performance.now()); }
  };
  es.onerror = () => { es.close(); report({sse: {ok:false, error:'eventsource error'}}); };
})();

// --- Mic: getUserMedia + 1s MediaRecorder capture
(async function(){
  const result = {ok:false};
  try {
    const t = setTimeout(() => { report({mic:{ok:false, error:'permission timeout'}}); }, 10000);
    const stream = await navigator.mediaDevices.getUserMedia({audio:true});
    const rec = new MediaRecorder(stream);
    const blobs = [];
    rec.ondataavailable = (e) => blobs.push(e.data);
    rec.onstop = () => {
      clearTimeout(t);
      const size = blobs.reduce((a,b)=>a+b.size,0);
      result.ok = size > 0;
      result.bytes = size;
      result.mime = rec.mimeType;
      log('MIC: ' + JSON.stringify(result));
      report({mic: result});
      stream.getTracks().forEach(tr=>tr.stop());
    };
    rec.start();
    setTimeout(()=>rec.stop(), 1200);
  } catch (err) {
    log('MIC error: ' + err);
    report({mic: {ok:false, error: String(err)}});
  }
})();
</script></body></html>"""


@router.get("/spike", response_class=HTMLResponse)
def spike_page():
    return SPIKE_HTML


@router.get("/dev/words", response_class=HTMLResponse)
def dev_words():
    """Stage-3 verification: fixture envelope through the REAL pipeline
    (identity resolution + decoration + word_services.js render)."""
    import json as _json
    from tests.test_stage1_spine import JA_ENV
    import copy
    from app.engine import envelope as eng_envelope
    from app.services import content_pool, words
    with session_scope() as s:
        env = eng_envelope.canonicalize(copy.deepcopy(JA_ENV), "ja")
        row = content_pool.store(s, env, "dev_sample", "ja",
                                 arbiter=lambda k, p: {"verdict": "match", "sense_index": 0})
        env = words.decorate_envelope(s, 1, env, "ja")
        payload = _json.dumps(env, ensure_ascii=False)
    return f"""<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="/static/app.css">
<script src="/static/word_services.js"></script></head>
<body style="padding:40px"><h2>Word Services dev check</h2>
<div id="sample" class="card"></div>
<script>
const env = {payload};
WS.renderEnvelope(document.getElementById('sample'), env,
  {{lang:'ja', activity:'dev', contextRef:'content:{row.id}'}});
</script></body></html>"""
