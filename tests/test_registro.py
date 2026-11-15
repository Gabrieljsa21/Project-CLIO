import datetime
import logging

from clio import registro


def test_pasta_no_localappdata(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert registro.pasta_logs("CLIO") == tmp_path / "Ecossistema" / "CLIO" / "Logs"


def test_limpar_so_os_logs_do_dia_antigos(tmp_path):
    hoje = datetime.date(2026, 11, 14)
    for nome in ("2026-10-01.log", "2026-11-01.log", "anotacoes.log", "2026-13-99.log"):
        (tmp_path / nome).write_text("x")
    assert registro.limpar(tmp_path, dias=30, hoje=hoje) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2026-11-01.log", "2026-13-99.log", "anotacoes.log"]


def test_arquivo_do_dia(tmp_path):
    manipulador = registro.ArquivoDoDia(tmp_path)
    manipulador.setFormatter(logging.Formatter(registro.FORMATO))
    log = logging.getLogger("teste.registro")
    log.addHandler(manipulador)
    log.propagate = False
    try:
        log.warning("algo aconteceu")
    finally:
        log.removeHandler(manipulador)
        manipulador.arquivo.close()
    texto = (tmp_path / f"{datetime.date.today().isoformat()}.log").read_text(encoding="utf-8")
    assert "WARNING teste.registro: algo aconteceu" in texto
