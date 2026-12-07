"""Reading a note's file to change it, and writing it so that a failure halfway leaves the note as it was."""

import os
import shutil
import tempfile
from pathlib import Path

from obsidian_powertool.errors import VaultError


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


def replace(note_file: Path, content: str):
    """
    Write the note beside itself and move it into place.

    Raises:
        VaultError: when the note is read-only or cannot be written.
    """
    # Moving a new file into place needs no right to write the note itself, so that right is asked for here.
    if not os.access(note_file, os.W_OK):
        raise VaultError(f"Cannot write {note_file.name}: the note is read-only.")
    try:
        handle, temporary = tempfile.mkstemp(dir=note_file.parent, prefix=f".{note_file.name}.")
        try:
            with os.fdopen(handle, 'wb') as file:
                file.write(content.encode('utf-8'))
            shutil.copymode(note_file, temporary)
            os.replace(temporary, note_file)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
    except OSError as error:
        raise VaultError(f"Cannot write {note_file.name}: {error}") from error

