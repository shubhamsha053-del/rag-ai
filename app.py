# ==============================================================
#  app.py  —  RAG Video Feed Security Dashboard
#  FINAL VERSION — DuckDuckGo Fact-Check, No API Key Needed
#
#  RUN:
#    streamlit run app.py --server.address 0.0.0.0 --server.port 8501
# ==============================================================

import streamlit as st
import os, json, glob, requests, subprocess

st.set_page_config(page_title="RAG Video Security", page_icon="🔐", layout="wide")

st.markdown("""
<style>
.stApp { background-color: #0f1117; }
div[data-testid="metric-container"] {
    background:#1e2130; border:1px solid #2d3748;
    border-radius:10px; padding:12px;
}
.verdict-box {
    border-radius:12px; padding:18px 24px; margin:12px 0;
    font-size:1.2rem; font-weight:700; letter-spacing:0.5px;
}
.v-green  { background:#0d2b1a; border:2px solid #22c55e; color:#22c55e; }
.v-yellow { background:#2b2200; border:2px solid #eab308; color:#eab308; }
.v-orange { background:#2b1500; border:2px solid #f97316; color:#f97316; }
.v-red    { background:#2b0000; border:2px solid #ef4444; color:#ef4444; }
.v-gray   { background:#1a1a1a; border:2px solid #6b7280; color:#9ca3af; }
.web-src  {
    background:#1e2130; border-left:3px solid #3b82f6;
    padding:10px 14px; margin:6px 0; border-radius:4px; font-size:0.88rem;
}
.seg-box  {
    background:#1a1f2e; border:1px solid #2d3748;
    border-radius:8px; padding:14px; margin:8px 0;
}
</style>
""", unsafe_allow_html=True)

OLLAMA_URL = "http://localhost:11434"
VERDICT_COLOR = {
    "TRUE":        "green",
    "MOSTLY TRUE": "yellow",
    "MISLEADING":  "orange",
    "PROPAGANDA":  "red",
    "FAKE NEWS":   "red",
    "UNVERIFIED":  "gray",
}

def ollama_running():
    try:
        requests.get(OLLAMA_URL, timeout=2)
        return True
    except:
        return False

# ── Sidebar ──────────────────────────────────────────────────
with st.sidebar:
    st.title("🔐 RAG Video Security")
    st.markdown("---")
    phase = st.radio("Navigate:", [
        "📊  Dashboard",
        "📥  Step 1 — Videos to MP3",
        "🎙️  Step 2 — Whisper Transcribe",
        "🔒  Step 3 — Build Vector Store",
        "🤖  Step 4 — Query & Fact-Check",
    ])
    st.markdown("---")
    st.markdown("**Status:**")
    st.write("Ollama  :", "✅ running" if ollama_running()                            else "❌ off")
    st.write("Videos  :", "✅" if glob.glob("videos/*")                               else "❌ none")
    st.write("Audios  :", "✅" if glob.glob("audios/*.mp3")                           else "❌ none")
    st.write("JSONs   :", "✅" if glob.glob("jsons/*.json")                           else "❌ none")
    st.write("Index   :", "✅" if os.path.exists("index_store/video.index")           else "❌ none")
    st.write("Key     :", "✅" if os.path.exists("secret.key")                        else "❌ none")
    st.write("Web     :", "✅ DuckDuckGo (free)")
    st.markdown("---")
    st.markdown("""**Stack:**
- 🎙️ Whisper large-v2
- 🔢 Ollama bge-m3
- 🔒 Fernet AES-128
- 🗄️ FAISS
- 🌐 DuckDuckGo (free)
- 🤖 Ollama llama3.2""")


