#!/usr/bin/env python3

import argparse
import sys
from pathlib import Path

from obsidian_powertool.config import CONFIG_NAME, Config
from obsidian_powertool.errors import ConfigError
from obsidian_powertool.pipeline import run
from obsidian_powertool.problems import Problem
from obsidian_powertool.query import commands as query
from obsidian_powertool.query import mcp_server
from obsidian_powertool.utils import enforce_dir


_FORMER_COMMAND = 'obsidian-md-converter'


def main():
    """`obsidian-powertool <command>`: publish a vault, check it, ask it, add to it, or serve it to an agent."""
    arguments = program_parser().parse_args()
    sys.exit(arguments.run(arguments))


def program_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='obsidian-powertool',
        description='Publish an Obsidian vault to a static site, and ask the vault what its notes say.',
    )
    commands = parser.add_subparsers(dest='command', required=True, metavar='COMMAND')
    publish = commands.add_parser('publish', help='Convert the vault into the site',
                                  description='Convert the vault into the site. Nothing is written unless every check passes.')
    _add_run_options(publish)
    publish.add_argument('--force', action='store_true', help='Create output directories if they do not exist')
    publish.set_defaults(run=_publish)
    check = commands.add_parser('check', help='Check every note and write nothing',
                                description='Run every check a publish runs, and write nothing to the site.')
    _add_run_options(check)
    check.set_defaults(run=_check)
    query.add_commands(commands)
    mcp_server.add_command(commands)
    return parser


def former_main():
    """`obsidian-md-converter [--validate]`: a publish or a check under the program's former name and options."""
    parser = argparse.ArgumentParser(
        prog=_FORMER_COMMAND,
        description="Convert Obsidian notes to standard markdown. Renamed: use 'obsidian-powertool publish' "
                    "and 'obsidian-powertool check'.",
    )
    _add_run_options(parser)
    parser.add_argument('--validate', action='store_true', help='Only validate files without writing output')
    parser.add_argument('--force', action='store_true', help='Create output directories if they do not exist')
    arguments = parser.parse_args()
    replacement = 'check' if arguments.validate else 'publish'
    print(f"{_FORMER_COMMAND} is now obsidian-powertool: run 'obsidian-powertool {replacement}'.", file=sys.stderr)
    # The former command never looked for a config file in the current directory, and scripts written for it rely on that.
    # Without one it reads config.yaml beside the package, when there is one.
    config_path = Path(arguments.config).resolve() if arguments.config else None
    sys.exit(run_and_report(arguments, config_path, arguments.validate or None, arguments.force or None))


def _publish(arguments: argparse.Namespace) -> int:
    return _run_with_config_file(arguments, validate_only=None, force_create=arguments.force or None)


def _check(arguments: argparse.Namespace) -> int:
    return _run_with_config_file(arguments, validate_only=True, force_create=None)


def _run_with_config_file(arguments: argparse.Namespace, validate_only: bool | None, force_create: bool | None) -> int:
    config_path = Path(arguments.config).resolve() if arguments.config else Path.cwd() / CONFIG_NAME
    if not arguments.config and not config_path.is_file():
        print(f"error: No config file. Name one with --config, or run the command in the folder that holds {CONFIG_NAME}.",
              file=sys.stderr)
        return 1
    return run_and_report(arguments, config_path, validate_only, force_create)


def _add_run_options(parser: argparse.ArgumentParser):
    """The options a publish and a check share."""
    parser.add_argument('--fix', action='store_true',
                        help='Automatically resolve warnings in source files')
    parser.add_argument('--obsidian-root', type=str,
                        help='Override Obsidian vault root directory')
    parser.add_argument('--output-root', type=str,
                        help='Override output root directory')
    parser.add_argument('--obsidian-image-dir', type=str,
                        help='Override Obsidian image directory (relative to obsidian-root)')
    parser.add_argument('--output-image-dir', type=str,
                        help='Override output image directory (relative to output-root)')
    parser.add_argument('--config', type=str, default=None,
                        help=f'Path to config file (default: {CONFIG_NAME} in the current directory)')


def run_and_report(arguments: argparse.Namespace, config_path: Path | None, validate_only: bool | None,
                   force_create: bool | None) -> int:
    """Run a publish or a check as the options and the config file say, print what it found, and return the exit code."""
    try:
        config = Config(
            config_path=config_path,
            obsidian_root=arguments.obsidian_root,
            output_root=arguments.output_root,
            obsidian_image_dir=arguments.obsidian_image_dir,
            output_image_dir=arguments.output_image_dir,
            validate_only=validate_only,
            force_create=force_create,
            fix_source=arguments.fix or None,
        )
    except (ConfigError, FileNotFoundError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"Loaded configuration from {config._config_dir}")

    if not config.validate_only and config.force_create:
        enforce_dir(config.output_root)
        enforce_dir(config.output_image_dir)

    if config.validate_only:
        print("Running validation mode...")
    else:
        print("Starting the transfer process...")

    problems, total_files = run(config)
    print("\n" + "="*60)
    lines, exit_code = report(problems, total_files, config.validate_only)
    print("\n".join(lines))
    return exit_code


def report(problems: list[Problem], total_files: int, validate_only: bool) -> tuple[list[str], int]:
    """
    What a run prints, and its exit code: like a compiler, every problem in vault order, then the counts.

    Example:
        notes/Hello.md:3: warning: Missing image: gone.png; writing its alt text instead [missing-image]
        Transfer completed: 0 error(s), 1 warning(s), 12 files processed
    """
    errors = sum(problem.is_error for problem in problems)
    counts = f"{errors} error(s), {len(problems) - errors} warning(s)"
    mode = 'Validation' if validate_only else 'Transfer'

    lines = [str(problem) for problem in sorted(problems, key=_location)]
    if not errors:
        return lines + [f"{mode} completed: {counts}, {total_files} files processed"], 0
    lines.append(f"{mode} FAILED: {counts}")
    if not validate_only:
        lines.append("Nothing was written to the site.")
    return lines, 1


def _location(problem: Problem) -> tuple:
    """Problems about the whole run first, then by note and line; one place keeps the order its checks ran in."""
    return problem.note is not None, str(problem.note or ''), problem.line or 0


if __name__ == "__main__":
    main()
