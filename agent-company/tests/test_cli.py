from agentco.cli import main


def test_cli_end_to_end(tmp_path, capsys):
    home = str(tmp_path / "h")
    assert main(["--home", home, "init", "--company", "137"]) == 0
    assert main(["--home", home, "agents"]) == 0
    assert main(["--home", home, "inbox"]) == 0
    assert main(["--home", home, "approvals"]) == 0
    assert main(["--home", home, "crm", "add", "--email", "a@b.com", "--stage", "proposal", "--value", "500"]) == 0
    assert main(["--home", home, "payment", "--customer", "a@b.com", "--amount", "250"]) == 0
    assert main(["--home", home, "morning"]) == 0
    out = capsys.readouterr().out
    assert "137 agents" in out and "Morning page" in out
    assert main(["--home", home, "doctor"]) == 0


def test_cli_without_init_gives_clear_error(tmp_path, capsys):
    assert main(["--home", str(tmp_path / "none"), "run"]) == 2
    assert "agentco init" in capsys.readouterr().err


def test_init_refuses_to_switch_company(tmp_path, capsys):
    home = str(tmp_path / "h")
    assert main(["--home", home, "init", "--company", "53"]) == 0
    assert main(["--home", home, "init", "--company", "137"]) == 2
