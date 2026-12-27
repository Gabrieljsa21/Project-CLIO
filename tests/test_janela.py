"""A janela já aberta é achada sem confundir com miniaturas que o Explorer guarda."""

from types import SimpleNamespace

from clio import main


def _user32(janelas):
    """`janelas`: [(hwnd, classe)] com o mesmo título, na ordem em que o Windows as devolve."""
    ordem = [h for h, _ in janelas]

    def achar(_pai, depois, _classe, _titulo):
        i = ordem.index(depois) + 1 if depois else 0
        return ordem[i] if i < len(ordem) else 0

    return SimpleNamespace(FindWindowExW=achar,
                           GetClassNameW=lambda h, buffer, _t: setattr(buffer, "value", dict(janelas)[h]))


def test_miniaturas_do_explorer_nao_contam_como_janela(monkeypatch):
    miniatura = main.CLASSE_MINIATURA
    for janelas, esperado in (([], 0), ([(1, miniatura), (2, miniatura)], 0), ([(1, miniatura), (7, "WindowsForms10")], 7)):
        monkeypatch.setattr(main.ctypes, "windll", SimpleNamespace(user32=_user32(janelas)), raising=False)
        assert main._janela_existente() == esperado
