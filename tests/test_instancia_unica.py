"""Uma CLIO por vez: o mutex nomeado decide, sem depender do servidor."""

import uuid

from clio import main


def test_segunda_abertura_ve_a_primeira(monkeypatch):
    monkeypatch.setattr(main, "NOME_MUTEX", f"Local\ClioTeste-{uuid.uuid4()}")
    monkeypatch.setattr(main, "_mutex", None)
    assert not main._clio_aberta()
    assert main._reservar_instancia()       # primeira: fica com a vaga
    primeiro = main._mutex
    assert main._clio_aberta()
    assert not main._reservar_instancia()   # segunda: só foca a janela
    main._kernel32.CloseHandle(main._mutex)
    main._kernel32.CloseHandle(primeiro)
    assert not main._clio_aberta()          # processo fechado: vaga livre de novo
