"""The One-Line Laugh-Off entry.

The program writes a single funny line to ``entry.txt`` in the
output directory (``$MAKEFUN_OUTPUT_DIR`` when set, else ``/output``).

What the gate demands: ``/output/entry.txt`` must be UTF-8 text of
1 to 200 characters and not only white space. This program holds
itself to a stricter bar — the line must be exactly one line, with
no control characters, no Unicode line or paragraph separators, no
invisible format characters, and no leading or trailing whitespace.

The directory is never deleted. Its contents are emptied first,
then the entry is staged in a temporary file inside that directory
and published with a rename, so a reader never sees a half-written
file. Every write is fsynced and read back, and the finished file
is mode 0644 so the grader can read it as a different user. The
line is fixed, so repeated runs produce identical bytes.
"""

import os
import shutil
import stat
import tempfile
import unicodedata

LINE = (
    "I asked the AI to write my dating profile. "
    "It just wrote 'good luck' and closed the tab."
)

DEFAULT_DIR = "/output"
ENTRY_FILE = "entry.txt"
STAGE_PREFIX = ".entry-"
STAGE_SUFFIX = ".tmp"


def _output_dir():
    """Directory to write into: env override, blank falls back."""
    raw = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if raw is None:
        return DEFAULT_DIR
    stripped = raw.strip()
    return stripped or DEFAULT_DIR


def _is_gate_clean(text):
    """True when a line passes the gate with room to spare.

    Length 1..200, not blank, no surrounding whitespace, and no
    character from the control, format, line-separator or
    paragraph-separator categories anywhere in it.
    """
    if not isinstance(text, str):
        return False
    if not 1 <= len(text) <= 200:
        return False
    if not text.strip():
        return False
    if text != text.strip():
        return False
    for char in text:
        if unicodedata.category(char) in ("Cc", "Cf", "Zl", "Zp"):
            return False
    return True


def _empty_dir(path):
    """Delete what is inside a directory, leaving the directory.

    Failures are swallowed on purpose: a file that refuses to go
    must not stop the entry from being written.
    """
    try:
        entries = os.listdir(path)
    except OSError:
        return
    for name in entries:
        target = os.path.join(path, name)
        try:
            if os.path.isdir(target) and not os.path.islink(target):
                shutil.rmtree(target)
            else:
                os.unlink(target)
        except OSError:
            continue


def _verify_file(path, wanted):
    """Confirm a file holds exactly the wanted bytes, valid as a line."""
    with open(path, "rb") as handle:
        actual = handle.read()
    if actual != wanted:
        raise SystemExit("read-back mismatch in %s" % path)
    try:
        text = actual.decode("utf-8")
    except UnicodeDecodeError:
        raise SystemExit("read-back is not valid UTF-8 in %s" % path)
    if not _is_gate_clean(text):
        raise SystemExit("read-back fails the gate check in %s" % path)


def _stage_temp(out_dir, data):
    """Write the bytes to a fresh temp file in the output directory.

    Returns the temp path. The file is chmodded 0644, flushed,
    fsynced and read back before the caller promotes it.
    """
    fd, tmp_path = tempfile.mkstemp(
        prefix=STAGE_PREFIX, suffix=STAGE_SUFFIX, dir=out_dir
    )
    try:
        os.chmod(tmp_path, 0o644)
        with os.fdopen(fd, "wb") as handle:
            written = handle.write(data)
            if written != len(data):
                raise SystemExit(
                    "short write: %d of %d bytes" % (written, len(data))
                )
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_path, 0o644)
        _verify_file(tmp_path, data)
        return tmp_path
    except BaseException:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def _promote(out_dir, tmp_path, data):
    """Rename the staged file into place and verify the result."""
    target = os.path.join(out_dir, ENTRY_FILE)
    os.replace(tmp_path, target)
    os.chmod(target, 0o644)

    dir_fd = os.open(out_dir, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)

    _verify_file(target, data)
    mode = stat.S_IMODE(os.stat(target).st_mode)
    if mode != 0o644:
        raise SystemExit("output mode is not 0644: %o" % mode)


def run():
    out_dir = _output_dir()
    os.makedirs(out_dir, exist_ok=True)

    if not _is_gate_clean(LINE):
        raise SystemExit("entry line fails the gate check")

    data = LINE.encode("utf-8")
    _empty_dir(out_dir)
    tmp_path = _stage_temp(out_dir, data)
    try:
        _promote(out_dir, tmp_path, data)
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


if __name__ == "__main__":
    run()
