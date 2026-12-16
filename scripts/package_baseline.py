"""Đóng gói hai Lambda từ source đã kiểm thử, không truy cập AWS."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile
import argparse

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "baseline"


def npm(args, cwd):
    command = ["npm", *args]
    if os.name == "nt":
        command = ["cmd.exe", "/d", "/c", "npm.cmd", *args]
    subprocess.run(command, cwd=cwd, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--variant", choices=["baseline", "improved"], default="baseline")
    args = parser.parse_args()

    out = ROOT / "artifacts" / args.variant
    
    npm(["run", "check"], ROOT)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="baseline-") as temp:
        stage = Path(temp)
        shutil.copytree(ROOT / "dist", stage / "dist")
        for name in ("package.json", "package-lock.json"):
            shutil.copy2(ROOT / name, stage / name)
        npm(["ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund"], stage)
        for name in ("api", "consumer"):
            (stage / "index.js").write_text(
                f'exports.handler = require("./dist/handlers/{name}.handler.js").handler;\n',
                encoding="ascii",
            )
            subprocess.run([
                "node", "-e",
                "if (typeof require('./index.js').handler !== 'function') process.exit(1)"
            ], cwd=stage, check=True)
            target = out / f"{args.variant}-{name}.zip"
            with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
                for file in sorted(stage.rglob("*")):
                    if file.is_file():
                        archive.write(file, file.relative_to(stage).as_posix())
            print(f"{target}: {target.stat().st_size} bytes; SHA256={hashlib.sha256(target.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
