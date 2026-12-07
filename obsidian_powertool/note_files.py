"""Writing a note's file so that a failure halfway leaves the note as it was."""

import os
import shutil
import tempfile
from pathlib import Path


def replace(note_file: Path, content: str):
    """Write the note beside itself and move it into place, so a failure halfway leaves the note as it was."""
    handle, temporary = tempfile.mkstemp(dir=note_file.parent, prefix=f".{note_file.name}.")
    try:
        with os.fdopen(handle, 'wb') as file:
            file.write(content.encode('utf-8'))
        shutil.copymode(note_file, temporary)
        os.replace(temporary, note_file)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
