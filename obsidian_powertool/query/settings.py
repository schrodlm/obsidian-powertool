"""Where the vault is, and what its owner set for queries in the vault's config file."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


from obsidian_powertool.config import CONFIG_NAME, load_config_file
from obsidian_powertool.errors import ConfigError, VaultError

# The environment variable that names the vault to ask when the command runs outside every vault.
VAULT_VARIABLE = 'OBSIDIAN_VAULT'
# The folder Obsidian keeps its settings in, which marks a vault's root.
_OBSIDIAN_FOLDER = '.obsidian'
# Where Obsidian keeps the list of the vaults it has opened, below the folder each environment variable names:
# on Linux as installed, by Flatpak and by Snap, on macOS and on Windows.
_OBSIDIAN_VAULT_LISTS = (
    ('XDG_CONFIG_HOME', 'obsidian/obsidian.json'),
    ('HOME', '.config/obsidian/obsidian.json'),
    ('HOME', '.var/app/md.obsidian.Obsidian/config/obsidian/obsidian.json'),
    ('HOME', 'snap/obsidian/current/.config/obsidian/obsidian.json'),
    ('HOME', 'Library/Application Support/obsidian/obsidian.json'),
    ('APPDATA', 'obsidian/obsidian.json'),
)


def locate_vault(named: str | None, environment: Mapping[str, str], working_directory: Path) -> Path:
    """
    The vault a query asks: the one named on the command line, else the one the command runs inside, else the one
    the environment names, else the only vault Obsidian has opened on this computer.

    Raises:
        VaultError: when there is no vault to ask, Obsidian has opened several, or the folder named does not exist.
    """
    if named is not None:
        if not named.strip():
            # An empty path would otherwise name the folder the command runs in.
            raise VaultError("--vault names no folder.")
        return _existing(Path(named).expanduser(), "--vault")
    for folder in (working_directory, *working_directory.parents):
        if (folder / _OBSIDIAN_FOLDER).is_dir():
            return folder
    from_environment = environment.get(VAULT_VARIABLE)
    if from_environment:
        return _existing(Path(from_environment).expanduser(), VAULT_VARIABLE)
    opened = _vaults_obsidian_has_opened(environment)
    if len(opened) == 1:
        return opened[0]
    if opened:
        listed = ''.join(f"\n  {vault}" for vault in opened)
        raise VaultError(
            f"Obsidian has opened {len(opened)} vaults on this computer:{listed}\n"
            f"To choose one, pass --vault <folder>, run the command inside the vault, or set {VAULT_VARIABLE}."
        )
    raise VaultError(
        f"No vault to ask: run the command inside a vault, pass --vault <folder>, or set {VAULT_VARIABLE}."
    )


def _vaults_obsidian_has_opened(environment: Mapping[str, str]) -> list[Path]:
    """
    The vaults Obsidian has opened on this computer and that are still there, in the order of their paths. Obsidian
    is found through the environment, so an empty one leads to no vaults. A vault that is gone is not counted,
    since Obsidian keeps listing the vaults that were deleted.
    """
    vaults = set()
    for variable, below in _OBSIDIAN_VAULT_LISTS:
        if environment.get(variable):
            vaults.update(_vaults_listed_in(Path(environment[variable]) / below))
    return sorted(vaults)


def _vaults_listed_in(vault_list: Path) -> list[Path]:
    """
    The vaults Obsidian's list names that are there. The file is Obsidian's own and its form is not promised, so a
    list that is missing, or not in the form known here, names no vaults.

    Example of the file: {"vaults": {"1a2b": {"path": "/home/me/vault", "ts": 1700000000000, "open": true}}}
    """
    try:
        listed = json.loads(vault_list.read_text(encoding='utf-8'))
    except (OSError, ValueError, RecursionError):
        return []
    entries = listed.get('vaults') if isinstance(listed, dict) else None
    if not isinstance(entries, dict):
        return []
    vaults = []
    for entry in entries.values():
        path = entry.get('path') if isinstance(entry, dict) else None
        if isinstance(path, str) and _is_a_vault(Path(path)):
            vaults.append(Path(path).resolve())
    return vaults


def _is_a_vault(folder: Path) -> bool:
    """Whether a listed path is a vault that can be asked: given from the root, and holding Obsidian's own folder."""
    try:
        return folder.is_absolute() and (folder / _OBSIDIAN_FOLDER).is_dir()
    except OSError:
        return False


def vault_path(text: str) -> PurePosixPath:
    """A folder or note of the vault as typed, with or without slashes around it, as a path below the root."""
    return PurePosixPath(text.strip().strip('/'))


def _existing(folder: Path, source: str) -> Path:
    if not folder.is_dir():
        raise VaultError(f"The vault {source} names is not a folder: {folder}")
    return folder.resolve()


@dataclass(frozen=True)
class QuerySettings:
    """What a vault's config file says under 'query'. Every setting is optional."""
    # The note that describes the vault, or its owner, printed in the summary.
    about: str | None = None
    # The front matter fields shown beside every note and counted in the summary, such as 'state'.
    fields: tuple[str, ...] = ()
    # Folders and notes of the vault that queries and `set` leave out, such as a folder of templates.
    exclude: tuple[PurePosixPath, ...] = ()

    @classmethod
    def of(cls, vault_root: Path) -> "QuerySettings":
        """
        The settings in the vault's config file, or the defaults when it has no file or no 'query' section. The rest
        of the file configures publishing and is not read here.

        Example:
            query:
              about: "About me"
              fields: [state]
              exclude: [templates]

        Raises:
            ConfigError: when the file is not a config file, or the section is not what the example shows.
        """
        config_file = vault_root / CONFIG_NAME
        if not config_file.is_file():
            return cls()
        section = load_config_file(config_file).get('query')
        if section is None:
            return cls()
        if not isinstance(section, dict):
            raise ConfigError(f"'query' in {config_file} must hold settings, such as 'about: <note>'.")
        unknown = sorted(str(setting) for setting in set(section) - {'about', 'fields', 'exclude'})
        if unknown:
            raise ConfigError(f"Unknown setting under 'query' in {config_file}: {', '.join(unknown)}")
        about = section.get('about')
        if about is not None and not isinstance(about, str):
            raise ConfigError(f"'query.about' in {config_file} must be a note's name or path: {about!r}")
        fields = _texts(section, 'fields', config_file)
        exclude = _texts(section, 'exclude', config_file)
        return cls(about, tuple(fields), tuple(vault_path(path) for path in exclude))


def _texts(section: dict, setting: str, config_file: Path) -> list[str]:
    values = section.get(setting)
    if values is None:
        return []
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        raise ConfigError(f"'query.{setting}' in {config_file} must be a list, such as [a, b]: {values!r}")
    return values
