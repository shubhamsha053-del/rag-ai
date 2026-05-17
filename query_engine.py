# ==============================================================
#  query_engine_NEW.py  —  CLEAN VERSION
#  RAG + DuckDuckGo Fact-Check (NO API KEY NEEDED)
#  RENAME THIS FILE TO: query_engine.py
# ==============================================================

import os
import json
import pickle
import warnings
import subprocess
from urllib.parse import quote_plus
from html.parser import HTMLParser

warnings.filterwarnings("ignore")

import requests
import numpy as np
import faiss
from cryptography.fernet import Fernet

# ══════════════════════════════════════════════════════════════
#  CONFIG
# ══════════════════════════════════════════════════════════════
BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
INDEX_DIR  = os.path.join(BASE_DIR, "index_store")
KEY_FILE   = os.path.join(BASE_DIR, "secret.key")
VIDEOS_DIR = os.path.join(BASE_DIR, "videos")
VLC_PATH   = r"C:\Program Files\VideoLAN\VLC\vlc.exe"
OLLAMA_URL  = "http://localhost:11434"
EMBED_MODEL = "bge-m3"
LLM_MODEL   = "llama3.2"
TOP_K       = 3
MIN_SCORE   = 0.50

VERDICT_LABELS = {
    "TRUE":        "✅  TRUE",
    "MOSTLY TRUE": "🟡  MOSTLY TRUE",
    "MISLEADING":  "⚠️   MISLEADING",
    "PROPAGANDA":  "🚨  PROPAGANDA",
    "FAKE NEWS":   "❌  FAKE NEWS",
    "UNVERIFIED":  "❓  UNVERIFIED",
}

# ══════════════════════════════════════════════════════════════
#  HELPERS
# ══════════════════════════════════════════════════════════════
def to_timestamp(s):
    s = int(s)
    return f"{s//3600:02d}:{(s%3600)//60:02d}:{s%60:02d}"

def find_video_file(number):
    if not os.path.exists(VIDEOS_DIR):
        return ""
    for fn in os.listdir(VIDEOS_DIR):
        if f"#{number}" in fn or f"# {number}" in fn:
            return os.path.join(VIDEOS_DIR, fn)
    return ""

def make_file_link(path):
    return "file:///" + path.replace("\\", "/") if path else ""

def open_in_vlc(video_path, start_seconds):
    if not os.path.exists(VLC_PATH):
        print(f"  [VLC] Not found at {VLC_PATH}")
        return
    if not video_path or not os.path.exists(video_path):
        print(f"  [VLC] Video not found")
        return
    subprocess.Popen([VLC_PATH, video_path, f"--start-time={int(start_seconds)}", "--play-and-exit"])
    print(f"  [VLC] Opening at {to_timestamp(start_seconds)} ...")

# ══════════════════════════════════════════════════════════════
#  EMBEDDING
# ══════════════════════════════════════════════════════════════
def clean_text(text):
    text = text.encode("utf-8", errors="ignore").decode("utf-8")
    text = text.replace("\x00", "").strip()
    return " ".join(text.split())

def _try_embed(text, model):
    endpoints = [
        (f"{OLLAMA_URL}/api/embed",      {"model": model, "input": [text]}),
        (f"{OLLAMA_URL}/api/embeddings", {"model": model, "prompt": text}),
    ]
    last_err = "unknown"
    for url, body in endpoints:
        try:
            r = requests.post(url, json=body, timeout=60)
            if r.status_code == 500:
                last_err = r.text[:200]
                continue
            r.raise_for_status()
            data = r.json()
            raw  = (data.get("embeddings") or [None])[0] or data.get("embedding")
            if raw is None:
                last_err = "no embedding key"
                continue
            vec = np.array(raw, dtype=np.float32)
            if not np.isfinite(vec).all():
                last_err = "NaN in response"
                continue
            return raw
        except requests.exceptions.ConnectionError:
            print("[ERROR] Ollama not running. Run:  ollama serve")
            exit(1)
        except Exception as e:
            last_err = str(e)
    raise RuntimeError(last_err)

