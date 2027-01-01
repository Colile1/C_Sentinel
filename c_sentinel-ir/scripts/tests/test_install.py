"""
test_install.py - an existing deploy/.env is completed, never changed.

Author: Colile
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from stack import install  # noqa: E402

_EXAMPLE = "# a comment\nJWT_SECRET=CHANGE_ME_x\nLOG_LEVEL=INFO\nSOC_DB_PASSWORD=CHANGE_ME\n"


@pytest.fixture
def env_file(tmp_path, monkeypatch):
    """Purpose: point the script at throwaway files. Inputs: fixtures.
    Output: the path deploy/.env would have."""
    example = tmp_path / ".env.example"
    example.write_text(_EXAMPLE, encoding="utf-8")
    monkeypatch.setattr(install, "ENV_EXAMPLE", example)
    monkeypatch.setattr(install, "ENV_FILE", tmp_path / ".env")
    return tmp_path / ".env"


@pytest.mark.parametrize("ending", ["", "\n"])
def test_only_the_missing_secret_is_added(env_file, capsys, ending):
    """A password that is already in use must survive an update."""
    before = f"JWT_SECRET=in-use{ending}"
    env_file.write_text(before, encoding="utf-8")
    install.add_missing_secrets()
    lines = env_file.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "JWT_SECRET=in-use"
    name, _, value = lines[1].partition("=")
    assert (name, len(value), len(lines)) == ("SOC_DB_PASSWORD", 32, 2)
    printed = capsys.readouterr().out
    assert "SOC_DB_PASSWORD" in printed and value not in printed


def test_a_complete_file_is_left_alone(env_file):
    """Every start runs this."""
    env_file.write_text("JWT_SECRET=a\nSOC_DB_PASSWORD=b\n", encoding="utf-8")
    install.add_missing_secrets()
    assert env_file.read_text(encoding="utf-8") == "JWT_SECRET=a\nSOC_DB_PASSWORD=b\n"


def test_a_new_file_has_no_placeholder_left(env_file):
    """First setup."""
    install.create_env_file()
    text = env_file.read_text(encoding="utf-8")
    assert "CHANGE_ME" not in text and "LOG_LEVEL=INFO" in text
