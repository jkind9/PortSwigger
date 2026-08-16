"""Remove cached LLM receipts that no current code path consults.

Prompts evolved during the build; superseded receipts would ship stale
contract-prompt text and confuse a reviewer reading the fixtures. This replays
the full --llm pipeline and the model bench with a recording cache, then
deletes any receipt file the replay never touched. Run after any prompt
change + re-record.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from pipeline.p5_llm_context.client import OllamaClient

touched: set[Path] = set()
_original = OllamaClient._cache_path


def _recording_cache_path(self, prompt: str) -> Path:
    path = _original(self, prompt)
    touched.add(path.resolve())
    return path


def main() -> int:
    OllamaClient._cache_path = _recording_cache_path
    import tempfile

    from pipeline.run_pipeline import run

    def _fail_transport(payload):
        raise AssertionError("live call during prune replay — record the run first")

    with tempfile.TemporaryDirectory() as tmp:
        run(REPO / "data", Path(tmp), llm=True, model="gpt-oss:20b",
            cache_dir=REPO / "fixtures" / "llm_receipts", transport=_fail_transport)

    sys.path.insert(0, str(REPO / "evals"))
    import bench_models

    bench_models.main()

    receipts = set(p.resolve() for p in (REPO / "fixtures" / "llm_receipts").glob("*.json"))
    stale = receipts - touched
    for path in sorted(stale):
        print(f"pruning stale receipt {path.name}")
        path.unlink()
    print(f"kept {len(receipts - stale)}, pruned {len(stale)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
