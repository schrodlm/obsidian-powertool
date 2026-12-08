"""Which vault a query asks, and what the vault's config file sets for queries."""

import json
import shutil
from pathlib import PurePosixPath

import pytest

from obsidian_powertool.errors import ConfigError, VaultError
from obsidian_powertool.query.settings import QuerySettings, locate_vault


class TestLocateVault:
    def test_the_vault_named_on_the_command_line_wins(self, tmp_path):
        named, inside, from_environment = tmp_path / "named", tmp_path / "inside", tmp_path / "environment"
        for folder in (named, inside / ".obsidian", from_environment):
            folder.mkdir(parents=True)
        assert locate_vault(str(named), {"OBSIDIAN_VAULT": str(from_environment)}, inside) == named

    def test_the_vault_the_command_runs_inside_wins_over_the_environment(self, tmp_path):
        inside, from_environment = tmp_path / "inside", tmp_path / "environment"
        (inside / ".obsidian").mkdir(parents=True)
        (inside / "notes" / "deep").mkdir(parents=True)
        from_environment.mkdir()
        assert locate_vault(None, {"OBSIDIAN_VAULT": str(from_environment)}, inside / "notes" / "deep") == inside

    def test_outside_every_vault_the_environment_names_it(self, tmp_path):
        (tmp_path / "vault").mkdir()
        assert locate_vault(None, {"OBSIDIAN_VAULT": str(tmp_path / "vault")}, tmp_path) == tmp_path / "vault"

    def test_no_vault_to_ask_says_how_to_name_one(self, tmp_path):
        with pytest.raises(VaultError, match="pass --vault <folder>, or set OBSIDIAN_VAULT"):
            locate_vault(None, {}, tmp_path)

    def test_the_only_vault_obsidian_knows_is_asked_when_nothing_names_one(self, tmp_path):
        environment = obsidian_knowing(tmp_path, [tmp_path / "vault"])
        assert locate_vault(None, environment, tmp_path) == tmp_path / "vault"

    def test_a_vault_obsidian_knows_that_is_gone_is_not_counted(self, tmp_path):
        environment = obsidian_knowing(tmp_path, [tmp_path / "vault", tmp_path / "gone"])
        shutil.rmtree(tmp_path / "gone")
        assert locate_vault(None, environment, tmp_path) == tmp_path / "vault"

    def test_the_environment_wins_over_what_obsidian_knows(self, tmp_path):
        environment = obsidian_knowing(tmp_path, [tmp_path / "vault"])
        (tmp_path / "other").mkdir()
        assert locate_vault(None, {**environment, "OBSIDIAN_VAULT": str(tmp_path / "other")}, tmp_path) == tmp_path / "other"

    def test_several_vaults_obsidian_knows_are_listed_to_choose_from(self, tmp_path):
        environment = obsidian_knowing(tmp_path, [tmp_path / "work", tmp_path / "home"])
        with pytest.raises(VaultError) as refusal:
            locate_vault(None, environment, tmp_path)
        assert str(refusal.value) == (
            f"Obsidian has opened 2 vaults on this computer:\n  {tmp_path / 'home'}\n  {tmp_path / 'work'}\n"
            "To choose one, pass --vault <folder>, run the command inside the vault, or set OBSIDIAN_VAULT."
        )

    @pytest.mark.parametrize("content", ["not json", "[]", '{"vaults": []}', '{"vaults": {"a": 3, "b": {"path": 7}}}'])
    def test_a_list_of_vaults_in_a_form_not_known_names_no_vault(self, tmp_path, content):
        environment = obsidian_knowing(tmp_path, [])
        (tmp_path / "config" / "obsidian" / "obsidian.json").write_text(content, encoding="utf-8")
        with pytest.raises(VaultError, match="No vault to ask"):
            locate_vault(None, environment, tmp_path)

    @pytest.mark.parametrize("variable, below", [
        ("HOME", ".config/obsidian"),
        ("HOME", "Library/Application Support/obsidian"),
        ("HOME", ".var/app/md.obsidian.Obsidian/config/obsidian"),
        ("HOME", "snap/obsidian/current/.config/obsidian"),
        ("APPDATA", "obsidian"),
    ])
    def test_obsidians_list_is_found_where_each_system_keeps_it(self, tmp_path, variable, below):
        (tmp_path / "vault" / ".obsidian").mkdir(parents=True)
        (tmp_path / below).mkdir(parents=True)
        (tmp_path / below / "obsidian.json").write_text(json.dumps({"vaults": {"a": {"path": str(tmp_path / "vault")}}}), encoding="utf-8")
        assert locate_vault(None, {variable: str(tmp_path)}, tmp_path) == tmp_path / "vault"

    def test_a_listed_folder_that_is_no_vault_or_is_not_given_from_the_root_is_not_counted(self, tmp_path):
        environment = obsidian_knowing(tmp_path, [tmp_path / "vault"])
        (tmp_path / "plain").mkdir()
        listed = {"a": {"path": str(tmp_path / "vault")}, "b": {"path": str(tmp_path / "plain")}, "c": {"path": ""}, "d": {"path": "."}}
        (tmp_path / "config" / "obsidian" / "obsidian.json").write_text(json.dumps({"vaults": listed}), encoding="utf-8")
        assert locate_vault(None, environment, tmp_path / "vault" / ".obsidian") == tmp_path / "vault"
        assert locate_vault(None, environment, tmp_path) == tmp_path / "vault"

    def test_a_vault_named_by_an_empty_text_is_refused(self, tmp_path):
        (tmp_path / ".obsidian").mkdir()
        with pytest.raises(VaultError, match="--vault names no folder"):
            locate_vault("", {}, tmp_path)

    def test_a_named_vault_that_is_not_a_folder_is_refused(self, tmp_path):
        with pytest.raises(VaultError, match="--vault names is not a folder"):
            locate_vault(str(tmp_path / "gone"), {}, tmp_path)

    def test_an_environment_vault_that_is_not_a_folder_is_refused(self, tmp_path):
        with pytest.raises(VaultError, match="OBSIDIAN_VAULT names is not a folder"):
            locate_vault(None, {"OBSIDIAN_VAULT": str(tmp_path / "gone")}, tmp_path)


