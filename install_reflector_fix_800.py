#!/usr/bin/env python3
"""Install the original-bootstrap SVXLink reflector dashboard fix (800 lines)."""

from pathlib import Path
from datetime import datetime
import ast
import os
import stat
import subprocess
import sys
import tempfile

BASE = Path('/opt/dashboard')
SERVICES = BASE / 'services'
STATUS_FILE = SERVICES / 'status_service.py'
TEMPLATE_FILE = BASE / 'templates' / 'status.html'
TRACKER_FILE = SERVICES / 'reflector_state_service.py'
LOG_FILE = Path('/var/log/svxlink')
STATE_DIR = Path('/var/lib/svxlink')

IMPORT_LINE = 'from services.reflector_state_service import get_reflector_state'
IMPORT_MARKER = 'from services.log_service import ('
START_MARKER = 'def get_connected_reflector(model=None):'
END_MARKER = 'def get_radio_state(selected_port='

TEMPLATE_OLD_CONDITION = "{% if status.reflector and status.reflector != 'Disconnected' %}"
TEMPLATE_NEW_CONDITION = "{% if status.reflector and status.reflector|lower|trim not in ['disconnected', 'not connected', 'unknown', 'none'] %}"

TRACKER_CODE = r'''#!/usr/bin/env python3
"""Persistent reflector connection state tracker."""

from pathlib import Path
import json
import os
import threading

from services.log_service import read_recent_svxlink_log_lines

LOG_FILE = Path("/var/log/svxlink")
STATE_FILE = Path("/var/lib/svxlink/reflector_dashboard_state.json")
_LOCK = threading.Lock()


class ReflectorStateTracker:
    def __init__(self):
        self.state = "unknown"
        self.offset = 0
        self.log_identity = None
        self.initialised = False

    def _identity(self, stat_result):
        return f"{stat_result.st_dev}:{stat_result.st_ino}"

    def _process_line(self, line):
        lower = line.lower()
        if "reflectorlogic" not in lower:
            return

        if any(term in lower for term in (
            "disconnected", "connection failed", "connection lost",
            "server closed connection", "authentication failed",
            "heartbeat timeout",
        )):
            self.state = "not connected"
        elif any(term in lower for term in (
            "authentication ok", "connection established", "connected to",
            "reflector connected",
        )):
            self.state = "connected"

    def _recover_history(self):
        # Original bootstrap recovery scan: latest 800 log lines only.
        lines = read_recent_svxlink_log_lines(800)
        self.state = "unknown"
        for line in lines:
            self._process_line(line)
        if self.state == "unknown" and lines:
            self.state = "not connected"

    def _load_state(self):
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            self.state = data.get("state", "unknown")
            self.offset = int(data.get("offset", 0))
            self.log_identity = data.get("log_identity")
            if self.state not in ("connected", "not connected", "unknown"):
                raise ValueError("Invalid saved reflector state")
            if self.offset < 0:
                raise ValueError("Invalid saved log offset")
        except Exception:
            self.state = "unknown"
            self.offset = 0
            self.log_identity = None

    def _save_state(self):
        data = {
            "state": self.state,
            "offset": self.offset,
            "log_identity": self.log_identity,
        }
        temporary = STATE_FILE.with_suffix(".tmp")
        try:
            temporary.write_text(json.dumps(data), encoding="utf-8")
            os.replace(temporary, STATE_FILE)
        except Exception:
            try:
                temporary.unlink(missing_ok=True)
            except Exception:
                pass

    def update(self):
        with _LOCK:
            try:
                stat_result = LOG_FILE.stat()
                identity = self._identity(stat_result)
            except OSError:
                return self.state

            if not self.initialised:
                self._load_state()
                self.initialised = True

            # Rebuild after log rotation or truncation.
            if self.log_identity != identity or stat_result.st_size < self.offset:
                self._recover_history()
                self.log_identity = identity
                self.offset = stat_result.st_size
                self._save_state()
                return self.state

            try:
                with LOG_FILE.open("r", encoding="utf-8", errors="replace") as log:
                    log.seek(self.offset)
                    for line in log:
                        self._process_line(line)
                    self.offset = log.tell()
            except OSError:
                return self.state

            self._save_state()
            return self.state


_tracker = ReflectorStateTracker()


def get_reflector_state():
    return _tracker.update()
'''