def embed_query(query):
    text = clean_text(query)
    plan = [
        (EMBED_MODEL,        text),
        (EMBED_MODEL,        text[:150]),
        ("nomic-embed-text", text),
        ("nomic-embed-text", text[:150]),
    ]
    for model, snippet in plan:
        if not snippet:
            continue
        if model != EMBED_MODEL:
            try:
                requests.post(f"{OLLAMA_URL}/api/pull", json={"name": model, "stream": False}, timeout=300)
            except Exception:
                pass
        try:
            raw = _try_embed(snippet, model)
            vec = np.array(raw, dtype=np.float32)
            if vec.shape[0] < 1024:
                vec = np.pad(vec, (0, 1024 - vec.shape[0]))
            elif vec.shape[0] > 1024:
                vec = vec[:1024]
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec /= norm
            if model != EMBED_MODEL or snippet != text:
                print(f"  [INFO] Embedded with model={model}, chars={len(snippet)}")
            return vec.reshape(1, -1)
        except RuntimeError as e:
            print(f"  [WARN] {model}/{len(snippet)}chars failed: {e}")
    print("[ERROR] All embedding attempts failed.")
    exit(1)

# ══════════════════════════════════════════════════════════════
#  FAISS SEARCH
# ══════════════════════════════════════════════════════════════
def load_resources():
    for path in [
        os.path.join(INDEX_DIR, "video.index"),
        os.path.join(INDEX_DIR, "encrypted_embeddings.pkl"),
        os.path.join(INDEX_DIR, "metadata.json"),
        KEY_FILE,
    ]:
        if not os.path.exists(path):
            print(f"[ERROR] Missing: {path} — run python read_chunks.py first.")
            exit(1)
    index = faiss.read_index(os.path.join(INDEX_DIR, "video.index"))
    with open(os.path.join(INDEX_DIR, "encrypted_embeddings.pkl"), "rb") as f:
        enc = pickle.load(f)
    with open(os.path.join(INDEX_DIR, "metadata.json"), "r", encoding="utf-8") as f:
        meta = json.load(f)["chunks"]
    with open(KEY_FILE, "rb") as f:
        fernet = Fernet(f.read())
    return index, enc, meta, fernet

def search_faiss(query, index, enc, meta, fernet):
    q_vec = embed_query(query)
    distances, indices = index.search(q_vec, TOP_K)
    results = []
    rank = 1
    for dist, idx in zip(distances[0], indices[0]):
        if idx == -1:
            continue
        score = round(float(dist), 4)
        if score < MIN_SCORE:
            print(f"  [INFO] Skipping chunk score={score} (below {MIN_SCORE})")
            continue
        fernet.decrypt(enc[idx])
        chunk     = meta[idx]
        number    = chunk.get("number", "?")
        start_sec = chunk.get("start", 0.0)
        vpath     = find_video_file(number)
        results.append({
            "rank":       rank,
            "score":      score,
            "number":     number,
            "title":      chunk.get("title", ""),
            "text":       chunk.get("text", ""),
            "start":      start_sec,
            "end":        chunk.get("end", 0.0),
            "start_ts":   to_timestamp(start_sec),
            "end_ts":     to_timestamp(chunk.get("end", 0.0)),
            "source":     chunk.get("source_file", ""),
            "video_path": vpath,
            "file_link":  make_file_link(vpath),
        })
        rank += 1
    if not results:
        print("  [INFO] No segments above score threshold — using web+LLM only.")
    return results

# ══════════════════════════════════════════════════════════════
#  DUCKDUCKGO WEB SEARCH  (FREE — NO API KEY)
# ══════════════════════════════════════════════════════════════
class _DDGParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self._cur = {}
        self._in_title = self._in_snip = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        cls   = attrs.get("class", "")
        if tag == "a" and "result__a" in cls:
            self._cur = {"title": "", "link": attrs.get("href", ""), "snippet": ""}
            self._in_title = True
        if tag == "a" and "result__snippet" in cls:
            self._in_snip = True

    def handle_data(self, data):
        if self._in_title: self._cur["title"]   += data
        if self._in_snip:  self._cur["snippet"] += data

    def handle_endtag(self, tag):
        if tag == "a" and self._in_title:
            self._in_title = False
            if self._cur.get("title"):
                self.results.append(dict(self._cur))
        if tag == "a" and self._in_snip:
            self._in_snip = False

