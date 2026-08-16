"""Build the submission zip.

Layout: presentation files at the archive root, the complete working project
under poc/. Excludes .git, task-tracking history and repo housekeeping.

  contract-triage-submission.zip
  ├── README.md          start here: what this is, how to run it
  ├── SUBMISSION_OVERVIEW.html  four-page guide to the submission
  ├── SUBMISSION_OVERVIEW.pdf   required at the repo top level
  ├── DEMO.html          the queue report, ready to open
  ├── PLAN.md            design and decision record
  ├── RESULTS.md         evaluation results and known limitations
  ├── WALKTHROUGH.mp4    (included when present at the repo top level)
  └── poc/               the full project (git-tracked files)

Refuses to package unless the test suite AND the eval suite both pass.
Usage: python scripts/make_zip.py [--out contract-triage-submission.zip]
Prints the manifest and the archive's sha256.
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent  # contract-triage/

PROJECT_PREFIX = "contract-triage/"

# (arcname, source path relative to REPO)
ROOT_PRESENTATION = (
    ("SUBMISSION_OVERVIEW.html", "submission_overview.html"),
    ("DEMO.html", "output/queue_report.html"),
    ("PLAN.md", "PLAN.md"),
    ("RESULTS.md", "evals/results.md"),
)

# The overview PDF is part of the submission. The walkthrough remains optional
# because it has to be recorded by the applicant.
REQUIRED_MEDIA = ("SUBMISSION_OVERVIEW.pdf",)
OPTIONAL_MEDIA = ("WALKTHROUGH.mp4",)

ROOT_README = """\
# Contract Triage submission

A working proof of concept for triaging routine NDAs. Recommended reading order:

| File | What it is |
|---|---|
| [SUBMISSION_OVERVIEW.pdf](SUBMISSION_OVERVIEW.pdf) | Start here: the plan, built solution, evidence and archive map. |
| [DEMO.html](DEMO.html) | Open this in a browser to see the lawyer's prioritised queue. |
| [PLAN.md](PLAN.md) | The problem framing, design decisions and production path. |
| [RESULTS.md](RESULTS.md) | The complete evaluation, including the miss and known limitations. |
| [poc/](poc/) | The working project: pipeline, synthetic data, tests and evals. |

## Run it

Everything runs offline: no API keys, no network. From the `poc/` directory:

```
pip install -r pipeline/requirements.txt
python pipeline/run_pipeline.py          # process the sample contracts
python pipeline/run_pipeline.py --llm    # add local-model checks (replays from cache)
python evals/run_evals.py                # score against ground truth
python -m pytest tests/                  # full test suite
```

The `--llm` run replays from cached model responses committed in
`poc/fixtures/llm_cache/`, so it works without a local model installed.
See `poc/README.md` for the full walkthrough.
"""


def _toplevel() -> Path:
    out = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], cwd=REPO, capture_output=True, text=True, check=True
    )
    return Path(out.stdout.strip())


def poc_arcname(tracked_path: str) -> str | None:
    """Map a git-tracked path to its archive name under poc/, or None if it
    does not belong in the archive."""
    if not tracked_path.startswith(PROJECT_PREFIX):
        return None
    return "poc/" + tracked_path[len(PROJECT_PREFIX):]


def root_presentation_bytes(arcname: str, source: Path) -> bytes:
    """Read a root presentation file, fixing links that change at archive root."""
    content = source.read_bytes()
    if arcname == "PLAN.md":
        content = content.replace(b"(evals/results.md)", b"(RESULTS.md)")
        content = content.replace(b"(README.md)", b"(poc/README.md)")
    return content


def submission_entries(toplevel: Path) -> list[tuple[Path, str]]:
    """(source path, arcname) pairs: presentation files first, then poc/."""
    entries: list[tuple[Path, str]] = []
    for arcname, rel in ROOT_PRESENTATION:
        source = REPO / rel
        if not source.exists():
            raise SystemExit(f"REFUSING to package: missing presentation file {source}")
        entries.append((source, arcname))
    for name in REQUIRED_MEDIA:
        source = toplevel / name
        if not source.exists():
            raise SystemExit(f"REFUSING to package: missing required file {source}")
        if not source.is_file() or source.stat().st_size == 0:
            raise SystemExit(f"REFUSING to package: empty required file {source}")
        entries.append((source, name))
    for name in OPTIONAL_MEDIA:
        source = toplevel / name
        if source.exists():
            entries.append((source, name))
        else:
            print(f"note: optional {name} not found at {toplevel}; packaging without it")

    tracked = subprocess.run(
        ["git", "ls-files"], cwd=toplevel, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    for line in tracked:
        arcname = poc_arcname(line.strip())
        if arcname:
            entries.append((toplevel / line.strip(), arcname))
    return entries


def run_gates() -> None:
    gates = (
        (["-m", "pytest", "tests/", "-q"], "test suite"),
        (["evals/run_evals.py"], "eval suite"),
    )
    for args, name in gates:
        print(f"running {name} before packaging...")
        result = subprocess.run([sys.executable, *args], cwd=REPO)
        if result.returncode != 0:
            raise SystemExit(f"REFUSING to package: {name} did not pass.")


def main() -> int:
    toplevel = _toplevel()
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=toplevel / "contract-triage-submission.zip")
    args = ap.parse_args()

    run_gates()
    entries = submission_entries(toplevel)

    with zipfile.ZipFile(args.out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("README.md", ROOT_README)
        presentation_arcnames = {name for name, _ in ROOT_PRESENTATION}
        for path, arcname in entries:
            if arcname in presentation_arcnames:
                zf.writestr(arcname, root_presentation_bytes(arcname, path))
            else:
                zf.write(path, arcname)

    digest = hashlib.sha256(args.out.read_bytes()).hexdigest()
    print(f"\nmanifest ({len(entries) + 1} files):")
    print("  README.md")
    for _, arcname in entries:
        print(f"  {arcname}")
    print(f"\nwrote {args.out}  ({args.out.stat().st_size / 1024:.0f} KB)")
    print(f"sha256 {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
