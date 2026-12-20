import pytest

from agentco import workspace
from agentco.runner import Company


@pytest.fixture
def ws53(tmp_path):
    return workspace.init(tmp_path / "co53", "53")


@pytest.fixture
def ws137(tmp_path):
    return workspace.init(tmp_path / "co137", "137")


@pytest.fixture
def co53(ws53):
    return Company(ws53)