NEW_FUNCTION = '''def get_connected_reflector(model=None):
    """Use persistent reflector state, with the original 800-line fallback."""

    reflector_name = "Connected"
    if model:
        candidate = model.get("reflector", {}).get("name")
        if candidate and str(candidate).strip().lower() != "none":
            reflector_name = str(candidate).strip()

    try:
        state = get_reflector_state()
        if state == "connected":
            return reflector_name
        if state == "not connected":
            return "not connected"
    except Exception:
        pass

    # Original bootstrap fallback: inspect the latest 800 log lines.
    lines = read_recent_svxlink_log_lines(800)
    if not lines:
        return "unknown"

    connected_terms = (
        "authentication ok", "connected to", "connection established",
        "reflector connected",
    )
    disconnected_terms = (
        "disconnected", "connection failed", "connection lost",
        "server closed connection", "authentication failed",
        "heartbeat timeout",
    )

    for line in reversed(lines[-800:]):
        lower = line.lower()
        if "reflectorlogic" not in lower:
            continue
        if any(term in lower for term in disconnected_terms):
            return "not connected"
        if any(term in lower for term in connected_terms):
            return reflector_name
    return "not connected"


'''


def stop(message):
    print(f'ERROR: {message}')
    print('Installation stopped. The dashboard has not been restarted.')
    raise SystemExit(1)


