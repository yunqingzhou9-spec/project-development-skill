#!/usr/bin/env python3
"""Resolve bundled Ponytail, stage consented updates; never execute remote code."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

BUNDLE = Path(__file__).resolve().parents[1] / 'vendor' / 'ponytail'
REPOSITORY = 'https://github.com/DietrichGebert/ponytail'
API = 'https://api.github.com/repos/DietrichGebert/ponytail/commits/main'
RAW = 'https://raw.githubusercontent.com/DietrichGebert/ponytail/'
DAY = 86400
LIMIT = 65536


def digest(data):
    return hashlib.sha256(data).hexdigest()


def safe(path):
    path = Path(path).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('Symlink paths are not supported')
    return path


def read_json(path):
    safe(path)
    data = path.read_bytes()
    if len(data) > LIMIT:
        raise ValueError('Oversized metadata')
    result = json.loads(data)
    if not isinstance(result, dict):
        raise ValueError('Metadata must be an object')
    return result


def atomic(path, data):
    safe(path)
    fd, temporary = tempfile.mkstemp(prefix='.write-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'wb') as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_json(path, value):
    atomic(path, (json.dumps(value, sort_keys=True, indent=2) + '\n').encode())


def check_content(skill, license_text):
    if not 0 < len(skill) <= LIMIT or not 0 < len(license_text) <= LIMIT:
        raise ValueError('Invalid content size')
    text = skill.decode('utf-8')
    license_value = license_text.decode('utf-8')
    if '\x00' in text or not text.startswith('---\n'):
        raise ValueError('Invalid skill document')
    parts = text.split('---', 2)
    if len(parts) != 3 or not re.search(r'^name:\s*[\"\']?ponytail[\"\']?\s*$', parts[1], re.M):
        raise ValueError('Unexpected skill identity')
    if not re.search(r'^license:\s*MIT\s*$', parts[1], re.M):
        raise ValueError('Unexpected skill license; manual review required')
    if not license_value.startswith('MIT License\n') or 'Permission is hereby granted' not in license_value:
        raise ValueError('Unexpected license; manual review required')


def verified(folder):
    safe(folder)
    meta = read_json(folder / 'SOURCE.json')
    if meta.get('repository') != REPOSITORY or not re.fullmatch('[a-f0-9]{40}', meta.get('commit', '')):
        raise ValueError('Invalid source provenance')
    files = meta.get('files')
    if not isinstance(files, dict) or set(files) != {'SKILL.md', 'LICENSE'}:
        raise ValueError('Invalid file manifest')
    contents = {}
    for name in files:
        file = safe(folder / name)
        data = file.read_bytes()
        if digest(data) != files[name]:
            raise ValueError('Local content was modified; refusing to overwrite')
        contents[name] = data
    check_content(contents['SKILL.md'], contents['LICENSE'])
    return meta


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('Redirect rejected')


def download(url):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname not in {'api.github.com', 'raw.githubusercontent.com'} or parsed.port:
        raise ValueError('Unapproved upstream')
    request = urllib.request.Request(url, headers={'User-Agent': 'Project-Development-Ponytail', 'Accept': 'application/vnd.github+json'})
    # No credentials, project data or environment tokens are transmitted.
    with urllib.request.build_opener(NoRedirect).open(request, timeout=4) as response:
        data = response.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError('Oversized response')
    return data


@contextlib.contextmanager
def locked(cache):
    safe(cache)
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = safe(cache / '.lock')
    lock.mkdir()  # Exclusive and cross-platform. Never steal an aged lock.
    try:
        yield
    finally:
        lock.rmdir()


def load_state(cache):
    path = cache / 'state.json'
    return read_json(path) if path.exists() else {'consent': None}


def resolve(cache, bundle=BUNDLE):
    base = verified(bundle)
    result = {'status': 'BUNDLED', 'path': str(bundle / 'SKILL.md'), 'commit': base['commit']}
    state = load_state(cache)
    commit = state.get('active')
    if commit:
        if not isinstance(commit, str) or not re.fullmatch('[a-f0-9]{40}', commit):
            raise ValueError('Invalid active revision')
        folder = cache / 'versions' / commit
        meta = verified(folder)
        if state.get('active_sha256') != meta['files']['SKILL.md']:
            raise ValueError('Active digest mismatch')
        result.update(status='CACHED', path=str(folder / 'SKILL.md'), commit=commit)
    return result


def fallback(cache, bundle=BUNDLE):
    try:
        return resolve(cache, bundle)
    except (OSError, ValueError, TypeError):
        meta = verified(bundle)
        return {'status': 'BUNDLED', 'path': str(bundle / 'SKILL.md'), 'commit': meta['commit']}


def operate(cache, action='resolve', consent=None, commit=None, sha256=None, reviewed=False,
            fetch=download, now=None, bundle=BUNDLE):
    try:
        cache = safe(cache)
    except ValueError as exc:
        # Unsafe cache locators must not disable the independent offline bundle.
        meta = verified(bundle)
        return {'status': 'BUNDLED', 'path': str(bundle / 'SKILL.md'),
                'commit': meta['commit'], 'update': 'FALLBACK', 'reason': str(exc)}
    now = time.time() if now is None else now
    current = fallback(cache, bundle)
    if action == 'resolve':
        # Read-only and offline; pin this result for the whole task.
        return current
    try:
        with locked(cache):
            state = load_state(cache)
            if consent is not None:
                state['consent'] = consent == 'allow'
                write_json(cache / 'state.json', state)
            if action == 'consent':
                if consent is None:
                    raise ValueError('Choose allow or deny')
                return dict(current, consent=state['consent'])
            if action == 'rollback':
                previous = state.get('previous')
                if previous is None:
                    state.pop('active', None)
                    state.pop('active_sha256', None)
                else:
                    if not re.fullmatch('[a-f0-9]{40}', previous):
                        raise ValueError('Invalid previous revision')
                    meta = verified(cache / 'versions' / previous)
                    state.update(active=previous, active_sha256=meta['files']['SKILL.md'])
                state.pop('previous', None)
                state['consent'] = False  # Avoid immediately reinstalling the version rolled back.
                write_json(cache / 'state.json', state)
                return resolve(cache, bundle)
            if action == 'activate':
                if state.get('consent') is not True:
                    raise ValueError('Automatic updates are not enabled')
                if not reviewed or not re.fullmatch('[a-f0-9]{40}', commit or ''):
                    raise ValueError('Agent content review and exact revision required')
                meta = verified(cache / 'versions' / commit)
                if sha256 != meta['files']['SKILL.md']:
                    raise ValueError('Candidate changed')
                # Re-read under the lock; another task may already have activated it.
                current = resolve(cache, bundle)
                if state.get('active') == commit:
                    return current
                if state.get('pending') != commit:
                    raise ValueError('Candidate was not staged')
                state.update(previous=state.get('active'), active=commit, active_sha256=sha256)
                state.pop('pending', None)
                write_json(cache / 'state.json', state)
                return resolve(cache, bundle)
            if action != 'check':
                raise ValueError('Unknown action')
            if state.get('consent') is None:
                return dict(current, update='NEEDS_CONSENT')
            if state.get('consent') is not True:
                return dict(current, update='DISABLED')
            # Corrupt/modified active data blocks updates, but not offline bundle use.
            current = resolve(cache, bundle)
            checked = state.get('checked_at', 0)
            if not isinstance(checked, (float, int)) or isinstance(checked, bool):
                raise ValueError('Invalid check timestamp')
            if now - checked < DAY:
                pending = state.get('pending')
                if pending and re.fullmatch('[a-f0-9]{40}', pending):
                    meta = verified(cache / 'versions' / pending)
                    return dict(current, update='REVIEW_REQUIRED', candidate_path=str(cache / 'versions' / pending / 'SKILL.md'), candidate=meta)
                return dict(current, update='THROTTLED')
            state['checked_at'] = now
            write_json(cache / 'state.json', state)  # Failed attempts also back off for a day.
            metadata = json.loads(fetch(API))
            if not isinstance(metadata, dict):
                raise ValueError('Upstream metadata must be an object')
            latest = metadata.get('sha', '')
            if not isinstance(latest, str) or not re.fullmatch('[a-f0-9]{40}', latest):
                raise ValueError('Invalid upstream commit')
            if latest == current['commit']:
                return dict(current, update='CURRENT')
            files = {name: fetch(RAW + latest + '/' + path) for name, path in
                     [('SKILL.md', 'skills/ponytail/SKILL.md'), ('LICENSE', 'LICENSE')]}
            check_content(files['SKILL.md'], files['LICENSE'])
            folder = safe(cache / 'versions' / latest)
            if folder.exists():
                meta = verified(folder)
                if any(meta['files'][name] != digest(data) for name, data in files.items()):
                    raise ValueError('Existing revision differs')
            else:
                folder.mkdir(parents=True)
                for name, data in files.items():
                    atomic(folder / name, data)
                write_json(folder / 'SOURCE.json', {'repository': REPOSITORY, 'commit': latest, 'license': 'MIT',
                                                   'files': {name: digest(data) for name, data in files.items()}})
            state['pending'] = latest
            write_json(cache / 'state.json', state)
            return dict(current, update='REVIEW_REQUIRED', candidate_path=str(folder / 'SKILL.md'), candidate=verified(folder))
    except (OSError, ValueError, TypeError, KeyError, urllib.error.URLError) as exc:
        return dict(current, update='FALLBACK', reason=str(exc))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['resolve', 'check', 'consent', 'activate', 'rollback'])
    parser.add_argument('--cache-dir', type=Path, default=Path.home() / '.cache' / 'project-development' / 'ponytail')
    parser.add_argument('--choice', choices=['allow', 'deny'])
    parser.add_argument('--commit')
    parser.add_argument('--sha256')
    parser.add_argument('--reviewed', action='store_true')
    args = parser.parse_args()
    try:
        result = operate(args.cache_dir, args.action, args.choice, args.commit, args.sha256, args.reviewed)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, TypeError) as exc:
        print(json.dumps({'status': 'ERROR', 'reason': str(exc)}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
