"""Đóng gói hai Lambda từ source hoặc Git tag sạch, không truy cập AWS.

Quan trọng: tham số --variant CHỈ đặt tên gói đầu ra và kiểm tra chéo dependencies
của mã nguồn — KHÔNG tự chuyển branch/tag. Để đóng gói đúng Baseline hoặc Improved,
hãy truyền --git-ref v0.1.0-baseline hoặc --git-ref v0.2.0-reliable (script sẽ xuất
mã nguồn sạch bằng `git archive` vào thư mục tạm mà không thay đổi working tree).
"""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
POWERTOOLS_IDEMPOTENCY_PKG = "@aws-lambda-powertools/idempotency"
BUILD_INPUT_PATHS = ("src", "package.json", "package-lock.json", "tsconfig.json")
W4_FAULT_SOURCE_MARKERS = {
    "src/config/fault-injection.ts": (
        "post_write_timeout",
        "post_write_hard_crash",
        "ORDER_TEST_TIMEOUT_DELAY_MS",
        "SimulatedTimeoutFaultNotTerminatedError",
        "applyPostWriteFault",
        "SIGKILL",
        "W[34]",
    ),
    "src/handlers/consumer.handler.ts": (
        "applyPostWriteFault",
        "SimulatedTimeoutFaultNotTerminatedError",
    ),
}
W4_FAULT_ZIP_MARKERS = {
    "dist/config/fault-injection.js": (
        "post_write_timeout",
        "post_write_hard_crash",
        "ORDER_TEST_TIMEOUT_DELAY_MS",
        "SimulatedTimeoutFaultNotTerminatedError",
        "applyPostWriteFault",
        "SIGKILL",
        "W[34]",
    ),
    "dist/handlers/consumer.handler.js": (
        "applyPostWriteFault",
        "SimulatedTimeoutFaultNotTerminatedError",
    ),
}


def npm(args, cwd):
    command = ["npm", *args]
    if os.name == "nt":
        command = ["cmd.exe", "/d", "/c", "npm.cmd", *args]
    subprocess.run(command, cwd=cwd, check=True)


def run_git(args, cwd=ROOT, binary=False):
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=not binary,
    )
    return result.stdout


def resolve_git_sha(git_ref, repo_root=ROOT):
    sha = run_git(["rev-parse", f"{git_ref}^{{commit}}"], cwd=repo_root).strip()
    if len(sha) != 40 or not all(ch in "0123456789abcdef" for ch in sha):
        raise RuntimeError(f"Không phân giải được commit SHA hợp lệ cho ref '{git_ref}': {sha!r}")
    return sha


def is_git_tag(git_ref, repo_root=ROOT):
    result = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", f"refs/tags/{git_ref}"],
        cwd=repo_root,
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def get_dirty_build_files(repo_root=ROOT):
    out = run_git(["status", "--porcelain", "--", *BUILD_INPUT_PATHS], cwd=repo_root)
    files = set()
    for line in out.splitlines():
        if len(line) < 4:
            continue
        path_part = line[3:].strip()
        if " -> " in path_part:
            path_part = path_part.split(" -> ", 1)[1].strip()
        if path_part:
            files.add(path_part.replace("\\", "/"))
    return sorted(files)


def guard_dirty_git_archive(git_ref, git_sha, repo_root=ROOT):
    """Từ chối `git archive HEAD` (hoặc branch trỏ tới HEAD) nếu source build còn thay đổi chưa commit."""
    if is_git_tag(git_ref, repo_root=repo_root):
        return
    head_sha = resolve_git_sha("HEAD", repo_root=repo_root)
    if git_sha != head_sha:
        return
    dirty = get_dirty_build_files(repo_root=repo_root)
    if dirty:
        raise RuntimeError(
            f"Từ chối dùng `git archive` với --git-ref '{git_ref}' (trỏ tới HEAD {head_sha}) "
            f"vì các tệp đầu vào build còn thay đổi chưa commit: {dirty}. "
            "Hãy bỏ --git-ref để đóng gói trực tiếp snapshot working tree hiện tại "
            "hoặc commit các thay đổi trước khi truyền --git-ref."
        )


