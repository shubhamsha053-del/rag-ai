# ==============================================================
#  read_chunks.py  —  FULLY FIXED VERSION
#
#  BUGS FIXED:
#  1. "embedding" vs "embeddings" key — handles both automatically
#  2. Second for loop now INSIDE outer loop (indentation fixed)
#  3. UTF-8 encoding added for Hindi filenames and text
#  4. Added Fernet encryption + FAISS storage at the end
#
#  RUN:
#    cd C:\Users\shubh\OneDrive\Desktop\rag-ai
#    python read_chunks.py
# ==============================================================

import requests
import os
import json
import pickle
import warnings
warnings.filterwarnings("ignore")

import pandas as pd
import numpy as np
import faiss
from cryptography.fernet import Fernet


# ── Settings ──────────────────────────────────────────────────
INDEX_DIR   = "index_store"
KEY_FILE    = "secret.key"
OLLAMA_URL  = "http://localhost:11434/api/embed"
EMBED_MODEL = "bge-m3"


# ==============================================================
#  FIX 1 — Embedding function that handles both key names
#           and sends one-by-one if batch fails
# ==============================================================
def create_embedding(text_list):
    """
    Calls Ollama bge-m3 to create embeddings.
    Handles both 'embedding' and 'embeddings' key automatically.
    Falls back to one-by-one if batch call fails.
    """
    try:
        r = requests.post(
            OLLAMA_URL,
            json={"model": EMBED_MODEL, "input": text_list},
            timeout=120,
        )
        r.raise_for_status()
        data = r.json()

        # Handle both key names that different Ollama versions return
        if "embeddings" in data:
            return data["embeddings"]          # list of vectors 
        elif "embedding" in data:
            return [data["embedding"]]         # single vector → wrap in list
        else:
            print(f"[ERROR] Unexpected Ollama response: {data}")
            raise KeyError("No embedding key found in response")

    except requests.exceptions.ConnectionError:
        print("[ERROR] Ollama is not running!")
        print("[ERROR] Open a new terminal and run:  ollama serve")
        exit()


def create_embedding_safe(text_list):
    try:
        result = create_embedding(text_list)
        if len(result) == len(text_list):
            return result
        raise ValueError(f"Got {len(result)} for {len(text_list)}")
    except Exception as e:
        print(f"  [WARN] Batch failed ({e}), trying one by one...")
        all_embeddings = []
        for i, text in enumerate(text_list):
            try:
                # Truncate + clean
                clean = text[:500].encode("utf-8", errors="ignore").decode("utf-8")
                emb   = create_embedding([clean])
                all_embeddings.append(emb[0])
            except Exception as e2:
                print(f"  [WARN] Chunk {i} failed: {e2} — using zero vector")
                all_embeddings.append([0.0] * 1024)
        return all_embeddings


# ==============================================================
#  PART 1 — Load all JSON files and create embeddings
# ==============================================================
# ==============================================================
#  PART 1 — Load all JSON files and create embeddings
# ==============================================================
jsons    = [f for f in os.listdir("newjsons") if f.endswith(".json")]  # ✅ changed
my_dicts = []
chunk_id = 0

for json_file in jsons:

    with open(f"newjsons/{json_file}", encoding="utf-8") as f:  # ✅ changed
        content = json.load(f)

    chunks = content.get("chunks", [])
    if not chunks:
        print(f"[SKIP] {json_file} — no chunks")
        continue

    print(f"Creating Embedding for {json_file}  ({len(chunks)} chunks)")

    texts      = [c["text"] for c in chunks]
    embeddings = create_embedding_safe(texts)   # safe batch with fallback

    # FIX 2 — this for loop is now INSIDE the outer for loop ✅
    for i, chunk in enumerate(chunks):
        chunk["chunk_id"]    = chunk_id
        chunk["embedding"]   = embeddings[i]
        chunk["source_file"] = json_file
        chunk_id += 1
        my_dicts.append(chunk)

    print(f"  ✅ {len(chunks)} chunks done.")

print(f"\n✅ Total chunks: {len(my_dicts)}")

# Show dataframe (without embedding column — too wide)
df = pd.DataFrame.from_records([
    {k: v for k, v in d.items() if k != "embedding"}
    for d in my_dicts
])
print(df)