def obsidian_knowing(tmp_path, vaults: list) -> dict[str, str]:
    """Make the folders and Obsidian's list naming them, and return the environment that leads to the list."""
    for vault in vaults:
        (vault / ".obsidian").mkdir(parents=True)
    (tmp_path / "config" / "obsidian").mkdir(parents=True)
    listed = {f"id{index}": {"path": str(vault), "ts": 1700000000000} for index, vault in enumerate(vaults)}
    (tmp_path / "config" / "obsidian" / "obsidian.json").write_text(json.dumps({"vaults": listed}), encoding="utf-8")
    return {"XDG_CONFIG_HOME": str(tmp_path / "config")}


def settings_of(tmp_path, config: str | None) -> QuerySettings:
    if config is not None:
        (tmp_path / ".obsidian-powertool.yaml").write_text(config, encoding="utf-8")
    return QuerySettings.of(tmp_path)


class TestQuerySettings:
    def test_a_vault_without_a_config_file_has_the_defaults(self, tmp_path):
        assert settings_of(tmp_path, None) == QuerySettings(about=None, fields=(), exclude=())

    def test_a_config_file_without_a_query_section_has_the_defaults(self, tmp_path):
        assert settings_of(tmp_path, "paths:\n  obsidian_root: .\n") == QuerySettings()

    def test_the_query_section_is_read(self, tmp_path):
        settings = settings_of(tmp_path, "query:\n  about: About me\n  fields: [state, language]\n  exclude: [templates/, a/b.md]\n")
        assert settings == QuerySettings(
            about="About me", fields=("state", "language"), exclude=(PurePosixPath("templates"), PurePosixPath("a/b.md")),
        )

    def test_the_rest_of_the_file_is_not_judged(self, tmp_path):
        assert settings_of(tmp_path, "front_matter:\n  enabled: true\nquery:\n  fields: [state]\n").fields == ("state",)

    def test_an_unknown_setting_is_refused(self, tmp_path):
        with pytest.raises(ConfigError, match="Unknown setting under 'query'.*: feilds"):
            settings_of(tmp_path, "query:\n  feilds: [state]\n")

    def test_fields_that_are_not_a_list_of_names_are_refused(self, tmp_path):
        with pytest.raises(ConfigError, match="'query.fields'.*must be a list"):
            settings_of(tmp_path, "query:\n  fields: state\n")

    def test_an_about_that_is_not_a_notes_name_is_refused(self, tmp_path):
        with pytest.raises(ConfigError, match="'query.about'.*must be a note's name or path"):
            settings_of(tmp_path, "query:\n  about: [a, b]\n")

    def test_a_query_section_that_holds_no_settings_is_refused(self, tmp_path):
        with pytest.raises(ConfigError, match="'query'.*must hold settings"):
            settings_of(tmp_path, "query: yes please\n")

    def test_a_config_file_that_is_not_yaml_is_refused(self, tmp_path):
        with pytest.raises(ConfigError, match="is not valid YAML"):
            settings_of(tmp_path, "query: [unclosed\n")
