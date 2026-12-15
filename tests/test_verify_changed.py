import importlib.util
from pathlib import Path
from types import SimpleNamespace


def test_verificacion_siempre_ejecuta_y_no_escribe_cache(monkeypatch, tmp_path):
    path = Path(__file__).resolve().parents[1] / 'scripts' / 'verify-changed.py'
    spec = importlib.util.spec_from_file_location('verify_changed', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, 'ROOT', tmp_path)
    monkeypatch.setattr(module.sys, 'argv', ['verify-changed.py', '--', '-q'])
    calls = []
    monkeypatch.setattr(module.subprocess, 'run', lambda *a, **kw: calls.append((a, kw)) or SimpleNamespace(returncode=0))
    assert module.main() == module.main() == 0
    assert len(calls) == 2
    assert not (tmp_path / '.cache').exists()