# ════════════════════════════════════════════════════════════
#  DASHBOARD
# ════════════════════════════════════════════════════════════
if "Dashboard" in phase:
    st.title("🔐 RAG Video Feed Security")
    st.caption("Hindi Videos → Whisper → bge-m3 → Fernet AES → FAISS → DuckDuckGo → llama3.2 | 100% FREE")
    st.divider()

    if not ollama_running():
        st.error("❌ Ollama not running! Open terminal and run:  `ollama serve`")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Videos",  len(glob.glob("videos/*")))
    c2.metric("MP3s",    len(glob.glob("audios/*.mp3")))
    c3.metric("JSONs",   len(glob.glob("jsons/*.json")))
    indexed = 0
    if os.path.exists("index_store/metadata.json"):
        with open("index_store/metadata.json", encoding="utf-8") as f:
            indexed = len(json.load(f).get("chunks", []))
    c4.metric("Chunks Indexed", indexed)

    st.divider()
    st.markdown("### Pipeline")
    cols = st.columns(5)
    cols[0].success("**Step 1**\nVideos→MP3")
    cols[1].success("**Step 2**\nMP3→JSON")
    cols[2].success("**Step 3**\nEmbed+Encrypt")
    cols[3].info("**Step 4**\nFact-Check")
    cols[4].success("**Web**\nDuckDuckGo ✅")

    if os.path.exists("index_store/metadata.json"):
        st.divider()
        st.markdown("### Indexed Videos")
        with open("index_store/metadata.json", encoding="utf-8") as f:
            meta = json.load(f)["chunks"]
        videos = {}
        for c in meta:
            n = c.get("number","?")
            if n not in videos:
                videos[n] = {"title": c.get("title",""), "chunks": 0}
            videos[n]["chunks"] += 1
        cols = st.columns(min(len(videos), 3))
        for i, (num, info) in enumerate(videos.items()):
            cols[i%3].info(f"**Video #{num}**\n{info['title'][:50]}\n{info['chunks']} chunks")


# ════════════════════════════════════════════════════════════
#  STEP 1
# ════════════════════════════════════════════════════════════
elif "Step 1" in phase:
    st.header("📥 Step 1: Videos → MP3")
    c1, c2 = st.columns(2)
    c1.metric("Videos", len(glob.glob("videos/*")))
    c2.metric("MP3s",   len(glob.glob("audios/*.mp3")))
    st.code("python process_videos.py")
    if st.button("▶️ Run now", type="primary", use_container_width=True):
        with st.spinner("Converting..."):
            r = subprocess.run(["python","process_videos.py"], capture_output=True, text=True)
            st.success("✅ Done!") if r.returncode==0 else st.error(r.stderr[-500:])


# ════════════════════════════════════════════════════════════
#  STEP 2
# ════════════════════════════════════════════════════════════
elif "Step 2" in phase:
    st.header("🎙️ Step 2: MP3 → Whisper Transcription")
    st.warning("⚠️ 5–15 minutes per video on CPU")
    c1, c2 = st.columns(2)
    c1.metric("MP3s",  len(glob.glob("audios/*.mp3")))
    c2.metric("JSONs", len(glob.glob("jsons/*.json")))
    st.code("python create_chunks.py")
    if st.button("▶️ Run now", type="primary", use_container_width=True):
        with st.spinner("Transcribing..."):
            r = subprocess.run(["python","create_chunks.py"], capture_output=True, text=True)
            st.success("✅ Done!") if r.returncode==0 else st.error(r.stderr[-500:])
    jsons = glob.glob("jsons/*.json")
    if jsons:
        st.divider()
        sel = st.selectbox("Preview JSON:", jsons)
        with open(sel, encoding="utf-8") as f:
            data = json.load(f)
        chunks = data.get("chunks",[])
        st.metric("Chunks", len(chunks))
        for c in chunks[:3]:
            with st.expander(f"#{c.get('number','?')} | {c.get('start',0):.1f}s → {c.get('end',0):.1f}s"):
                st.write(c.get("text",""))


# ════════════════════════════════════════════════════════════
#  STEP 3
# ════════════════════════════════════════════════════════════
elif "Step 3" in phase:
    st.header("🔒 Step 3: Build Encrypted Vector Store")
    jsons = glob.glob("jsons/*.json")
    if not jsons:
        st.error("No JSON files. Run Step 2 first.")
    else:
        total = sum(len(json.load(open(f,encoding="utf-8")).get("chunks",[])) for f in jsons)
        c1, c2 = st.columns(2)
        c1.metric("JSON files", len(jsons))
        c2.metric("Total chunks", total)
        if not ollama_running():
            st.error("❌ Ollama not running. Run: `ollama serve`")
        st.code("python read_chunks.py")
        if st.button("🔐 Build Vector Store", type="primary", use_container_width=True):
            with st.spinner("Embedding + encrypting..."):
                r = subprocess.run(["python","read_chunks.py"], capture_output=True, text=True)
                if r.returncode==0:
                    st.success("✅ Done!")
                    st.balloons()
                else:
                    st.error(r.stderr[-1000:])


# ════════════════════════════════════════════════════════════
#  STEP 4 — QUERY + FACT CHECK
# ════════════════════════════════════════════════════════════
elif "Step 4" in phase:
    st.header("🤖 Step 4: Query & Fact-Check")

    if not os.path.exists("index_store/video.index"):
        st.error("❌ No index. Run Step 3 first.")
        st.stop()
    if not ollama_running():
        st.error("❌ Ollama not running. Run: `ollama serve`")
        st.stop()

    st.success("✅ DuckDuckGo web search active — no API key needed!")

    # Show indexed videos
    try:
        with open("index_store/metadata.json", encoding="utf-8") as f:
            meta_chunks = json.load(f)["chunks"]
        videos = {}
        for c in meta_chunks:
            n = c.get("number","?")
            if n not in videos:
                videos[n] = c.get("title","")
        st.markdown(f"**{len(videos)} videos · {len(meta_chunks)} chunks indexed**")
        cols = st.columns(min(len(videos),4))
        for i,(num,title) in enumerate(videos.items()):
            cols[i%4].success(f"#{num} {title[:25]}")
    except:
        pass

    st.divider()

    # Mode
    mode = st.radio("Mode:", [
        "🧪 Full Fact-Check (RAG + Web + llama3.2)",
        "🔍 RAG Search Only",
    ], horizontal=True)

    st.markdown("**Quick examples:**")
    c1,c2,c3,c4 = st.columns(4)
    q = ""
    if c1.button("Voter deletions?",  use_container_width=True): q = "Are 91 lakh voters actually deleted from West Bengal voter list?"
    if c2.button("Iran digital yuan?",use_container_width=True): q = "Is Iran actually using digital yuan or crypto for payments?"
    if c3.button("2008 crash again?", use_container_width=True): q = "Is a 2008-style financial crash happening again in 2025?"
    if c4.button("Operation Sindoor?",use_container_width=True): q = "What is Operation Sindoor and are the claims about it true?"

    query = st.text_area("Your question:", value=q,
        placeholder="e.g. Is the claim about deleted voters in West Bengal true?", height=80)

    if st.button("🔍 Analyze", type="primary", use_container_width=True):
        if not query.strip():
            st.error("Please enter a question.")
            st.stop()

        with st.spinner("Searching video index (FAISS)..."):
            try:
                from query_engine import query_pipeline
                out = query_pipeline(query.strip())
            except Exception as e:
                st.error(f"Error: {e}")
                st.stop()

        # ── Verdict banner ────────────────────────────────
        if "Full Fact-Check" in mode:
            verdict_key   = out.get("verdict", "UNVERIFIED")
            verdict_label = out.get("verdict_label", "❓ UNVERIFIED")
            color_class   = f"v-{VERDICT_COLOR.get(verdict_key, 'gray')}"
            st.markdown(
                f'<div class="verdict-box {color_class}">VERDICT → {verdict_label}</div>',
                unsafe_allow_html=True
            )
            st.subheader("📋 Full Analysis")
            st.markdown(out["answer"])

            # Web sources
            if out.get("web_sources"):
                st.divider()
                st.subheader("🌐 Web Sources Used")
                for i, src in enumerate(out["web_sources"], 1):
                    st.markdown(
                        f'<div class="web-src"><b>[{i}] {src["title"]}</b><br>'
                        f'{src["snippet"][:200]}<br>'
                        f'<a href="{src["link"]}" target="_blank">{src["link"][:80]}</a></div>',
                        unsafe_allow_html=True
                    )
            else:
                st.info("ℹ️ No web sources retrieved — analysis based on LLM knowledge.")
        else:
            st.subheader("🤖 Answer")
            st.markdown(out["answer"])

        # ── Best video segment ────────────────────────────
        st.divider()
        if out.get("results"):
            best = out["results"][0]
            st.subheader("📍 Best Matching Video Segment")
            st.markdown(
                f'<div class="seg-box">'
                f'<b>Video #{best["number"]}</b> — {best["title"][:60]}<br>'
                f'⏱ <b>{best["start_ts"]} → {best["end_ts"]}</b> &nbsp;|&nbsp; Score: <b>{best["score"]}</b><br><br>'
                f'<i>{best["text"][:300]}</i><br><br>'
                f'📂 <code>{best["file_link"]}</code>'
                f'</div>',
                unsafe_allow_html=True
            )
        else:
            st.warning("⚠️ No relevant video segment found above confidence threshold.")

    st.markdown("**Or run in terminal:**")
    st.code("python query_engine.py")


# ── Footer ────────────────────────────────────────────────────
st.divider()
st.caption(
    "RAG Video Feed Security | BCA Project | Shubham Kumar (2313117) | "
    "Usha Martin University | Whisper + bge-m3 + AES + FAISS + DuckDuckGo + llama3.2 | FREE"
)
