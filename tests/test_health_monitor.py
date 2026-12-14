from __future__ import annotations

import subprocess

import pytest

from conftest import FakeOllama, make_runner
from src.control_center import EventBus, HealthMonitor, OllamaClient, OllamaError, ServerState
from src.control_center import health_monitor as hm


def monitor(ollama=None, runner=None, smi="nvidia-smi", **kw) -> HealthMonitor:
    return HealthMonitor(ServerState(), ollama=ollama or FakeOllama(), runner=runner or make_runner(),
                         nvidia_smi_path=smi, **kw)


# ------------------------------------------------------------------ Ollama
def test_ollama_online_reports_models_version_and_loaded():
    m = monitor()
    assert m.check_ollama() is True
    s = m.state
    assert s.ollama_online and s.ollama_models == 2
    assert s.ollama_model_names == ["llama3.2:3b", "qwen2.5:7b"]
    assert s.ollama_loaded_models == ["llama3.2:3b"]
    assert s.ollama_version == "0.5.1" and s.ollama_error == ""


def test_ollama_offline_sets_error_and_clears_models():
    m = monitor(ollama=FakeOllama(online=False))
    m.state.update(ollama_models=5, ollama_model_names=["old"])
    assert m.check_ollama() is False
    assert not m.state.ollama_online and m.state.ollama_models == 0
    assert m.state.ollama_model_names == [] and "refused" in m.state.ollama_error


def test_ollama_ps_failure_does_not_mark_server_offline():
    ollama = FakeOllama()
    ollama.ps_fails = True
    m = monitor(ollama=ollama)
    assert m.check_ollama() is True
    assert m.state.ollama_loaded_models == []


def test_ollama_client_maps_http_and_network_errors():
    import requests

    class Resp:
        def __init__(self, code, data=None, bad_json=False):
            self.status_code, self._d, self._bad = code, data, bad_json

        def json(self):
            if self._bad:
                raise ValueError("x")
            return self._d

    class Session:
        def __init__(self, outcome):
            self.outcome = outcome

        def request(self, method, url, **kw):
            if isinstance(self.outcome, Exception):
                raise self.outcome
            return self.outcome

    ok = OllamaClient("http://h:1/", session=Session(Resp(200, {"models": [{"name": "a", "details": {"family": "f"}}]})))
    assert ok.base_url == "http://h:1"
    assert ok.models()[0]["name"] == "a" and ok.models()[0]["family"] == "f"
    for outcome in (requests.ConnectionError("down"), Resp(500), Resp(200, bad_json=True), Resp(200, [1])):
        with pytest.raises(OllamaError):
            OllamaClient(session=Session(outcome)).models()
    assert OllamaClient(session=Session(requests.Timeout("t"))).ping()[0] is False


# --------------------------------------------------------------------- GPU
def test_gpu_parses_name_memory_driver_and_cuda():
    m = monitor()
    assert m.check_gpu() is True
    s = m.state
    assert (s.gpu_name, s.vram_total_mb, s.vram_free_mb) == ("NVIDIA GeForce RTX 4070", 12282, 10240)
    assert s.gpu_driver == "556.12" and s.cuda_version == "12.5" and s.gpu_error == ""


def test_gpu_multi_gpu_uses_first_and_name_with_comma():
    m = monitor(runner=make_runner(csv="Weird, GPU, 8192, 4096, 551.1\nOther GPU, 24000, 20000, 551.1\n"))
    assert m.check_gpu() is True
    assert m.state.gpu_name == "Weird, GPU" and m.state.vram_total_mb == 8192


def test_gpu_missing_binary(monkeypatch):
    monkeypatch.setattr(hm, "find_nvidia_smi", lambda: None)
    m = HealthMonitor(ServerState(), ollama=FakeOllama())
    assert m.check_gpu() is False
    assert not m.state.gpu_available and "non trovato" in m.state.gpu_error


def test_gpu_nonzero_exit_and_garbage_and_oserror():
    m = monitor(runner=make_runner(returncode=9))
    assert m.check_gpu() is False and "failed" in m.state.gpu_error

    m = monitor(runner=make_runner(csv="garbage\n"))
    assert m.check_gpu() is False and "non interpretabile" in m.state.gpu_error

    def boom(cmd):
        raise OSError("denied")

    m = monitor(runner=boom)
    assert m.check_gpu() is False and "denied" in m.state.gpu_error


def test_gpu_na_values_become_zero_and_cuda_failure_is_tolerated():
    def runner(cmd):
        if any(p.startswith("--query-gpu") for p in cmd):
            return subprocess.CompletedProcess(cmd, 0, "GPU X, [N/A], [N/A], 500.0\n", "")
        raise subprocess.TimeoutExpired(cmd, 10)

    m = monitor(runner=runner)
    assert m.check_gpu() is True
    assert m.state.vram_total_mb == 0 and m.state.cuda_version == ""


def test_gpu_state_resets_when_gpu_disappears():
    m = monitor()
    m.check_gpu()
    m._runner = make_runner(returncode=1)
    m.check_gpu()
    assert not m.state.gpu_available and m.state.gpu_name == "" and m.state.vram_total_mb == 0


def test_find_nvidia_smi_windows_locations(monkeypatch, tmp_path):
    monkeypatch.setattr(hm.shutil, "which", lambda name: None)
    exe = tmp_path / "System32" / "nvidia-smi.exe"
    exe.parent.mkdir()
    exe.write_text("")
    monkeypatch.setenv("SystemRoot", str(tmp_path))
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "nope"))
    assert hm.find_nvidia_smi() == str(exe)
    exe.unlink()
    assert hm.find_nvidia_smi() is None


# -------------------------------------------------- aggregazione / servizi
def test_update_checks_all_services_and_publishes_event(memory, retriever):
    from src.control_center import MemoryService, RagService

    bus = EventBus()
    m = monitor(memory=MemoryService(memory), rag=RagService(retriever), event_bus=bus)
    state = m.update()
    assert state.ollama_online and state.gpu_available and state.memory_online
    assert state.rag_online and state.rag_documents == 2 and state.event_bus_online
    assert state.last_check is not None
    assert bus.history(topic="health.updated")


def test_unwired_services_are_reported_offline():
    state = monitor().update()
    assert not state.memory_online and not state.rag_online and not state.event_bus_online


def test_one_failing_check_does_not_block_others():
    m = monitor()

    def boom():
        raise RuntimeError("kaboom")

    m.check_rag = boom
    state = m.update()
    assert state.ollama_online and state.gpu_available
    assert "kaboom" in state.last_error


def test_server_state_status_and_unknown_field():
    s = ServerState()
    assert s.overall_status() == "STOPPED"
    s.update(control_center=True)
    assert s.overall_status() == "DEGRADED"
    s.update(ollama_online=True, rag_online=True, memory_online=True, event_bus_online=True)
    assert s.overall_status() == "OK"
    assert any("GPU" in w for w in s.as_dict()["warnings"])  # GPU assente: warning, non degrado
    with pytest.raises(AttributeError):
        s.update(nope=1)
