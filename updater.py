"""Checks GitHub Releases for a newer MusicRanked and installs it over this copy."""
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

import requests

# Raise this for every release, and tag the release to match (for example v2.1.0)
VERSION = '2.1.0'
REPO = 'cozyreplay/musicranked'

# Exit status that tells start.sh and start.bat to start the app again
RESTART_CODE = 42

APP_DIR = os.path.dirname(os.path.abspath(__file__))
BACKUP_DIR = os.path.join(APP_DIR, '.update-backup')

# An update may only write these, so the library and .venv are never touched
UPDATABLE_FILES = {'app.py', 'updater.py', 'requirements.txt', 'start.sh', 'start.bat', 'README.md', 'LICENSE'}
UPDATABLE_FOLDERS = {'templates', 'static', 'logo'}

CACHE_SECONDS = 3600  # GitHub allows 60 anonymous requests an hour
_cache = {'time': 0, 'release': None}
_install_lock = threading.Lock()


class UpdateError(Exception):
    """A failure with a message that can be shown to the user."""


def parse_version(tag):
    """'v2.1' becomes (2, 1, 0); None if the tag is not a plain version number."""
    parts = tag.strip().lstrip('vV').split('.')
    if len(parts) > 3 or not all(part.isdigit() for part in parts):
        return None
    return tuple(int(part) for part in parts) + (0,) * (3 - len(parts))


def latest_release(force=False):
    """The newest published release, or None if there are none."""
    if not force and _cache['time'] and time.time() - _cache['time'] < CACHE_SECONDS:
        return _cache['release']
    try:
        response = requests.get(
            f'https://api.github.com/repos/{REPO}/releases/latest',
            headers={'Accept': 'application/vnd.github+json'},
            timeout=10
        )
        if response.status_code == 404:
            release = None
        else:
            response.raise_for_status()
            release = response.json()
    except (requests.RequestException, ValueError) as e:
        print('Error checking for updates:', e)
        raise UpdateError('Could not reach GitHub. Check your connection and try again.')
    _cache.update(time=time.time(), release=release)
    return release


def check(force=False):
    release = latest_release(force)
    tag = release['tag_name'] if release else ''
    version = parse_version(tag)
    return {
        'current': VERSION,
        # Written like VERSION, so a tag such as v2.1 reads as 2.1.0
        'latest': '.'.join(map(str, version)) if version else VERSION,
        'available': bool(version and version > parse_version(VERSION)),
        'notes': ((release or {}).get('body') or '').strip()[:600]
    }


def is_updatable(path):
    parts = path.split('/')
    if any(part in ('', '.', '..') or '\\' in part or ':' in part for part in parts):
        return False
    if len(parts) == 1:
        return path in UPDATABLE_FILES
    return parts[0] in UPDATABLE_FOLDERS


def download(release):
    """The release zip: the attached MusicRanked asset, or else GitHub's source zip."""
    asset = next((a for a in release.get('assets', [])
                  if a['name'].startswith('MusicRanked') and a['name'].endswith('.zip')), None)
    url = asset['browser_download_url'] if asset else release['zipball_url']
    response = requests.get(url, timeout=60)
    response.raise_for_status()
    digest = (asset or {}).get('digest') or ''
    if digest.startswith('sha256:') and hashlib.sha256(response.content).hexdigest() != digest[7:]:
        raise UpdateError('The download was damaged. Please try again.')
    return response.content


def read_files(data):
    """{path: contents} for everything in the zip that an update may write."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = [name for name in archive.namelist() if not name.endswith('/')]
        # Both kinds of zip keep the app inside one top folder
        roots = sorted((name[:-len('app.py')] for name in names
                        if name == 'app.py' or name.endswith('/app.py')), key=len)
        if not roots:
            raise UpdateError('That release does not contain MusicRanked.')
        root = roots[0]
        return {
            name[len(root):]: archive.read(name)
            for name in names
            if name.startswith(root) and is_updatable(name[len(root):])
        }


def install_requirements(contents):
    """Runs pip before any file changes, so a failure leaves the old version working."""
    try:
        with open(os.path.join(APP_DIR, 'requirements.txt'), 'rb') as f:
            if f.read().split() == contents.split():
                return
    except FileNotFoundError:
        pass
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, 'requirements.txt')
        with open(path, 'wb') as f:
            f.write(contents)
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-r', path], check=True, timeout=600)


def write_file(path, contents):
    """Replaces a file in one step, so it is never left half written."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = path + '.new'
    with open(temp, 'wb') as f:
        f.write(contents)
    if os.path.exists(path):
        shutil.copymode(path, temp)
    os.replace(temp, path)


def replace_files(files):
    """Writes the new files, keeping the old ones and putting them back if anything fails."""
    shutil.rmtree(BACKUP_DIR, ignore_errors=True)
    changed = []
    try:
        for name, contents in files.items():
            target = os.path.join(APP_DIR, *name.split('/'))
            existed = os.path.exists(target)
            if existed:
                backup = os.path.join(BACKUP_DIR, *name.split('/'))
                os.makedirs(os.path.dirname(backup), exist_ok=True)
                shutil.copy2(target, backup)
            write_file(target, contents)
            changed.append((name, target, existed))
    except OSError:
        for name, target, existed in reversed(changed):
            if existed:
                shutil.copy2(os.path.join(BACKUP_DIR, *name.split('/')), target)
            else:
                os.remove(target)
        raise


def install(before_replace=None):
    """Installs the latest release and returns its version number."""
    if os.path.isdir(os.path.join(APP_DIR, '.git')):
        raise UpdateError('This copy is a git checkout. Update it with "git pull".')
    if not _install_lock.acquire(blocking=False):
        raise UpdateError('An update is already being installed.')
    try:
        result = check(force=True)
        if not result['available']:
            raise UpdateError('You already have the latest version.')
        files = read_files(download(latest_release()))
        # Refuse a release that could not start
        for name, contents in files.items():
            if name.endswith('.py'):
                compile(contents, name, 'exec')
        if 'requirements.txt' in files:
            install_requirements(files['requirements.txt'])
        if before_replace:
            before_replace()
        replace_files(files)
        return result['latest']
    except UpdateError:
        raise
    except Exception as e:
        print('Error installing update:', e)
        raise UpdateError('The update could not be installed. See the server window for details.')
    finally:
        _install_lock.release()


def can_restart():
    """True when a launcher script is waiting to start the app again."""
    return os.environ.get('MUSICRANKED_LAUNCHER') == '1'


def restart_soon():
    # The delay lets the reply reach the browser first
    threading.Timer(1.0, os._exit, [RESTART_CODE]).start()