def web_search(query, num=5):
    """
    Multi-source web search:
    1. DuckDuckGo HTML — Indian fact-check sites
    2. DuckDuckGo HTML — general search
    3. DuckDuckGo Instant Answer API
    4. Wikipedia summary (always works)
    """
    short_q = query.split(".")[0].split("?")[0].strip()[:120]
    print(f"  [INFO] Web search: '{short_q}'")

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    results = []

    # Attempt 1 — DDG HTML fact-check sites
    try:
        sq = f"{short_q} fact check altnews boomlive factly"
        r  = requests.get(
            f"https://html.duckduckgo.com/html/?q={quote_plus(sq)}",
            headers=headers, timeout=15
        )
        if r.status_code == 200:
            p = _DDGParser()
            p.feed(r.text)
            results = p.results[:num]
            if results:
                print(f"  [INFO] DDG fact-check: {len(results)} results.")
    except Exception as e:
        print(f"  [WARN] DDG attempt 1: {e}")

    # Attempt 2 — DDG HTML general
    if not results:
        try:
            sq = f"{short_q} India news truth 2024 2025"
            r  = requests.get(
                f"https://html.duckduckgo.com/html/?q={quote_plus(sq)}",
                headers=headers, timeout=15
            )
            if r.status_code == 200:
                p = _DDGParser()
                p.feed(r.text)
                results = p.results[:num]
                if results:
                    print(f"  [INFO] DDG general: {len(results)} results.")
        except Exception as e:
            print(f"  [WARN] DDG attempt 2: {e}")

    # Attempt 3 — DDG Instant Answer API
    if not results:
        try:
            url  = f"https://api.duckduckgo.com/?q={quote_plus(short_q)}&format=json&no_html=1&skip_disambig=1"
            r    = requests.get(url, timeout=10)
            data = r.json()
            if data.get("AbstractText"):
                results.append({
                    "title":   data.get("Heading", short_q),
                    "snippet": data["AbstractText"][:400],
                    "link":    data.get("AbstractURL", ""),
                })
            for t in data.get("RelatedTopics", [])[:3]:
                if isinstance(t, dict) and t.get("Text"):
                    results.append({
                        "title":   t["Text"][:80],
                        "snippet": t["Text"][:300],
                        "link":    t.get("FirstURL", ""),
                    })
            if results:
                print(f"  [INFO] DDG instant: {len(results)} results.")
        except Exception as e:
            print(f"  [WARN] DDG instant: {e}")

    # Attempt 4 — Wikipedia REST API (always works, no key needed)
    if not results:
        try:
            wiki_q = short_q[:60].replace(" ", "_")
            r = requests.get(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote_plus(wiki_q)}",
                timeout=10
            )
            if r.status_code == 200:
                data = r.json()
                if data.get("extract"):
                    results.append({
                        "title":   data.get("title", short_q),
                        "snippet": data["extract"][:400],
                        "link":    data.get("content_urls", {}).get("desktop", {}).get("page", ""),
                    })
                    print(f"  [INFO] Wikipedia: 1 result.")
        except Exception as e:
            print(f"  [WARN] Wikipedia: {e}")

    if not results:
        print("  [WARN] All web searches failed — LLM knowledge only.")

    return results[:num]

# ══════════════════════════════════════════════════════════════
#  LLM VERDICT
# ══════════════════════════════════════════════════════════════
PROMPT = """You are a senior fact-checker and analyst. You cover Indian politics, global finance, geopolitics, and technology.

USER QUERY: {query}

VIDEO TRANSCRIPT (RAG index result):
{video_ctx}

REAL-WORLD WEB SOURCES:
{web_ctx}

━━━ STRICT RULES ━━━
1. SIR = Special Intensive Revision (voter list update by Election Commission of India)
2. If video says "NOT FOUND IN INDEX" — skip video section entirely
3. If web sources are empty — use your own training knowledge up to your cutoff. State "Based on LLM knowledge"
4. Use SPECIFIC facts, numbers, dates. Never be vague like "no evidence found"
5. If the claim is about something REAL (e.g. Iran digital yuan, voter deletions) — research it from your knowledge
6. NEVER say "no information found" when you actually know about the topic
7. Do NOT fabricate quotes or URLs

━━━ RESPOND IN THIS EXACT FORMAT ━━━

VERDICT: [TRUE / MOSTLY TRUE / MISLEADING / PROPAGANDA / FAKE NEWS / UNVERIFIED]

TOPIC EXPLAINED:
(1-2 sentences — what is this story about)

WHAT THE VIDEO CLAIMS:
- (specific claim from transcript)
- (write "No relevant video in index" if empty)

WHAT IS ACTUALLY TRUE:
- (use your knowledge OR web sources — be specific with facts/numbers/dates)
- (e.g. "Iran has been using barter trade and yuan settlements since 2023 per SWIFT exclusion")
- (minimum 2-3 real facts)

DISCREPANCIES (video vs reality):
- (be specific — "video says X but reality is Y")
- (write "Claims are accurate" if no issues)

MANIPULATION TECHNIQUES:
- (cherry-picking / fear-mongering / false stats / emotional language / out-of-context)
- (write "None detected" if clean)

VERDICT REASON:
(2-3 sentences — WHY this verdict, with specific evidence cited)

SOURCES:
{source_lines}

CONFIDENCE: [High / Medium / Low] — (reason in one sentence)
"""

