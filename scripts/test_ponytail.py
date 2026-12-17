"""Behavior tests: consent, trust boundary, recovery and offline distribution."""
import json
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import ponytail as p


class PonytailTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = Path(self.tmp.name).resolve() / 'cache'
        self.calls = []
        self.commit = 'a' * 40
        self.skill = (p.BUNDLE / 'SKILL.md').read_bytes()
        self.license = (p.BUNDLE / 'LICENSE').read_bytes()

    def fetch(self, url):
        self.calls.append(url)
        if url == p.API:
            return json.dumps({'sha': self.commit}).encode()
        return self.skill if url.endswith('SKILL.md') else self.license

    def op(self, action='check', **kwargs):
        return p.operate(self.cache, action, fetch=self.fetch, now=100000, **kwargs)

    def enable(self):
        self.op('consent', consent='allow')

    def stage(self):
        self.enable()
        result = self.op()
        self.assertEqual(result['update'], 'REVIEW_REQUIRED')
        return result['candidate']['files']['SKILL.md']

    def activate(self):
        sha = self.stage()
        result = self.op('activate', commit=self.commit, sha256=sha, reviewed=True)
        self.assertEqual(result['status'], 'CACHED')

    def test_offline_resolve_no_writes(self):
        result = self.op('resolve')
        self.assertEqual(result['status'], 'BUNDLED')
        self.assertFalse(self.cache.exists())
        self.assertFalse(self.calls)

    def test_first_use_and_denial_never_network(self):
        self.assertEqual(self.op()['update'], 'NEEDS_CONSENT')
        self.op('consent', consent='deny')
        self.assertEqual(self.op()['update'], 'DISABLED')
        self.assertFalse(self.calls)

    def test_stage_does_not_activate_without_review(self):
        sha = self.stage()
        self.assertEqual(self.op('resolve')['status'], 'BUNDLED')
        self.assertEqual(len(self.calls), 3)
        self.assertTrue(all(self.commit in url for url in self.calls[1:]))
        self.assertEqual(self.op('activate', commit=self.commit, sha256=sha)['update'], 'FALLBACK')
        self.assertEqual(self.op('activate', commit=self.commit, sha256='0'*64, reviewed=True)['update'], 'FALLBACK')
        self.assertEqual(self.op('resolve')['status'], 'BUNDLED')

    def test_pending_is_reoffered_without_network(self):
        self.stage()
        self.calls.clear()
        self.assertEqual(self.op()['update'], 'REVIEW_REQUIRED')
        self.assertFalse(self.calls)

    def test_activate_then_rollback_to_bundle(self):
        self.activate()
        before = (p.BUNDLE / 'SKILL.md').read_bytes()
        self.assertEqual(self.op('rollback')['status'], 'BUNDLED')
        self.assertEqual(self.op()['update'], 'DISABLED')
        self.assertEqual((p.BUNDLE / 'SKILL.md').read_bytes(), before)

    def test_second_update_rollback_retains_previous(self):
        self.activate()
        first = self.commit
        self.commit = 'b' * 40
        result = p.operate(self.cache, 'check', fetch=self.fetch, now=200000)
        sha = result['candidate']['files']['SKILL.md']
        self.op('activate', commit=self.commit, sha256=sha, reviewed=True)
        self.assertEqual(self.op('rollback')['commit'], first)

    def test_reactivation_is_idempotent_preserves_rollback(self):
        self.activate()
        first = self.commit
        self.commit = 'b' * 40
        result = p.operate(self.cache, 'check', fetch=self.fetch, now=200000)
        sha = result['candidate']['files']['SKILL.md']
        self.op('activate', commit=self.commit, sha256=sha, reviewed=True)
        repeated = self.op('activate', commit=self.commit, sha256=sha, reviewed=True)
        self.assertEqual(repeated['status'], 'CACHED')
        self.assertEqual(self.op('rollback')['commit'], first)

    def test_checker_refreshes_prelock_observation(self):
        stale = self.op('resolve')
        self.activate()
        with patch.object(p, 'fallback', return_value=stale):
            result = p.operate(self.cache, 'check', fetch=self.fetch, now=200000)
        self.assertEqual(result['update'], 'CURRENT')
        self.assertEqual(result['commit'], self.commit)
        self.assertNotIn('pending', p.load_state(self.cache))

    def test_network_error_throttled_and_fallback(self):
        self.enable()
        with patch.object(p, 'download'):
            def fail(url):
                raise OSError('offline')
            result = p.operate(self.cache, 'check', fetch=fail, now=100000)
        self.assertEqual(result['update'], 'FALLBACK')
        self.assertEqual(self.op()['update'], 'THROTTLED')
        self.assertFalse(self.calls)

    def test_malformed_candidate_never_replaces_active(self):
        self.activate()
        active = self.op('resolve')
        self.commit = 'b' * 40
        self.skill = b'not a skill'
        result = p.operate(self.cache, 'check', fetch=self.fetch, now=200000)
        self.assertEqual(result['update'], 'FALLBACK')
        self.assertEqual(self.op('resolve'), active)

    def test_wrong_identity_or_license_rejected(self):
        for skill, license_text in [(self.skill.replace(b'name: ponytail',b'name: other'),self.license), (self.skill,b'other license'),(self.skill.replace(b'license: MIT',b'license: GPL'),self.license),(b'x'*65537,self.license)]:
            with self.assertRaises(ValueError):
                p.check_content(skill,license_text)

    def test_modified_active_content_is_preserved(self):
        self.activate()
        file = self.cache / 'versions' / self.commit / 'SKILL.md'
        file.write_text('user changes')
        self.assertEqual(self.op('resolve')['status'], 'BUNDLED')
        result = p.operate(self.cache, 'check', fetch=self.fetch, now=200000)
        self.assertEqual(result['update'], 'FALLBACK')
        self.assertEqual(file.read_text(), 'user changes')

    def test_busy_lock_uses_current_without_stealing(self):
        self.enable()
        (self.cache / '.lock').mkdir()
        self.assertEqual(self.op()['update'], 'FALLBACK')
        self.assertTrue((self.cache / '.lock').is_dir())
        self.assertFalse(self.calls)

    def test_symlink_cache_is_rejected(self):
        target = Path(self.tmp.name).resolve() / 'target'
        target.mkdir()
        self.cache.symlink_to(target, target_is_directory=True)
        self.assertEqual(self.op()['update'], 'FALLBACK')
        self.assertEqual(list(target.iterdir()), [])
        command = [sys.executable, str(Path(p.__file__).resolve()), 'check', '--cache-dir', str(self.cache)]
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        value = json.loads(result.stdout)
        self.assertEqual(value['update'], 'FALLBACK')
        self.assertEqual(Path(value['path']).read_bytes(), self.skill)

    def test_symlink_revision_not_written(self):
        self.enable()
        target = Path(self.tmp.name).resolve() / 'target'
        target.mkdir()
        versions = self.cache / 'versions'
        versions.symlink_to(target, target_is_directory=True)
        self.assertEqual(self.op()['update'], 'FALLBACK')
        self.assertEqual(list(target.iterdir()), [])

    def test_corrupt_state_does_not_network(self):
        self.enable()
        (self.cache / 'state.json').write_text('{')
        self.assertEqual(self.op()['update'], 'FALLBACK')
        self.assertFalse(self.calls)

    def test_nonobject_remote_json_falls_back(self):
        for value in [b'[]', b'null', b'"text"', b'42', b'true']:
            with self.subTest(value=value), tempfile.TemporaryDirectory() as temp:
                cache = Path(temp).resolve() / 'cache'
                p.operate(cache, 'consent', consent='allow')
                result = p.operate(cache, 'check', fetch=lambda url: value, now=100000)
                self.assertEqual(result['update'], 'FALLBACK')
                self.assertEqual(result['status'], 'BUNDLED')

    def test_invalid_remote_sha(self):
        self.enable()
        self.commit = '../escape'
        self.assertEqual(self.op()['update'], 'FALLBACK')
        self.assertEqual(len(self.calls), 1)

    def test_source_is_original_and_manifest_exact(self):
        meta = p.verified(p.BUNDLE)
        self.assertEqual(meta['repository'], p.REPOSITORY)
        self.assertEqual(set(meta['files']), {'SKILL.md','LICENSE'})


if __name__ == '__main__':
    unittest.main()
