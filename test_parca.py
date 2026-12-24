import pytest
from parca import sec


@pytest.mark.parametrize("toplam", [1, 4, 20])
def test_her_test_tam_bir_parcada(toplam):
    t = [f"test_x.py::test_{i}" for i in range(500)]
    p = [x for i in range(toplam) for x in sec(t, i, toplam)]
    assert sorted(p) == sorted(t)
