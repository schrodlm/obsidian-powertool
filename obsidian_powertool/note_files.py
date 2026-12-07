"""Reading a note's file to change it, and writing it so that a failure halfway leaves the note as it was."""

import contextlib
import os
import shutil
import tempfile
from pathlib import Path

try:
    import fcntl
except ImportError:
    # Windows has no such lock; two commands writing one note at the same moment are then not kept apart.
    fcntl = None

from obsidian_powertool.errors import VaultError

# The mark some editors put at the very start of a file; a note's content starts after it.
BYTE_ORDER_MARK = '\ufeff'


def read(note_file: Path) -> str:
    """
    The note's content with every line end as the file has it.

    Raises:
        VaultError: when the file cannot be read, or is not UTF-8 text.
    """
    try:
        # Bytes, so that reading and writing leave every line end as it is.
        return note_file.read_bytes().decode('utf-8')
    except UnicodeDecodeError as error:
        raise VaultError(f"Cannot change {note_file.name}: it is not UTF-8 text.") from error
    except OSError as error:
        raise VaultError(f"Cannot read {note_file.name}: {error}") from error


def replace(note_file: Path, was: str, content: str):
    """
    Give the note new content: written beside the note and moved into place, and only while the note still holds
    `was`, what the new content was made from. Two commands of this tool cannot both do that to one note; a program
    that takes no notice of the lock, such as Obsidian, can still save between the last look and the move.

    Raises:
        VaultError: when the note is read-only, was changed in the meantime, or cannot be written.
    """
    # A link to a note is followed, so the note is changed and the link stays a link.
    note_file = note_file.resolve()
    # Moving a new file into place needs no right to write the note itself, so that right is asked for here.
    if not os.access(note_file, os.W_OK):
        raise VaultError(f"Cannot write {note_file.name}: the note is read-only.")
    data = _encoded(note_file, content)
    try:
        handle, temporary = tempfile.mkstemp(dir=note_file.parent, prefix=f".{note_file.name}.")
        try:
            with os.fdopen(handle, 'wb') as file:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            shutil.copymode(note_file, temporary)
            with _alone_in(note_file.parent):
                # Whoever wrote the note since it was read, the owner in Obsidian most likely, would lose that text.
                if note_file.read_bytes() != was.encode('utf-8'):
                    raise VaultError(f"Cannot write {note_file.name}: the note changed while it was read; nothing was written.")
                os.replace(temporary, note_file)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
    except OSError as error:
        raise VaultError(f"Cannot write {note_file.name}: {error}") from error


@contextlib.contextmanager
def _alone_in(folder: Path):
    """Keep every other command of this tool from replacing a note of the folder until the block is left."""
    if fcntl is None:
        yield
        return
    descriptor = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def _encoded(note_file: Path, content: str) -> bytes:
    try:
        return content.encode('utf-8')
    # Text given on a command line in another encoding arrives as characters UTF-8 cannot write.
    except UnicodeEncodeError as error:
        raise VaultError(f"Cannot write {note_file.name}: the text given is not valid Unicode.") from error
