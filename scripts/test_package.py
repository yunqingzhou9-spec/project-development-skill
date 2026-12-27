"""Offline regression tests for deterministic allowlisted Skill archives."""

import importlib.util
import json
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).with_name("package_skill.py")
loader = importlib.util.spec_from_file_location("package_skill", SCRIPT)
package = importlib.util.module_from_spec(loader)
loader.loader.exec_module(package)
REPO = SCRIPT.parent.parent


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="package-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        for path in package.RUNTIME_FILES:
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            content = "---\nmetadata:\n  version: \"2.1.0\"\n---\n" if path == "SKILL.md" else "safe runtime content for " + path + "\n"
            target.write_text(content, encoding="utf-8")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
        self.commit = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, text=True).stdout.strip()

    def build(self, name="one.zip"):
        output = self.root / name
        package.build(self.root, self.commit, output)
        return output

    def rewrite(self, source, output, transform):
        with zipfile.ZipFile(source) as current, zipfile.ZipFile(output, "w") as changed:
            for info in current.infolist():
                name, data = transform(info.filename, current.read(info.filename))
                changed.writestr(package.zip_info(name), data)

    def test_vendored_slash_command_is_narrow_exception(self):
        package.reject_leaks("vendor/ponytail/SKILL.md", b"Switch: `/ponytail lite|full|ultra`.")
        for path, data in [("SKILL.md", b"`/ponytail lite|full|ultra`"),
                           ("vendor/ponytail/SKILL.md", b"`/ponytail lite|full|ultra` /Users/private/secret"),
                           ("vendor/ponytail/SKILL.md", b"/ponytail/secret")]:
            with self.assertRaises(package.PackageError):
                package.reject_leaks(path, data)

    def test_release_has_authoritative_package_version(self):
        skill = (REPO / "SKILL.md").read_bytes()
        self.assertEqual(package.package_version(skill), "3.0.1")
        first_title = (REPO / "references/PROTOCOL.md").read_text(encoding="utf-8").splitlines()[0]
        self.assertNotRegex(first_title, r"\d+\.\d+\.\d+")

    def test_distributed_policy_disables_implicit_use_and_keeps_manual_entry(self):
        import yaml  # Development dependency only.

        policy_path = "agents/openai.yaml"
        (self.root / policy_path).write_bytes((REPO / policy_path).read_bytes())
        self.git("add", policy_path)
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "use distribution policy")
        self.commit = self.git("rev-parse", "HEAD")
        with zipfile.ZipFile(self.build()) as archive:
            metadata = yaml.safe_load(archive.read(package.ARCHIVE_ROOT + "/" + policy_path))
        self.assertIs(metadata["policy"]["allow_implicit_invocation"], False)
        self.assertIn("$" + package.SKILL_NAME, metadata["interface"]["default_prompt"])

    def test_frontend_design_is_not_bundled_or_required(self):
        removed = ("FRONTEND_QUALITY.md", "pure-minimal-2.0.md")
        with zipfile.ZipFile(self.build()) as archive:
            members = {Path(name).name for name in archive.namelist()}
        for name in removed:
            self.assertNotIn(name, members)
            self.assertFalse((REPO / "references" / name).exists())
        for path in package.RUNTIME_FILES:
            if path.endswith(".md"):
                content = (REPO / path).read_text(encoding="utf-8").lower()
                for name in removed:
                    self.assertNotIn(name.lower(), content, path)

    def test_runtime_has_exactly_five_governance_templates(self):
        templates = sorted(path for path in package.RUNTIME_FILES if path.startswith("templates/"))
        self.assertEqual(templates, [
            "templates/AGENTS.template.md",
            "templates/DECISIONS.template.md",
            "templates/PROJECT_STATE.template.md",
            "templates/SPEC.template.md",
            "templates/TASK.template.md",
        ])
        self.assertFalse((REPO / "templates/TASK-LIGHTWEIGHT.template.md").exists())

    def test_runtime_members_are_real_and_privacy_scanned(self):
        for path in package.RUNTIME_FILES:
            with self.subTest(path=path):
                self.assertTrue((REPO / path).is_file())
                package.reject_leaks(path, (REPO / path).read_bytes())

    def test_version_parser_accepts_semver_prerelease_and_block_scalar(self):
        data = b'---\ndescription: >-\n  human readable text\nmetadata:\n  version: "2.1.0-dev.1"\n---\n# Body\n'
        self.assertEqual(package.package_version(data), "2.1.0-dev.1")

    def test_version_parser_rejects_missing_wrong_or_duplicate_keys(self):
        invalid = (
            b'---\nname: example\n---\nversion: "2.1.0"\n',
            b'---\nversion: "2.1.0"\nmetadata:\n  name: x\n---\n',
            b'---\nmetadata:\n  version: "2.1.0"\n  version: "2.1.1"\n---\n',
            b'---\nmetadata:\n  nested:\n    version: "2.1.0"\n---\n',
            b'---\nmetadata:\n  version: "2.1.0"\nmetadata:\n  name: duplicate\n---\n',
        )
        for data in invalid:
            with self.subTest(data=data), self.assertRaises(package.PackageError):
                package.package_version(data)

    def test_version_parser_rejects_invalid_semver(self):
        for version in ("2.1", "02.1.0", "2.1.0-dev.01", "2.1.0+bad value"):
            data = ("---\nmetadata:\n  version: \"%s\"\n---\n" % version).encode()
            with self.subTest(version=version), self.assertRaises(package.PackageError):
                package.package_version(data)

    def test_deterministic_build_and_exact_allowlist(self):
        first, second = self.build("one.zip"), self.build("two.zip")
        self.assertEqual(first.read_bytes(), second.read_bytes())
        with zipfile.ZipFile(first) as archive:
            expected = {package.ARCHIVE_ROOT + "/" + path for path in package.RUNTIME_FILES}
            expected.add(package.ARCHIVE_ROOT + "/" + package.MANIFEST_PATH)
            self.assertEqual(set(archive.namelist()), expected)
            manifest = json.loads(archive.read(package.ARCHIVE_ROOT + "/" + package.MANIFEST_PATH))
            self.assertEqual(manifest["source_commit"], self.commit)
            self.assertEqual(manifest["version"], "2.1.0")
            self.assertEqual([item["path"] for item in manifest["files"]], sorted(package.RUNTIME_FILES))

    def test_rejects_extra_member(self):
        archive = self.build()
        with zipfile.ZipFile(archive, "a") as changed:
            changed.writestr(package.zip_info(package.ARCHIVE_ROOT + "/PROJECT_STATE.md"), b"governance")
        with self.assertRaises(package.PackageError):
            package.verify(self.root, self.commit, archive)

    def test_rejects_unsafe_member(self):
        archive, changed = self.build(), self.root / "unsafe.zip"
        target = package.ARCHIVE_ROOT + "/" + package.RUNTIME_FILES[0]
        self.rewrite(archive, changed, lambda name, data: ("../LICENSE", data) if name == target else (name, data))
        with self.assertRaises(package.PackageError):
            package.verify(self.root, self.commit, changed)

    def test_rejects_symlink_member(self):
        archive, changed = self.build(), self.root / "symlink.zip"
        target = package.ARCHIVE_ROOT + "/" + package.RUNTIME_FILES[0]
        with zipfile.ZipFile(archive) as current, zipfile.ZipFile(changed, "w") as output:
            for info in current.infolist():
                new_info = package.zip_info(info.filename)
                if info.filename == target:
                    new_info.external_attr = 0o120777 << 16
                output.writestr(new_info, current.read(info.filename))
        with self.assertRaises(package.PackageError):
            package.verify(self.root, self.commit, changed)

    def test_rejects_hash_or_version_tamper(self):
        archive, changed = self.build(), self.root / "tampered.zip"
        target = package.ARCHIVE_ROOT + "/SKILL.md"
        self.rewrite(archive, changed, lambda name, data: (name, data + b"tampered") if name == target else (name, data))
        with self.assertRaises(package.PackageError):
            package.verify(self.root, self.commit, changed)

    def test_rejects_wrong_source_commit(self):
        archive = self.build()
        (self.root / "LICENSE").write_text("new source bytes\n", encoding="utf-8")
        self.git("add", "LICENSE")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", "commit", "-qm", "next")
        next_commit = self.git("rev-parse", "HEAD")
        with self.assertRaises(package.PackageError):
            package.verify(self.root, next_commit, archive)

    def test_rejects_source_leak(self):
        (self.root / "LICENSE").write_text("local /Users/alice/private/project\n", encoding="utf-8")
        self.git("add", "LICENSE")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", "commit", "-qm", "leak")
        leak_commit = self.git("rev-parse", "HEAD")
        with self.assertRaises(package.PackageError):
            package.build(self.root, leak_commit, self.root / "leak.zip")

    def test_rejects_maintained_runtime_and_local_path_patterns(self):
        leaks = (
            "task 01a0815b-dc59-79c0-9813-d9fa81b8d433\n",
            "cache /private/tmp/pdp/archive.zip\n",
            "account /root/.codex/state\n",
            "tool /opt/company/bin/tool\n",
            "cache /var/folders/yr/session/output\n",
            "mount /Volumes/Work Disk/project\n",
            "home C:\\Users\\alice\n",
            "project C:\\Users\\alice\\source\\project\n",
            "project D:/Users/alice/source/project\n",
            "library /Library/Application Support/Alice/project\n",
            "workspace /workspace/alice/private\n",
            "wsl /mnt/c/Users/alice/project\n",
            "drive E:\\Projects\\alice\\private\n",
            "unc \\\\server\\Users\\alice\\project\n",
            "-----BEGIN PRIVATE KEY-----\n",
        )
        for leak in leaks:
            with self.subTest(leak=leak):
                with self.assertRaises(package.PackageError):
                    package.reject_leaks("fixture", leak.encode())

    def test_rejects_current_checkout_and_user_home_patterns(self):
        with self.assertRaises(package.PackageError):
            package.reject_leaks("fixture", ("checkout " + str(REPO)).encode())
        with self.assertRaises(package.PackageError):
            package.reject_leaks("fixture", ("home " + str(Path.home())).encode())

    def test_allows_documented_path_placeholders(self):
        package.reject_leaks("fixture", b"<ABSOLUTE_LOCAL_REPOSITORY_PATH> <WINDOWS_USER_HOME> /path/to/project C:\\Users\\<USERNAME> <FULL_SOURCE_COMMIT>")
        package.reject_leaks("fixture", b"https://example.com/Library/Application/Support ssh://host/workspace/alice git://server/mnt/c/Users/alice")

    def test_packager_runtime_text_does_not_self_reject(self):
        package.reject_leaks("scripts/package_skill.py", SCRIPT.read_bytes())

    def test_rejects_representative_maintained_patterns_during_build(self):
        leaks = (
            "checkout " + str(REPO) + "\n",
            "user home " + str(Path.home()) + "\n",
            "home C:\\Users\\alice\n",
            "cache /var/folders/yr/session/output\n",
            "mount /Volumes/Workspace/project\n",
            "library /Library/Application Support/Alice/project\n",
            "workspace /workspace/alice/private\n",
            "wsl /mnt/c/Users/alice/project\n",
            "drive E:\\Projects\\alice\\private\n",
            "unc \\\\server\\Users\\alice\\project\n",
            "-----BEGIN PRIVATE KEY-----\n",
        )
        for number, leak in enumerate(leaks):
            (self.root / "LICENSE").write_text(leak, encoding="utf-8")
            self.git("add", "LICENSE")
            self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", "commit", "-qm", "path leak %d" % number)
            leak_commit = self.git("rev-parse", "HEAD")
            with self.subTest(leak=leak), self.assertRaises(package.PackageError):
                package.build(self.root, leak_commit, self.root / ("path-leak-%d.zip" % number))

    def test_failed_verification_does_not_replace_existing_archive(self):
        output = self.root / "atomic.zip"
        output.write_bytes(b"previous verified artifact")
        with mock.patch.object(package, "verify", side_effect=package.PackageError("fixture rejection")):
            with self.assertRaises(package.PackageError):
                package.build(self.root, self.commit, output)
        self.assertEqual(output.read_bytes(), b"previous verified artifact")
        self.assertEqual(list(self.root.glob(".atomic.zip.*.tmp")), [])

    def test_requires_full_source_commit(self):
        with self.assertRaises(package.PackageError):
            package.build(self.root, self.commit[:8], self.root / "short.zip")


if __name__ == "__main__":
    unittest.main(verbosity=2)
