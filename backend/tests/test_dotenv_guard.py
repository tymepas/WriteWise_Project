"""Only synthetic streams and settings. Never create or read a dotenv file."""
import os

import pytest

import dotenv_guard


def test_disabled_loader_ignores_synthetic_stream_even_with_inherited_marker(monkeypatch):
    monkeypatch.setenv("WRITEWISE_DOTENV_PROBE", "inherited")
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "0")
    dotenv_guard.disable_dotenv()
    assert os.environ["PYTHON_DOTENV_DISABLED"] == "1"
    assert "WRITEWISE_DOTENV_PROBE" not in os.environ


@pytest.mark.parametrize("returns, writes", [(True, False), (False, True), (True, True)])
def test_unsupported_loader_fails_before_application_import(monkeypatch, returns, writes):
    def unsupported(*, stream, override):
        assert "WRITEWISE_DOTENV_PROBE=synthetic" in stream.read()
        assert override and "WRITEWISE_DOTENV_PROBE" not in os.environ
        if writes:
            os.environ["WRITEWISE_DOTENV_PROBE"] = "synthetic"
        return returns

    monkeypatch.setenv("WRITEWISE_DOTENV_PROBE", "inherited")
    monkeypatch.setattr(dotenv_guard.dotenv, "load_dotenv", unsupported)
    with pytest.raises(RuntimeError, match="PYTHON_DOTENV_DISABLED"):
        dotenv_guard.disable_dotenv()
    assert "WRITEWISE_DOTENV_PROBE" not in os.environ
