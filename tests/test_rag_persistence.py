"""RAGStore のベクトルがプロセス再起動後も残ることを確かめる。

埋め込みモデル（fastembed）はダウンロードせず、決定的なダミー埋め込みに差し替える。
「再起動」は別の Python プロセスを2回起動して再現する。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("sqlite_vec")

ROOT = Path(__file__).resolve().parents[1]

_CHILD = r"""
import hashlib, json, sys
sys.path.insert(0, sys.argv[1])
from ai_agent_hub.rag import RAGStore

def fake_embedding(self, text):
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return [float(digest[i % len(digest)]) + 1.0 for i in range(384)]

RAGStore._get_embedding = fake_embedding
store = RAGStore(sys.argv[2])
if sys.argv[3] == "add":
    doc_id = store.add_document(content=sys.argv[4], source="agents/test")
    print(json.dumps({"doc_id": doc_id}))
else:
    print(json.dumps(store.search(query=sys.argv[4], limit=1)))
"""


def _run(db_path: Path, mode: str, text: str) -> object:
    completed = subprocess.run(
        [sys.executable, "-c", _CHILD, str(ROOT), str(db_path), mode, text],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(completed.stdout.strip().splitlines()[-1])


def test_vectors_survive_process_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "rag.db"
    text = "先週の判断: DNS の TTL は 300 秒にする"

    added = _run(db_path, "add", text)
    results = _run(db_path, "search", text)

    assert isinstance(results, list) and results, "再起動後の検索で何も返らない（ベクトルが消えている）"
    assert results[0]["id"] == added["doc_id"]
    assert results[0]["content"] == text
    assert results[0]["source"] == "agents/test"
