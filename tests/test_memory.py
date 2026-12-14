from types import SimpleNamespace

from matcher import memory


def test_peak_memory_without_the_resource_module(monkeypatch):
    """Windows has no resource module, and psutil reports the peak there."""
    process = SimpleNamespace(
        memory_info=lambda: SimpleNamespace(peak_wset=2 * memory.GIB)
    )
    monkeypatch.setattr(memory, "resource", None)
    monkeypatch.setattr(memory.psutil, "Process", lambda: process)

    assert memory.peak_memory() == 2 * memory.GIB