def run_llm_verdict(query, video_results, web_results):
    video_ctx = "\n\n".join(
        f"[Video #{r['number']} | {r['title']} | {r['start_ts']}→{r['end_ts']}]\n{r['text']}"
        for r in video_results
    ) if video_results else "NOT FOUND IN INDEX"

    web_ctx = "\n\n".join(
        f"[Source {i}] {w['title']}\n{w['snippet']}"
        for i, w in enumerate(web_results, 1)
    ) if web_results else "No web sources found — use LLM knowledge."

    source_lines = "\n".join(
        f"- [{i}] {w['title']} — {w['link']}"
        for i, w in enumerate(web_results, 1)
    ) if web_results else "- No sources"

    try:
        r = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={"model": LLM_MODEL, "prompt": PROMPT.format(
                query=query, video_ctx=video_ctx,
                web_ctx=web_ctx, source_lines=source_lines
            ), "stream": False, "options": {"temperature": 0.1, "num_predict": 1500}},
            timeout=180,
        )
        r.raise_for_status()
        text = r.json().get("response", "No response.")
    except Exception as e:
        text = f"[ERROR] {e}"

    verdict = "UNVERIFIED"
    for key in ["FAKE NEWS", "PROPAGANDA", "MISLEADING", "MOSTLY TRUE", "TRUE"]:
        if key in text.upper():
            verdict = key
            break

    return {"raw": text, "verdict": verdict, "label": VERDICT_LABELS.get(verdict, "❓  UNVERIFIED")}

# ══════════════════════════════════════════════════════════════
#  PIPELINE
# ══════════════════════════════════════════════════════════════
def query_pipeline(query):
    print(f"\n{'='*60}\n  QUERY: {query[:80]}\n{'='*60}")

    print("\n[1/3] Searching video transcripts (FAISS)...")
    index, enc, meta, fernet = load_resources()
    video_results = search_faiss(query, index, enc, meta, fernet)
    print(f"  → {len(video_results)} segments matched.")

    print("\n[2/3] Searching web (DuckDuckGo — no API key)...")
    web_results = web_search(query)
    print(f"  → {len(web_results)} web sources.")

    print("\n[3/3] Fact-check analysis (llama3.2)...")
    result = run_llm_verdict(query, video_results, web_results)
    print(f"  → Verdict: {result['label']}")

    return {
        "answer": result["raw"], "verdict": result["verdict"],
        "verdict_label": result["label"],
        "results": video_results, "web_sources": web_results,
    }

# ══════════════════════════════════════════════════════════════
#  TERMINAL
# ══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    print("="*60)
    print("  RAG FACT-CHECK ENGINE  |  DuckDuckGo + llama3.2  |  FREE")
    print("="*60)

    try:
        requests.get(OLLAMA_URL, timeout=3)
        print("[OK] Ollama running.")
    except Exception:
        print("[ERROR] Ollama not running! Run:  ollama serve")
        exit(1)

    if not os.path.exists(os.path.join(INDEX_DIR, "video.index")):
        print("[ERROR] No FAISS index. Run:  python read_chunks.py")
        exit(1)

    print("[OK] FAISS index found.")
    print("[OK] DuckDuckGo ready (no API key needed).")
    print("\nType your question. Type 'exit' to quit.\n")

    while True:
        print("-"*60)
        query = input("Your question: ").strip()
        if query.lower() in ("exit", "quit", "q", ""):
            print("Goodbye!")
            break

        out = query_pipeline(query)

        print(f"\n{'='*60}")
        print(f"  VERDICT:  {out['verdict_label']}")
        print(f"{'='*60}")
        print(out["answer"])

        if out["web_sources"]:
            print(f"\n{'─'*60}\n  WEB SOURCES:\n{'─'*60}")
            for i, w in enumerate(out["web_sources"], 1):
                print(f"  [{i}] {w['title']}")
                if w.get("link"):
                    print(f"       {w['link']}")

        if out["results"]:
            best = out["results"][0]
            print(f"\n{'─'*60}")
            print(f"  BEST MATCHING VIDEO SEGMENT:")
            print(f"{'─'*60}")
            print(f"  Score : {best['score']}")
            print(f"  Video : #{best['number']} — {best['title'][:60]}")
            print(f"  Time  : {best['start_ts']} → {best['end_ts']}")
            print(f"  Text  : {best['text'][:200]}")
            if best["file_link"]:
                print(f"  Link  : {best['file_link']}")

        print()
        if out["results"] and input("Open in VLC? (y/n): ").strip().lower() == "y":
            open_in_vlc(out["results"][0]["video_path"], out["results"][0]["start"])
        print()