def compute_source_snapshot_sha256(source_dir):
    root = Path(source_dir)
    candidates = []
    for rel in ("package.json", "package-lock.json", "tsconfig.json"):
        p = root / rel
        if p.is_file():
            candidates.append((rel, p))
    src_dir = root / "src"
    if src_dir.is_dir():
        for p in sorted(src_dir.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
            if p.is_file():
                candidates.append((p.relative_to(root).as_posix(), p))
    candidates.sort(key=lambda pair: pair[0])
    hasher = hashlib.sha256()
    for rel, path in candidates:
        data = path.read_bytes()
        hasher.update(rel.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(str(len(data)).encode("ascii"))
        hasher.update(b"\0")
        hasher.update(data)
        hasher.update(b"\0")
    return hasher.hexdigest()


def detect_fault_injection_capabilities(source_dir):
    root = Path(source_dir)
    fi_path = root / "src" / "config" / "fault-injection.ts"
    ch_path = root / "src" / "handlers" / "consumer.handler.ts"
    fi_text = fi_path.read_text(encoding="utf-8") if fi_path.is_file() else ""
    ch_text = ch_path.read_text(encoding="utf-8") if ch_path.is_file() else ""
    return {
        "hasPostWriteTimeout": "post_write_timeout" in fi_text,
        "hasPostWriteHardCrash": "post_write_hard_crash" in fi_text and "SIGKILL" in fi_text,
        "hasTimeoutDelayEnv": "ORDER_TEST_TIMEOUT_DELAY_MS" in fi_text,
        "faultOrderIdAcceptsW4": "W[34]" in fi_text,
        "usesApplyPostWriteFault": "applyPostWriteFault" in fi_text and "applyPostWriteFault" in ch_text,
    }


def verify_w4_fault_source(source_dir):
    root = Path(source_dir)
    missing = []
    for rel, markers in W4_FAULT_SOURCE_MARKERS.items():
        path = root / rel
        if not path.is_file():
            missing.append(f"{rel}: <missing file>")
            continue
        text = path.read_text(encoding="utf-8")
        for marker in markers:
            if marker not in text:
                missing.append(f"{rel}: {marker}")
    if missing:
        raise RuntimeError(
            "Source snapshot không chứa đầy đủ fault-injection W4-01 (timeout10s / SIGKILL hardcrash): "
            + ", ".join(missing)
        )


def verify_w4_fault_artifact_zip(consumer_zip_path):
    missing = []
    with zipfile.ZipFile(consumer_zip_path, "r") as archive:
        names = set(archive.namelist())
        for rel, markers in W4_FAULT_ZIP_MARKERS.items():
            if rel not in names:
                missing.append(f"{rel}: <missing entry>")
                continue
            text = archive.read(rel).decode("utf-8", errors="replace")
            for marker in markers:
                if marker not in text:
                    missing.append(f"{rel}: {marker}")
    if missing:
        raise RuntimeError(
            f"Artifact {consumer_zip_path} không chứa đầy đủ code fault-injection W4-01 đã build: "
            + ", ".join(missing)
        )


def verify_variant_matches_source(source_dir, variant):
    """Ngăn nhầm lẫn giữa cờ --variant và nội dung mã nguồn thực tế."""
    pkg_path = Path(source_dir) / "package.json"
    if not pkg_path.is_file():
        raise RuntimeError(f"Thiếu package.json tại {pkg_path}")
    pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
    has_idempotency = POWERTOOLS_IDEMPOTENCY_PKG in deps
    if variant == "baseline" and has_idempotency:
        raise RuntimeError(
            "Sai nguồn mã: --variant baseline nhưng package.json có @aws-lambda-powertools/idempotency. "
            "Hãy truyền --git-ref v0.1.0-baseline thay vì chỉ đổi cờ --variant."
        )
    if variant == "improved" and not has_idempotency:
        raise RuntimeError(
            "Sai nguồn mã: --variant improved nhưng package.json thiếu @aws-lambda-powertools/idempotency. "
            "Hãy truyền --git-ref v0.2.0-reliable hoặc checkout nhánh Improved."
        )
    return has_idempotency


def export_git_archive(git_sha, target_dir, repo_root=ROOT):
    """Xuất mã nguồn của commit git_sha vào target_dir bằng git archive (không chạm working tree)."""
    archive_bytes = run_git(["archive", "--format=tar", git_sha], cwd=repo_root, binary=True)
    target_path = Path(target_dir)
    target_path.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:") as tar:
        tar.extractall(path=target_path)
    return target_path


def hash_bytes(data):
    digest = hashlib.sha256(data).digest()
    return {
        "bytes": len(data),
        "sha256Hex": digest.hex(),
        "sha256Base64": base64.b64encode(digest).decode("ascii"),
    }


def write_package_manifest(
    out_dir,
    variant,
    git_ref,
    git_sha,
    artifacts,
    source_mode="worktree",
    worktree_dirty=False,
    dirty_build_files=None,
    source_snapshot_sha256=None,
    capabilities=None,
    verified_w4_fault_injection=False,
):
    manifest = {
        "variant": variant,
        "gitRef": git_ref or "WORKTREE",
        "gitSha": git_sha,
        "sourceMode": source_mode,
        "worktreeDirty": bool(worktree_dirty),
        "dirtyBuildFiles": list(dirty_build_files or []),
        "sourceSnapshotSha256": source_snapshot_sha256,
        "capabilities": capabilities or {},
        "verifiedW4FaultInjection": bool(verified_w4_fault_injection),
        "packagedAtUtc": datetime.now(timezone.utc).isoformat(),
        "artifacts": artifacts,
    }
    manifest_path = Path(out_dir) / "package-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest_path


def guard_artifact_overwrite(
    out_dir,
    variant,
    git_sha,
    force_overwrite=False,
    source_snapshot_sha256=None,
    worktree_dirty=None,
):
    """Ngăn ghi đè artifact của một Git SHA/variant/snapshot khác (vd. v0.2.0-reliable bị đè bởi W4-01)."""
    manifest_path = Path(out_dir) / "package-manifest.json"
    if not manifest_path.is_file() or force_overwrite:
        return
    try:
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
    except ValueError:
        raise RuntimeError(
            f"Manifest cũ tại {manifest_path} không phải JSON hợp lệ; dùng --out-dir mới hoặc --force-overwrite."
        )
    old_sha = existing.get("gitSha")
    old_variant = existing.get("variant")
    old_snap = existing.get("sourceSnapshotSha256")
    old_dirty = existing.get("worktreeDirty")
    mismatch = (
        (old_sha and old_sha != git_sha)
        or (old_variant and old_variant != variant)
        or (source_snapshot_sha256 is not None and old_snap is not None and old_snap != source_snapshot_sha256)
        or (worktree_dirty is not None and old_dirty is not None and bool(old_dirty) != bool(worktree_dirty))
    )
    if mismatch:
        raise RuntimeError(
            f"Từ chối ghi đè artifacts tại {out_dir}: đang chứa variant={old_variant}, gitSha={old_sha}, "
            f"worktreeDirty={old_dirty}, sourceSnapshotSha256={old_snap} "
            f"(yêu cầu mới: variant={variant}, gitSha={git_sha}, worktreeDirty={worktree_dirty}, "
            f"sourceSnapshotSha256={source_snapshot_sha256}). Hãy dùng --out-dir riêng (ví dụ "
            f"artifacts/v0.1.0-baseline, artifacts/v0.2.0-reliable, artifacts/w4-01-fault) hoặc truyền --force-overwrite."
        )


def package_from_source(
    source_dir,
    out_dir,
    variant,
    git_ref=None,
    git_sha=None,
    force_overwrite=False,
    require_w4_fault_injection=False,
    worktree_dirty=False,
    dirty_build_files=None,
):
    verify_variant_matches_source(source_dir, variant)
    source_snapshot_sha256 = compute_source_snapshot_sha256(source_dir)
    capabilities = detect_fault_injection_capabilities(source_dir)
    if require_w4_fault_injection:
        verify_w4_fault_source(source_dir)
    guard_artifact_overwrite(
        out_dir,
        variant,
        git_sha,
        force_overwrite=force_overwrite,
        source_snapshot_sha256=source_snapshot_sha256,
        worktree_dirty=worktree_dirty,
    )
    source_mode = "git_archive" if git_ref is not None else "worktree"
    if git_ref is not None:
        npm(["ci", "--ignore-scripts", "--no-audit", "--no-fund"], source_dir)
    npm(["run", "check"], source_dir)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    artifacts = {}
    verified_w4 = False
    with tempfile.TemporaryDirectory(prefix=f"{variant}-") as temp:
        stage = Path(temp)
        shutil.copytree(Path(source_dir) / "dist", stage / "dist")
        for name in ("package.json", "package-lock.json"):
            shutil.copy2(Path(source_dir) / name, stage / name)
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
            target = out / f"{variant}-{name}.zip"
            with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
                for file in sorted(stage.rglob("*")):
                    if file.is_file():
                        archive.write(file, file.relative_to(stage).as_posix())
            if name == "consumer" and require_w4_fault_injection:
                try:
                    verify_w4_fault_artifact_zip(target)
                except Exception:
                    target.unlink(missing_ok=True)
                    raise
                verified_w4 = True
            meta = hash_bytes(target.read_bytes())
            artifacts[name] = {
                "path": str(target),
                **meta,
            }
            print(
                f"{target}: {meta['bytes']} bytes; "
                f"SHA256={meta['sha256Hex']}; SHA256_BASE64={meta['sha256Base64']}"
            )
    manifest_path = write_package_manifest(
        out,
        variant,
        git_ref,
        git_sha,
        artifacts,
        source_mode=source_mode,
        worktree_dirty=worktree_dirty,
        dirty_build_files=dirty_build_files,
        source_snapshot_sha256=source_snapshot_sha256,
        capabilities=capabilities,
        verified_w4_fault_injection=verified_w4,
    )
    print(f"Manifest: {manifest_path}")
    return manifest_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=["baseline", "improved"], default="baseline")
    parser.add_argument(
        "--git-ref",
        default=None,
        help="Git tag/branch/SHA cần xuất sạch qua git archive (ví dụ v0.1.0-baseline hoặc v0.2.0-reliable).",
    )
    parser.add_argument("--out-dir", type=Path, default=None, help="Thư mục lưu artifacts (mặc định artifacts/<variant>).")
    parser.add_argument(
        "--require-w4-fault-injection",
        action="store_true",
        help="Xác minh cả source snapshot và consumer ZIP chứa đầy đủ code fault-injection W4-01.",
    )
    parser.add_argument(
        "--force-overwrite",
        action="store_true",
        help="Cho phép ghi đè package-manifest.json của Git SHA/variant/snapshot khác tại --out-dir.",
    )
    args = parser.parse_args()

    out = args.out_dir or (ROOT / "artifacts" / args.variant)
    if args.git_ref:
        git_sha = resolve_git_sha(args.git_ref, ROOT)
        guard_dirty_git_archive(args.git_ref, git_sha, ROOT)
        print(f"Đóng gói từ git ref '{args.git_ref}' -> commit {git_sha} (không thay đổi working tree)")
        with tempfile.TemporaryDirectory(prefix="pkg-src-") as src_temp:
            src_dir = export_git_archive(git_sha, src_temp, ROOT)
            package_from_source(
                src_dir,
                out,
                args.variant,
                git_ref=args.git_ref,
                git_sha=git_sha,
                force_overwrite=args.force_overwrite,
                require_w4_fault_injection=args.require_w4_fault_injection,
                worktree_dirty=False,
                dirty_build_files=[],
            )
    else:
        git_sha = resolve_git_sha("HEAD", ROOT)
        dirty = get_dirty_build_files(ROOT)
        snapshot_sha = compute_source_snapshot_sha256(ROOT)
        if dirty:
            print(
                f"Cảnh báo: đóng gói trực tiếp snapshot working tree có thay đổi chưa commit "
                f"(worktreeDirty=True, HEAD={git_sha}, sourceSnapshotSha256={snapshot_sha}): {dirty}"
            )
        package_from_source(
            ROOT,
            out,
            args.variant,
            git_ref=None,
            git_sha=git_sha,
            force_overwrite=args.force_overwrite,
            require_w4_fault_injection=args.require_w4_fault_injection,
            worktree_dirty=bool(dirty),
            dirty_build_files=dirty,
        )


if __name__ == "__main__":
    main()
