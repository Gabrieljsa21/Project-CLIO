"""Uma CLIO por vez: o mutex nomeado decide, sem depender do servidor."""

import uuid

from clio import instancia_unica, main


def test_segunda_abertura_ve_a_primeira():
    nome = f"ClioTeste-{uuid.uuid4()}"
    assert not instancia_unica.ja_aberto(nome)
    assert instancia_unica.reservar(nome)       # primeira: fica com a vaga
    assert instancia_unica.ja_aberto(nome)
    primeiro = instancia_unica._reservados.pop(nome)   # finge outro processo
    assert not instancia_unica.reservar(nome)   # segunda: só foca a janela
    instancia_unica._kernel32.CloseHandle(primeiro)
    assert not instancia_unica.ja_aberto(nome)  # processo fechado: vaga livre de novo


def test_clio_usa_o_mesmo_mutex_de_antes():
    # Quem já está com a CLIO 0.48 aberta continua sendo visto (mesmo nome de mutex).
    assert instancia_unica._nome_completo(main.NOME_INSTANCIA) == r"Local\Nordware.Clio"