def atomic_write(path, content, mode=0o644):
    fd, temp_name = tempfile.mkstemp(prefix=path.name + '.', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(content)
        os.chmod(temp_name, mode)
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def restore_file(path, original_bytes, original_stat):
    if original_bytes is None:
        path.unlink(missing_ok=True)
        return
    path.write_bytes(original_bytes)
    if original_stat is not None:
        os.chown(path, original_stat.st_uid, original_stat.st_gid)
        os.chmod(path, stat.S_IMODE(original_stat.st_mode))


print('SVXLink reflector dashboard fix - original 800-line version')
print('Checking the dashboard installation...')

if os.geteuid() != 0:
    stop('Please run this installer using: sudo python3 install_reflector_fix_800.py')
if not STATUS_FILE.is_file():
    stop(f'Cannot find {STATUS_FILE}')
if not TEMPLATE_FILE.is_file():
    stop(f'Cannot find {TEMPLATE_FILE}')
if not (SERVICES / 'log_service.py').is_file():
    stop(f'Cannot find {SERVICES / "log_service.py"}')
if not LOG_FILE.is_file():
    stop(f'Cannot find {LOG_FILE}')
if not STATE_DIR.is_dir():
    stop(f'Cannot find {STATE_DIR}')

original_status = STATUS_FILE.read_bytes()
original_template = TEMPLATE_FILE.read_bytes()
original_tracker = TRACKER_FILE.read_bytes() if TRACKER_FILE.exists() else None
original_tracker_stat = TRACKER_FILE.stat() if TRACKER_FILE.exists() else None
original_status_stat = STATUS_FILE.stat()
original_template_stat = TEMPLATE_FILE.stat()

# Validate the expected dashboard layout before changing any files.
try:
    original_text = original_status.decode('utf-8')
    start = original_text.find(START_MARKER)
    end = original_text.find(END_MARKER, start)
    if start == -1 or end == -1 or end <= start:
        stop('Could not safely locate the reflector function in status_service.py.')

    updated = original_text
    if IMPORT_LINE not in updated:
        if IMPORT_MARKER not in updated:
            stop('Could not safely locate the log_service import in status_service.py.')
        updated = updated.replace(IMPORT_MARKER, IMPORT_LINE + '\n\n' + IMPORT_MARKER, 1)

    start = updated.find(START_MARKER)
    end = updated.find(END_MARKER, start)
    if start == -1 or end == -1 or end <= start:
        stop('The reflector function boundaries changed unexpectedly.')
    updated = updated[:start] + NEW_FUNCTION + updated[end:]
    ast.parse(updated)
    ast.parse(TRACKER_CODE)

    template_text = original_template.decode('utf-8')
    if TEMPLATE_OLD_CONDITION in template_text:
        updated_template = template_text.replace(TEMPLATE_OLD_CONDITION, TEMPLATE_NEW_CONDITION, 1)
    elif all(term in template_text.lower() for term in ('not connected', 'unknown', 'disconnected', 'reflector-disconnected')):
        # The template already contains the red-state correction.
        updated_template = template_text
    else:
        stop('Could not safely identify the reflector colour condition in templates/status.html.')
except SystemExit:
    raise
except Exception as exc:
    stop(f'Pre-installation check failed: {exc}')

stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
status_backup = STATUS_FILE.with_name(f'status_service.py.backup_{stamp}')
tracker_backup = (
    TRACKER_FILE.with_name(f'reflector_state_service.py.backup_{stamp}')
    if original_tracker is not None else None
)
template_backup = (
    TEMPLATE_FILE.with_name(f'status.html.backup_{stamp}')
    if updated_template != original_template.decode('utf-8') else None
)

try:
    status_backup.write_bytes(original_status)
    if tracker_backup is not None:
        tracker_backup.write_bytes(original_tracker)
    if template_backup is not None:
        template_backup.write_bytes(original_template)

    atomic_write(TRACKER_FILE, TRACKER_CODE, 0o644)
    atomic_write(STATUS_FILE, updated, stat.S_IMODE(original_status_stat.st_mode))
    os.chown(STATUS_FILE, original_status_stat.st_uid, original_status_stat.st_gid)
    if template_backup is not None:
        atomic_write(TEMPLATE_FILE, updated_template, stat.S_IMODE(original_template_stat.st_mode))
        os.chown(TEMPLATE_FILE, original_template_stat.st_uid, original_template_stat.st_gid)

    ast.parse(STATUS_FILE.read_text(encoding='utf-8'))
    ast.parse(TRACKER_FILE.read_text(encoding='utf-8'))

    permission_test = subprocess.run(
        ['sudo', '-u', 'svxlink', 'test', '-w', str(STATE_DIR)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if permission_test.returncode != 0:
        raise RuntimeError(
            f'The svxlink user cannot write to {STATE_DIR}. Correct its permissions first.'
        )

    test_code = (
        'from services.reflector_state_service import get_reflector_state; '
        'from services.status_service import get_connected_reflector; '
        'print("Tracker state:", get_reflector_state()); '
        'print("Dashboard state:", get_connected_reflector())'
    )
    test = subprocess.run(
        ['sudo', '-u', 'svxlink', 'python3', '-c', test_code],
        cwd=str(BASE), text=True,
    )
    if test.returncode != 0:
        raise RuntimeError('The dashboard import/function test failed.')

except Exception as exc:
    print('\nInstallation failed. Restoring the original files...')
    try:
        restore_file(STATUS_FILE, original_status, original_status_stat)
        restore_file(TEMPLATE_FILE, original_template, original_template_stat)
        restore_file(TRACKER_FILE, original_tracker, original_tracker_stat)
    except Exception as restore_exc:
        stop(
            f'Installation failed: {exc}. Automatic restoration also failed: '
            f'{restore_exc}. Keep the timestamped backups for manual recovery.'
        )
    stop(f'Installation failed; original files have been restored: {exc}')

print('\nINSTALLATION AND TESTS COMPLETED SUCCESSFULLY.')
print(f'Original status_service.py backup: {status_backup}')
if template_backup:
    print(f'Original status.html backup: {template_backup}')
else:
    print('status.html already had the red disconnected-state correction.')
if tracker_backup:
    print(f'Previous tracker backup: {tracker_backup}')
else:
    print('No previous tracker file existed; no tracker backup was needed.')
print('\nBoth history scans use the latest 800 log lines.')
print('The dashboard has NOT been restarted.')
print('The SVXLink radio service has NOT been restarted.')
print('If the test results are correct, restart only the dashboard with:')
print('sudo systemctl restart svxlink-dash.service')
