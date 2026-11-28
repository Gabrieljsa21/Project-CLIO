import datetime

from clio import viagens

CASA = (-19.92, -43.94)              # Belo Horizonte
OURO_PRETO = (-20.385, -43.503)      # ~85 km


class _Cidades:
    def mais_proxima(self, lat, lng):
        return ("Ouro Preto", "BR") if lat < -20.38 else ("Mariana", "BR")

    def pais(self, codigo):
        return codigo


def _t(dia, hora=12):
    return datetime.datetime(2023, 4, dia, hora).timestamp()


def _foto(i, quando, lugar=None, categoria="grupos"):
    lat, lng = lugar if lugar else (None, None)
    return {"id": i, "data_foto": quando, "lat": lat, "lng": lng, "categoria": categoria}


def test_viagem_com_destino_e_fotos_sem_gps_dos_mesmos_dias():
    fotos = [
        _foto(1, _t(29, 10), OURO_PRETO),
        _foto(2, _t(30, 9), OURO_PRETO),
        _foto(3, _t(30, 15), (-20.37, -43.41)),          # Mariana
        _foto(4, _t(30, 18)),                             # sem GPS, mesmo dia: entra
        _foto(5, _t(30, 20), categoria="prints"),         # print: não é da viagem
        _foto(6, _t(29, 8), CASA),                        # em casa no mesmo dia: fica fora
        _foto(7, _t(10)),                                 # outro dia: fica fora
    ]
    [v] = viagens.detectar(fotos, CASA, _Cidades())
    assert v["nome"] == "Ouro Preto e Mariana · abr 2023"
    assert v["ids"] == {1, 2, 3, 4}


def test_volta_para_casa_separa_as_viagens_e_sem_base_fica_viagem():
    fotos = [_foto(1, _t(1), OURO_PRETO), _foto(2, _t(1, 18), OURO_PRETO),
             _foto(3, _t(20), OURO_PRETO), _foto(4, _t(20, 18), OURO_PRETO),
             _foto(5, _t(25), OURO_PRETO)]                 # uma foto só: não é viagem
    nomes = [v["nome"] for v in viagens.detectar(fotos, CASA)]
    assert nomes == ["Viagem · abr 2023", "Viagem · abr 2023 (2)"]
    assert viagens.detectar(fotos, None) == []
