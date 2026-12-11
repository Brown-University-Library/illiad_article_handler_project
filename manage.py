#!/usr/bin/env python
"""Runs Django management commands."""

import os
import sys
from pathlib import Path

from django.core.management import execute_from_command_line
from dotenv import dotenv_values


def configure_test_environment() -> None:
    """
    Loads example settings and keeps Django from reading the private file during tests.
    Called by: main()
    """
    example = Path(__file__).resolve().with_name('example.env')
    for name, value in dotenv_values(example, interpolate=False).items():
        if value is None:
            raise ValueError(f'Missing example value for {name}')
        os.environ[name] = value
    os.environ['ILL_ART_HNDLR__LOG_PATH'] = os.devnull
    os.environ['PYTHON_DOTENV_DISABLED'] = '1'


def main(argv: list[str]) -> None:
    """
    Selects settings and runs the requested command.
    Called by: the command line and run_tests.py
    """
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    if argv[1:2] == ['test']:
        configure_test_environment()
    execute_from_command_line(argv)


if __name__ == '__main__':
    main(sys.argv)
