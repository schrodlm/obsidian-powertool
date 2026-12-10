from pathlib import Path
import yaml

from obsidian_powertool.paths import ObsidianPath, OutputPath
from obsidian_powertool.errors import ConfigError
from obsidian_powertool.utils import nested_get
from obsidian_powertool.mapping import Mapping
from obsidian_powertool.publishing import DRAFT, FolderRule, NeverPublishRule, never_publish_rule

# The config file a vault keeps in its root: found there without being named, by a publish run from the vault and by
# every query.
CONFIG_NAME = '.obsidian-powertool.yaml'

# Default config location (next to the package)
DEFAULT_CONFIG_PATH = Path(__file__).parent.parent.resolve() / "config.yaml"


def load_config_file(config_file: Path) -> dict:
    """
    What a config file says, section by section.

    Raises:
        ConfigError: when the file is not valid YAML, or holds anything but settings under their names.
    """
    try:
        config = yaml.safe_load(config_file.read_text(encoding='utf-8'))
    # PyYAML reports a value it cannot build, such as the date 2024-02-30, as a plain ValueError.
    except (yaml.YAMLError, ValueError) as error:
        raise ConfigError(f"{config_file} is not valid YAML: {error}") from error
    if not isinstance(config, dict):
        raise ConfigError(f"{config_file} is empty or not a valid YAML mapping")
    return config


class Config:
    def __init__(self, config_path: Path | None = None, **overrides):
        # Load YAML (optional — might not exist if everything is passed via CLI)
        if config_path:
            self._raw_config = self._load_yaml(config_path)
        elif DEFAULT_CONFIG_PATH.exists():
            self._raw_config = self._load_yaml(DEFAULT_CONFIG_PATH)
        else:
            self._raw_config = {}
            self._config_dir = Path.cwd()

        self._overrides = overrides
        self._parse()
        self._validate()

    def _load_yaml(self, config_path: Path) -> dict:
        if not config_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_path}")
        self._config_dir = config_path.parent
        return load_config_file(config_path)

    def _parse(self):
        # --- Paths (required — from YAML or CLI) ---
        self.obsidian_root = self._resolve_root('obsidian_root')
        self.output_root = self._resolve_root('output_root')

        # Set roots for validated path classes
        ObsidianPath.configure_root(self.obsidian_root)
        OutputPath.configure_root(self.output_root)

        # --- Images (required — relative to roots) ---
        self.obsidian_image_dir = ObsidianPath(
            self.obsidian_root / self._resolve_required(
                self._overrides.get('obsidian_image_dir'),
                nested_get(self._raw_config,'images', 'source_dir'),
                name='obsidian_image_dir',
            )
        )
        self.output_image_dir = OutputPath(
            self.output_root / self._resolve_required(
                self._overrides.get('output_image_dir'),
                nested_get(self._raw_config,'images', 'destination_dir'),
                name='output_image_dir',
            )
        )

        # --- Source mappings (optional) ---
        self.source_mappings : set[Mapping] = set()
        for yaml_mapping in self._raw_config.get('source_mappings') or []:
            self.source_mappings.add(Mapping.from_yaml(yaml_mapping))

        # --- Notes held back from the site (optional) ---
        rules = self._raw_config.get('never_publish') or []
        if not isinstance(rules, list):
            raise ConfigError("'never_publish' must be a list of rules.")
        self.never_publish: tuple[NeverPublishRule, ...] = (DRAFT, *(never_publish_rule(rule) for rule in rules))

        # --- Processor ---
        # Which site the pages are written for, and its options; processor_for() reads them, Config doesn't need to.
        self.processor_config = self._resolve(
            nested_get(self._raw_config, 'processor'),
            default={},
        )

        # --- Runtime flags (YAML default, CLI wins) ---
        self.validate_only = self._resolve(
            self._overrides.get('validate_only'),
            nested_get(self._raw_config,'runtime', 'validate_only'),
            default=False,
        )
        self.force_create = self._resolve(
            self._overrides.get('force_create'),
            nested_get(self._raw_config,'runtime', 'force_create'),
            default=False,
        )
        self.fix_source = self._resolve(
            self._overrides.get('fix_source'),
            nested_get(self._raw_config,'runtime', 'fix_source'),
            default=False,
        )

    def _validate(self):
        """Check that config values make sense together."""
        if self.obsidian_root == self.output_root:
            raise ConfigError(
                "'obsidian_root' and 'output_root' must not be the same directory. "
                "This would overwrite your Obsidian vault."
            )

        destinations = [mapping.destination for mapping in self.source_mappings]
        shared = sorted({str(destination) for destination in destinations if destinations.count(destination) > 1})
        if shared:
            raise ConfigError(
                f"Several mappings publish into {', '.join(shared)}; give each site folder one mapping, "
                "listing its vault folders as 'sources: [<folder>, <folder>]'."
            )

        for rule in self.never_publish:
            if not isinstance(rule, FolderRule):
                continue
            # A misspelt folder would hold nothing back, and say nothing.
            if not Path(rule.folder).is_dir():
                raise ConfigError(f"'never_publish' names the folder {rule.folder}, which the vault does not have.")
            for mapping in self.source_mappings:
                for source in mapping.sources:
                    if Path(source).is_relative_to(Path(rule.folder)):
                        raise ConfigError(
                            f"The mapping into {mapping.destination} publishes {source}, which 'never_publish' holds back. "
                            "Remove the mapping's folder or the rule."
                        )

        if nested_get(self._raw_config, 'links', 'url_format') is not None:
            raise ConfigError(
                "'links.url_format' was removed: the processor now gives each site folder's addresses, as its "
                "generator does by default ('_courses' -> '/courses/...'). Delete the setting."
            )

        if 'front_matter' in self._raw_config:
            raise ConfigError(
                "The 'front_matter' section was replaced by 'processor'. For a Jekyll site with a default layout, write:\n"
                "processor:\n  type: jekyll\n  default_layout: note"
            )

    # --- Helpers ---

    def _resolve_root(self, name: str) -> Path:
        """Resolve a root directory: a CLI value is relative to the working directory, a YAML value to the config file."""
        override = self._overrides.get(name)
        if override is not None:
            return self._resolve_path(override, base=Path.cwd())
        raw = self._resolve_required(nested_get(self._raw_config, 'paths', name), name=name)
        return self._resolve_config_path(raw)

    def _resolve_config_path(self, raw: str) -> Path:
        """Resolve a path — expand ~, absolute stays absolute, relative resolves against config dir."""
        return self._resolve_path(raw, base=self._config_dir)

    def _resolve_path(self, raw: str, base: Path) -> Path:
        p = Path(raw).expanduser()
        if p.is_absolute():
            return p.resolve()
        return (base / p).resolve()

    def _resolve(self, *values, default=None):
        """Return first non-None value, or default."""
        for v in values:
            if v is not None:
                return v
        return default

    def _resolve_required(self, *values, name: str):
        """Return first non-None value, raise ConfigError if all are None."""
        for v in values:
            if v is not None:
                return v
        raise ConfigError(
            f"Missing required config: '{name}'. "
            "Set it in the config file or pass it on the command line."
        )