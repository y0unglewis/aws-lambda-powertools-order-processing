"""Regression tests mock cho scripts/package_baseline.py (không gọi AWS, không sửa working tree)."""
import base64
import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest import mock
import zipfile

from scripts import package_baseline as pkg


class PackageBaselineTests(unittest.TestCase):
    def _write_pkg_json(self, root: Path, deps: dict):
        (root / "package.json").write_text(
            json.dumps({"name": "order-processing", "dependencies": deps}),
            encoding="utf-8",
        )

    def test_verify_variant_matches_source_rejects_mismatches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_pkg_json(root, {"@aws-lambda-powertools/idempotency": "2.37.0"})
            with self.assertRaisesRegex(RuntimeError, "v0.1.0-baseline"):
                pkg.verify_variant_matches_source(root, "baseline")
            self.assertTrue(pkg.verify_variant_matches_source(root, "improved"))

            self._write_pkg_json(root, {"@aws-sdk/client-dynamodb": "3.0.0"})
            with self.assertRaisesRegex(RuntimeError, "v0.2.0-reliable"):
                pkg.verify_variant_matches_source(root, "improved")
            self.assertFalse(pkg.verify_variant_matches_source(root, "baseline"))

    def test_resolve_git_sha_and_export_archive(self):
        sha = "a" * 40
        tar_buf = io.BytesIO()
        with tarfile.open(fileobj=tar_buf, mode="w") as tar:
            data = json.dumps({"name": "demo", "dependencies": {}}).encode("utf-8")
            info = tarfile.TarInfo("package.json")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        tar_bytes = tar_buf.getvalue()

        with mock.patch.object(pkg, "run_git") as mocked_git:
            mocked_git.side_effect = [f"{sha}\n", tar_bytes]
            resolved = pkg.resolve_git_sha("v0.1.0-baseline")
            self.assertEqual(resolved, sha)
            with tempfile.TemporaryDirectory() as tmp:
                exported = pkg.export_git_archive(resolved, Path(tmp) / "src")
                self.assertTrue((exported / "package.json").is_file())
            mocked_git.assert_any_call(["rev-parse", "v0.1.0-baseline^{commit}"], cwd=pkg.ROOT)
            mocked_git.assert_any_call(["archive", "--format=tar", sha], cwd=pkg.ROOT, binary=True)

    def test_resolve_git_sha_rejects_invalid_output(self):
        with mock.patch.object(pkg, "run_git", return_value="not-a-sha\n"):
            with self.assertRaisesRegex(RuntimeError, "Không phân giải"):
                pkg.resolve_git_sha("bad-ref")

    def test_hash_bytes_and_manifest_provenance(self):
        sample = b"hello-lambda-zip"
        meta = pkg.hash_bytes(sample)
        expected_hex = hashlib.sha256(sample).hexdigest()
        expected_b64 = base64.b64encode(hashlib.sha256(sample).digest()).decode("ascii")
        self.assertEqual(meta["bytes"], len(sample))
        self.assertEqual(meta["sha256Hex"], expected_hex)
        self.assertEqual(meta["sha256Base64"], expected_b64)

        with tempfile.TemporaryDirectory() as tmp:
            manifest_path = pkg.write_package_manifest(
                Path(tmp),
                "improved",
                "v0.2.0-reliable",
                "b" * 40,
                {"api": meta, "consumer": meta},
            )
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(data["variant"], "improved")
            self.assertEqual(data["gitRef"], "v0.2.0-reliable")
            self.assertEqual(data["gitSha"], "b" * 40)
            self.assertEqual(data["artifacts"]["api"]["sha256Base64"], expected_b64)

    def test_guard_artifact_overwrite_blocks_different_git_sha_or_variant(self):
        sample = b"hello-zip"
        meta = pkg.hash_bytes(sample)
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            pkg.write_package_manifest(out_dir, "improved", "v0.2.0-reliable", "1" * 40, {"api": meta, "consumer": meta})
            # Cùng SHA và variant -> cho phép.
            pkg.guard_artifact_overwrite(out_dir, "improved", "1" * 40, force_overwrite=False)
            # Khác SHA -> từ chối nếu chưa có --force-overwrite.
            with self.assertRaisesRegex(RuntimeError, "Từ chối ghi đè"):
                pkg.guard_artifact_overwrite(out_dir, "improved", "2" * 40, force_overwrite=False)
            # Khác variant -> từ chối.
            with self.assertRaisesRegex(RuntimeError, "Từ chối ghi đè"):
                pkg.guard_artifact_overwrite(out_dir, "baseline", "1" * 40, force_overwrite=False)
            # Có --force-overwrite -> cho phép.
            pkg.guard_artifact_overwrite(out_dir, "improved", "2" * 40, force_overwrite=True)

    def test_guard_artifact_overwrite_blocks_snapshot_or_dirty_mismatch(self):
        meta = pkg.hash_bytes(b"hello-zip")
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            pkg.write_package_manifest(
                out_dir,
                "improved",
                None,
                "1" * 40,
                {"api": meta, "consumer": meta},
                source_mode="worktree",
                worktree_dirty=True,
                source_snapshot_sha256="snap-a",
            )
            with self.assertRaisesRegex(RuntimeError, "Từ chối ghi đè"):
                pkg.guard_artifact_overwrite(
                    out_dir, "improved", "1" * 40,
                    source_snapshot_sha256="snap-b", worktree_dirty=True,
                )
            with self.assertRaisesRegex(RuntimeError, "Từ chối ghi đè"):
                pkg.guard_artifact_overwrite(
                    out_dir, "improved", "1" * 40,
                    source_snapshot_sha256="snap-a", worktree_dirty=False,
                )
            pkg.guard_artifact_overwrite(
                out_dir, "improved", "1" * 40,
                source_snapshot_sha256="snap-a", worktree_dirty=True,
            )

    def test_guard_dirty_git_archive_blocks_head_but_allows_tags_and_clean_head(self):
        head_sha = "f" * 40
        with mock.patch.object(pkg, "is_git_tag", return_value=False), \
             mock.patch.object(pkg, "resolve_git_sha", return_value=head_sha), \
             mock.patch.object(pkg, "get_dirty_build_files", return_value=["src/config/fault-injection.ts"]):
            with self.assertRaisesRegex(RuntimeError, "chưa commit"):
                pkg.guard_dirty_git_archive("HEAD", head_sha)

        # Tag đóng băng vẫn được phép dù worktree đang bẩn.
        with mock.patch.object(pkg, "is_git_tag", return_value=True), \
             mock.patch.object(pkg, "get_dirty_build_files", return_value=["src/config/fault-injection.ts"]):
            pkg.guard_dirty_git_archive("v0.2.0-reliable", head_sha)

        # HEAD sạch -> được phép.
        with mock.patch.object(pkg, "is_git_tag", return_value=False), \
             mock.patch.object(pkg, "resolve_git_sha", return_value=head_sha), \
             mock.patch.object(pkg, "get_dirty_build_files", return_value=[]):
            pkg.guard_dirty_git_archive("HEAD", head_sha)

    def test_compute_source_snapshot_sha256_changes_on_source_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src" / "config").mkdir(parents=True)
            (root / "package.json").write_text("{}", encoding="utf-8")
            fi = root / "src" / "config" / "fault-injection.ts"
            fi.write_text("mode = 'off';", encoding="utf-8")
            h1 = pkg.compute_source_snapshot_sha256(root)
            fi.write_text("mode = 'post_write_hard_crash';", encoding="utf-8")
            h2 = pkg.compute_source_snapshot_sha256(root)
            self.assertNotEqual(h1, h2)

    def test_verify_w4_fault_source_and_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src" / "config").mkdir(parents=True)
            (root / "src" / "handlers").mkdir(parents=True)
            good_fi = " ".join(pkg.W4_FAULT_SOURCE_MARKERS["src/config/fault-injection.ts"])
            good_ch = " ".join(pkg.W4_FAULT_SOURCE_MARKERS["src/handlers/consumer.handler.ts"])
            (root / "src" / "config" / "fault-injection.ts").write_text(good_fi, encoding="utf-8")
            (root / "src" / "handlers" / "consumer.handler.ts").write_text(good_ch, encoding="utf-8")
            pkg.verify_w4_fault_source(root)

            # Thiếu marker W4 -> FAIL.
            (root / "src" / "config" / "fault-injection.ts").write_text("post_write_crash", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "fault-injection W4-01"):
                pkg.verify_w4_fault_source(root)

            # Consumer ZIP đủ marker -> PASS.
            good_zip = root / "good-consumer.zip"
            with zipfile.ZipFile(good_zip, "w") as zf:
                zf.writestr("dist/config/fault-injection.js", good_fi)
                zf.writestr("dist/handlers/consumer.handler.js", good_ch)
            pkg.verify_w4_fault_artifact_zip(good_zip)

            # Consumer ZIP cũ (thiếu SIGKILL / post_write_timeout) -> FAIL.
            bad_zip = root / "bad-consumer.zip"
            with zipfile.ZipFile(bad_zip, "w") as zf:
                zf.writestr("dist/config/fault-injection.js", "post_write_crash")
                zf.writestr("dist/handlers/consumer.handler.js", "injectPostWriteFault")
            with self.assertRaisesRegex(RuntimeError, "fault-injection W4-01"):
                pkg.verify_w4_fault_artifact_zip(bad_zip)


if __name__ == "__main__":
    unittest.main()
