from pathlib import Path

from trenocast.__main__ import default_db, main


def test_env_var_overrides_default_db(monkeypatch, tmp_path):
    monkeypatch.setenv("TRENOCAST_DB", str(tmp_path / "x.sqlite"))
    assert default_db() == tmp_path / "x.sqlite"


def test_macos_default_is_outside_documents(monkeypatch):
    monkeypatch.delenv("TRENOCAST_DB", raising=False)
    monkeypatch.setattr("sys.platform", "darwin")
    assert default_db() == Path.home() / "Library" / "Application Support" / "TrenoCast" / "data" / "trenocast.sqlite"


def test_stats_runs_on_empty_db(tmp_path, capsys):
    assert main(["--db", str(tmp_path / "t.sqlite"), "stats"]) == 0
    assert '"trains_total": 0' in capsys.readouterr().out
