import argparse, os, shutil, sqlite3, tempfile, json
from contextlib import closing
from pathlib import Path
from src.config import ROOT, IDS, TEAMS
from src.clean import parse_date, email, amount, phone, clean
from src.route import route
from src.load import _build, publish_files

# Re-exported for the tests, dashboard and verifier.
__all__ = [
    "ROOT",
    "IDS",
    "TEAMS",
    "parse_date",
    "email",
    "amount",
    "phone",
    "clean",
    "route",
    "run",
]
__all__ += ["publish_files"]


def run(root=ROOT, reference=None):
    """Single-writer staged build; validate before replacing live database."""
    from src.verify import verify

    root = Path(root)
    out = root / "output"
    out.mkdir(exist_ok=True)
    lock = out / ".pipeline.lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(fd)
    try:
        with tempfile.TemporaryDirectory(prefix=".crm-stage-", dir=root) as temp:
            stage = Path(temp)
            for folder in ("config", "sql", "data/raw"):
                shutil.copytree(root / folder, stage / folder)
            (stage / "output").mkdir()
            if (out / "crm.db").exists():
                with closing(sqlite3.connect(out / "crm.db")) as source, closing(
                    sqlite3.connect(stage / "output/crm.db")
                ) as target:
                    source.backup(target)
            result = _build(stage, reference)
            if not verify(stage):
                raise RuntimeError("Quality gate failed; live database unchanged")
            log_path = stage / "output/pipeline.log"
            report = json.loads(log_path.read_text(encoding="utf-8"))
            checks = json.loads((stage / "output/verification.json").read_text(encoding="utf-8"))
            report["stages"]["verify"] = {"passed": sum(checks.values()), "total": len(checks)}
            log_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
            # Roll back all replaced files on ordinary publication failures.
            # Readers must be stopped; this is not a crash-atomic multi-file transaction.
            files = [
                (f, root / base / f.relative_to(stage / base))
                for base in ("output", "data/cleaned")
                for f in (stage / base).rglob("*")
                if f.is_file()
            ]
            publish_files(files, stage / "rollback")
            return result
    finally:
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--reference-date")
    args = p.parse_args()
    run(reference=args.reference_date)
