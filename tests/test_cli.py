"""The program's command line, under its name and its former one, and what a run prints at the end."""

import sys
from pathlib import Path

import pytest
import yaml

from obsidian_powertool.checks import InvalidFrontMatter, MissingFolder, MissingHeading, MissingImage
from obsidian_powertool import cli
from obsidian_powertool.cli import report
from obsidian_powertool.config import CONFIG_NAME
from obsidian_powertool.paths import ObsidianPath
from obsidian_powertool.problems import Problem

from conftest import write_files

VAULT = Path("/vault")


@pytest.fixture(autouse=True)
def configure_root():
    ObsidianPath.configure_root(VAULT)


HELLO_IMAGE = Problem(MissingImage(), "Missing image: gone.png", VAULT / "notes/Hello.md", 3)
HELLO_HEADING = Problem(MissingHeading(), "names a missing heading", VAULT / "notes/Hello.md", 1)
BROKEN = Problem(InvalidFrontMatter(), "Invalid front matter YAML", VAULT / "notes/Broken.md")
GONE = Problem(MissingFolder(), "Source directory not found: /vault/gone")


class TestReport:
    def test_a_clean_run_succeeds(self):
        assert report([], 12, validate_only=False) == (["Transfer completed: 0 error(s), 0 warning(s), 12 files processed"], 0)

    def test_warnings_are_listed_and_the_run_succeeds(self):
        lines, exit_code = report([HELLO_IMAGE], 12, validate_only=False)
        assert lines == [
            "notes/Hello.md:3: warning: Missing image: gone.png [missing-image]",
            "Transfer completed: 0 error(s), 1 warning(s), 12 files processed",
        ]
        assert exit_code == 0

    def test_an_error_fails_the_run_and_every_warning_is_still_listed(self):
        lines, exit_code = report([HELLO_IMAGE, BROKEN], 12, validate_only=False)
        assert lines == [
            "notes/Broken.md: error: Invalid front matter YAML [invalid-front-matter]",
            "notes/Hello.md:3: warning: Missing image: gone.png [missing-image]",
            "Transfer FAILED: 1 error(s), 1 warning(s)",
            "Nothing was written to the site.",
        ]
        assert exit_code == 1

    def test_validation_fails_without_saying_nothing_was_written(self):
        lines, exit_code = report([BROKEN], 12, validate_only=True)
        assert lines[-1] == "Validation FAILED: 1 error(s), 0 warning(s)"
        assert exit_code == 1

    def test_problems_are_in_vault_order_with_run_wide_ones_first(self):
        lines, _ = report([HELLO_IMAGE, BROKEN, HELLO_HEADING, GONE], 12, validate_only=False)
        assert [line.split(":")[0] for line in lines[:4]] == ["warning", "notes/Broken.md", "notes/Hello.md", "notes/Hello.md"]
        assert lines[2].startswith("notes/Hello.md:1:")
        assert lines[3].startswith("notes/Hello.md:3:")


@pytest.fixture
def vault_and_site(tmp_path, monkeypatch):
    """A vault with one note and its config file in its root, an empty site, and the vault as the current directory."""
    vault, site = tmp_path / "vault", tmp_path / "site"
    write_files(vault, {
        "notes/Hello.md": "Hello [[World]].\n",
        "notes/World.md": "World.\n",
        CONFIG_NAME: yaml.safe_dump({
            "paths": {"obsidian_root": ".", "output_root": str(site)},
            "source_mappings": [{"source": "notes", "destination": "notes"}],
            "images": {"source_dir": "assets/images", "destination_dir": "assets/img"},
            "processor": {"type": "markdown"},
        }),
    })
    monkeypatch.chdir(vault)
    return vault, site


def run_program(monkeypatch, main, *arguments: str) -> int:
    monkeypatch.setattr(sys, "argv", ["program", *arguments])
    with pytest.raises(SystemExit) as exit:
        main()
    return exit.value.code


class TestProgram:
    def test_publish_writes_the_site_from_the_config_file_in_the_current_directory(self, vault_and_site, monkeypatch):
        _, site = vault_and_site
        assert run_program(monkeypatch, cli.main, "publish", "--force") == 0
        assert (site / "notes" / "hello.md").read_text(encoding="utf-8").endswith("Hello [World](world.md).\n")

    def test_check_writes_nothing(self, vault_and_site, monkeypatch, capsys):
        _, site = vault_and_site
        assert run_program(monkeypatch, cli.main, "check") == 0
        assert not site.exists()
        assert "Validation completed: 0 error(s)" in capsys.readouterr().out

    def test_a_named_config_file_wins_over_the_one_in_the_current_directory(self, vault_and_site, monkeypatch, tmp_path, capsys):
        other = tmp_path / "other.yaml"
        other.write_text("paths:\n  obsidian_root: .\n", encoding="utf-8")
        assert run_program(monkeypatch, cli.main, "check", "--config", str(other)) == 1
        assert capsys.readouterr().err == "error: Missing required config: 'output_root'. Set it in the config file or pass it on the command line.\n"

    def test_a_config_file_that_does_not_exist_is_one_line_of_error(self, vault_and_site, monkeypatch, tmp_path, capsys):
        assert run_program(monkeypatch, cli.main, "check", "--config", str(tmp_path / "gone.yaml")) == 1
        assert capsys.readouterr().err.startswith("error: Configuration file not found")

    def test_without_a_config_file_a_run_is_refused(self, tmp_path, monkeypatch, capsys):
        monkeypatch.chdir(tmp_path)
        assert run_program(monkeypatch, cli.main, "check") == 1
        assert capsys.readouterr().err == (
            "error: No config file. Name one with --config, or run the command in the folder that holds .obsidian-powertool.yaml.\n"
        )

    def test_a_config_file_that_is_not_valid_yaml_is_one_error(self, vault_and_site, monkeypatch, capsys):
        vault, _ = vault_and_site
        (vault / CONFIG_NAME).write_text("paths: [", encoding="utf-8")
        assert run_program(monkeypatch, cli.main, "check") == 1
        assert capsys.readouterr().err.startswith(f"error: {vault / CONFIG_NAME} is not valid YAML")

    def test_a_query_is_answered_by_the_same_program(self, vault_and_site, monkeypatch, capsys):
        vault, _ = vault_and_site
        assert run_program(monkeypatch, cli.main, "notes", "--vault", str(vault)) == 0
        assert capsys.readouterr().out == "notes/Hello.md  2 words\nnotes/World.md  1 word\n"


class TestFormerCommand:
    def test_the_former_command_still_publishes_and_names_its_replacement(self, vault_and_site, monkeypatch, capsys):
        _, site = vault_and_site
        assert run_program(monkeypatch, cli.former_main, "--force", "--config", CONFIG_NAME) == 0
        assert (site / "notes" / "world.md").exists()
        assert capsys.readouterr().err == "obsidian-md-converter is now obsidian-powertool: run 'obsidian-powertool publish'.\n"

    def test_the_former_validate_option_still_checks_and_names_its_replacement(self, vault_and_site, monkeypatch, capsys):
        _, site = vault_and_site
        assert run_program(monkeypatch, cli.former_main, "--validate", "--config", CONFIG_NAME) == 0
        assert not site.exists()
        assert capsys.readouterr().err == "obsidian-md-converter is now obsidian-powertool: run 'obsidian-powertool check'.\n"

    def test_the_former_command_does_not_look_for_a_config_file_in_the_current_directory(self, vault_and_site, monkeypatch, capsys):
        _, site = vault_and_site
        assert run_program(monkeypatch, cli.former_main, "--validate") == 1
        assert "Validation completed" not in capsys.readouterr().out
