"""Build and query the Chroma index over the policy docs used by the investigator.

Build: python -m agents.rag_index
"""

import os
import threading
from pathlib import Path

import chromadb

POLICY_DIR = Path("docs/policies")
COLLECTION = "policies"


_lock = threading.Lock()
_state: dict = {}


def _client():
    return chromadb.PersistentClient(path=os.getenv("CHROMA_PATH", "chroma"))


def chunk(doc: Path) -> list[tuple[str, str]]:
    """Split a markdown doc into (id, text) chunks, one per '## ' section, each prefixed with the doc title."""
    lines = doc.read_text(encoding="utf-8").splitlines()
    title = lines[0].lstrip("# ").strip()
    chunks, current, heading = [], [], "Overview"
    for line in lines[1:]:
        if line.startswith("## "):
            if any(s.strip() for s in current):
                chunks.append((heading, current))
            heading, current = line[3:].strip(), []
        else:
            current.append(line)
    if any(s.strip() for s in current):
        chunks.append((heading, current))
    return [(f"{doc.stem}#{i}", f"{title} - {h}\n" + "\n".join(body).strip()) for i, (h, body) in enumerate(chunks)]


def build() -> int:
    client = _client()
    if COLLECTION in [c.name for c in client.list_collections()]:
        client.delete_collection(COLLECTION)
    col = client.create_collection(COLLECTION)
    ids, texts, metas = [], [], []
    for doc in sorted(POLICY_DIR.glob("*.md")):
        for cid, text in chunk(doc):
            ids.append(cid)
            texts.append(text)
            metas.append({"source": doc.name})
    col.add(ids=ids, documents=texts, metadatas=metas)
    return len(ids)


def _collection():
    """Open the store once per process. The guard runs investigations in parallel threads,
    and Chroma fails when several threads create clients at the same moment."""
    with _lock:
        if "col" not in _state:
            client = _client()
            if COLLECTION not in [c.name for c in client.list_collections()]:
                build()
            _state["col"] = client.get_collection(COLLECTION)
        return _state["col"]


def retrieve(query: str, k: int = 3) -> list[dict]:
    col = _collection()
    with _lock:
        res = col.query(query_texts=[query], n_results=k)
    return [{"source": m["source"], "text": d} for d, m in zip(res["documents"][0], res["metadatas"][0])]


if __name__ == "__main__":
    print(f"indexed {build()} chunks from {POLICY_DIR}")