# ==============================================================
#  PART 2 — Encrypt each embedding with Fernet AES-128
# ==============================================================
print("\n[ENCRYPT] Encrypting embeddings with Fernet AES-128...")

# Create or load encryption key
if not os.path.exists(KEY_FILE):
    key = Fernet.generate_key()
    with open(KEY_FILE, "wb") as f:
        f.write(key)
    print(f"[ENCRYPT] New key → {KEY_FILE}  ⚠️ Never delete this file!")
else:
    print(f"[ENCRYPT] Key loaded from {KEY_FILE}")

with open(KEY_FILE, "rb") as f:
    fernet = Fernet(f.read())

vectors        = []
encrypted_list = []

for chunk in my_dicts:
    # Convert embedding list → numpy float32 array
    vec  = np.array(chunk["embedding"], dtype=np.float32)

    # Normalize (required for cosine similarity in FAISS)
    norm = np.linalg.norm(vec)
    if norm > 0:
        vec = vec / norm

    vectors.append(vec)

    # Encrypt: float32 bytes → AES-128-CBC
    encrypted_bytes = fernet.encrypt(vec.tobytes())
    encrypted_list.append(encrypted_bytes)

vectors = np.array(vectors, dtype=np.float32)
print(f"[ENCRYPT] ✅ {len(encrypted_list)} embeddings encrypted.")
print(f"[ENCRYPT] Shape: {vectors.shape}")


# ==============================================================
#  PART 3 — Store in FAISS vector database
# ==============================================================
print("\n[FAISS] Building index...")

dim   = vectors.shape[1]        # 1024 for bge-m3
index = faiss.IndexFlatIP(dim)  # cosine similarity (vectors normalized above)
index.add(vectors)

print(f"[FAISS] ✅ {index.ntotal} vectors stored, dim={dim}")


# ==============================================================
#  PART 4 — Save all 3 files to index_store/
# ==============================================================
print(f"\n[SAVE] Saving to {INDEX_DIR}/ ...")
os.makedirs(INDEX_DIR, exist_ok=True)

# 1. FAISS index — for fast similarity search
faiss.write_index(index, f"{INDEX_DIR}/video.index")
print(f"[SAVE] ✅ {INDEX_DIR}/video.index")

# 2. Encrypted embeddings — AES encrypted, unreadable without secret.key
with open(f"{INDEX_DIR}/encrypted_embeddings.pkl", "wb") as f:
    pickle.dump(encrypted_list, f)
print(f"[SAVE] ✅ {INDEX_DIR}/encrypted_embeddings.pkl")

# 3. Metadata — text + timestamps (not encrypted, needed for display)
metadata = [{
    "chunk_id":    c.get("chunk_id",    0),
    "number":      c.get("number",      ""),
    "title":       c.get("title",       ""),
    "text":        c.get("text",        ""),
    "start":       c.get("start",       0.0),
    "end":         c.get("end",         0.0),
    "source_file": c.get("source_file", ""),
} for c in my_dicts]

with open(f"{INDEX_DIR}/metadata.json", "w", encoding="utf-8") as f:
    json.dump({"chunks": metadata}, f, indent=2, ensure_ascii=False)
print(f"[SAVE] ✅ {INDEX_DIR}/metadata.json")


# ==============================================================
#  PART 5 — Verify encryption works
# ==============================================================
print(f"\n[VERIFY] Decrypting chunk 0 to verify...")
decrypted = np.frombuffer(fernet.decrypt(encrypted_list[0]), dtype=np.float32)
match     = np.allclose(decrypted, vectors[0], atol=1e-5)
print(f"[VERIFY] Encrypted bytes: {str(encrypted_list[0])[:50]}...  ← unreadable")
print(f"[VERIFY] Matches original: {match}")
print(f"[VERIFY] ✅ Encryption OK!" if match else "[VERIFY] ❌ Mismatch!")

print("\n" + "=" * 55)
print("  ALL DONE!")
print(f"  {INDEX_DIR}/video.index               ← FAISS index")
print(f"  {INDEX_DIR}/encrypted_embeddings.pkl  ← AES encrypted")
print(f"  {INDEX_DIR}/metadata.json             ← text + timestamps")
print(f"  {KEY_FILE}                            ← your AES key")
print("=" * 55)
print("\n  Next step:  python query_engine.py")