"""Temporary, fully backed binary model. Run directly from the GG root."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.test_artifact_budget import ArtifactBudget


def main():
    import numpy as np
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node 24 required")
    # One bit per sign in the 80 blocks and two separate token tables.
    # Write actual bytes, not a sparse array or a seed expanded at read time.
    size = 70_552_387_584 // 8
    root = Path(tempfile.gettempdir()).resolve()
    if shutil.disk_usage(root).free < size + 10 * 1024**3:
        raise RuntimeError("Need room for 8.82 GB plus a 10 GiB reserve")
    start = time.monotonic()
    with ArtifactBudget(root, byte_cap=9 * 1024**3) as budget:
        path = budget.path / "temporary-cells.bin"
        rng = np.random.Generator(np.random.PCG64(20261214))
        with path.open("xb") as out:
            for offset in range(0, size, 8 * 1024**2):
                length = min(size - offset, 8 * 1024**2)
                if out.write(rng.bytes(length)) != length:
                    raise IOError("Incomplete cell file")
                if offset % (128 * 1024**2) == 0:
                    budget.check_budget()
        if path.stat().st_size != size:
            raise RuntimeError("Unexpected binary model length")
        budget.check_budget()
        print("Backed coordinate bytes", size, flush=True)
        env = dict(os.environ, TEMP=str(budget.path), TMP=str(budget.path))
        cmd = [node, "--max-old-space-size=384", "tests/verify_geometric_70b.mjs", str(path)]
        with subprocess.Popen(cmd, cwd=ROOT, env=env) as job:
            try:
                while job.poll() is None:
                    try:
                        job.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        budget.check_budget()
                        if time.monotonic() - start > 2400:
                            raise TimeoutError("40 minute experiment bound")
                if job.returncode:
                    raise subprocess.CalledProcessError(job.returncode, cmd[:3])
            finally:
                if job.poll() is None:
                    job.kill()
                    job.wait()
        budget.check_budget()
    if path.exists() or budget.path.exists():
        raise RuntimeError("Scratch retained")
    print("Removed temporary bytes", size, "elapsed seconds", round(time.monotonic()-start, 2))


if __name__ == "__main__":
    main()
