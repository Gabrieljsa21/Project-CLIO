import datetime

from PIL import Image

from clio import steam_envio
from clio.banco import Banco

REGISTRO = '''"screenshots"
{
\t"1590730"
\t{
\t\t"0"
\t\t{
\t\t\t"type"\t\t"1"
\t\t\t"filename"\t\t"1590730/screenshots/x.jpg"
\t\t\t"Permissions"\t\t"2"
\t\t}
\t}
}
'''


def test_vdf_ida_e_volta():
    dados = steam_envio.ler_vdf(REGISTRO)
    assert dados["screenshots"]["1590730"]["0"]["filename"] == "1590730/screenshots/x.jpg"
    assert steam_envio.escrever_vdf(dados) == REGISTRO


def test_appid_de():
    assert steam_envio.appid_de("https://store.steampowered.com/app/3669060/Blade_Soul_NEO/") == "3669060"
    assert steam_envio.appid_de(" 3669060 ") == "3669060"
    assert steam_envio.appid_de("Blade & Soul") is None


def test_enviar_copia_registra_e_nao_repete(tmp_path, monkeypatch):
    monkeypatch.setattr(steam_envio, "PASTA_DADOS", tmp_path / "dados")
    pasta_760 = tmp_path / "Steam" / "userdata" / "1" / "760"
    pasta_760.mkdir(parents=True)
    (pasta_760 / "screenshots.vdf").write_text(REGISTRO, encoding="utf-8")
    banco = Banco(tmp_path / "clio.db")
    ids = []
    for n, (ext, tamanho) in enumerate([(".jpg", (1600, 900)), (".png", (800, 1200))]):
        caminho = tmp_path / f"bs{n}{ext}"
        Image.new("RGB", tamanho, (40 * n, 90, 160)).save(caminho)
        data = datetime.datetime(2016, 5, 1 + n, 20, 15, 0).timestamp()
        banco.salvar_arquivo({"caminho": str(caminho), "raiz": str(tmp_path), "nome": caminho.name, "tamanho": 1,
                              "mtime": 0.0, "tipo": "foto", "sha256": f"sha{n}", "data_foto": data})
        ids.append(banco.consultar("SELECT id FROM arquivos WHERE caminho = ?", (str(caminho),))[0]["id"])

    r = steam_envio.enviar(banco, ids, "3669060", pasta_760)
    assert r["enviados"] == 2 and r["pulados"] == 0
    pasta = pasta_760 / "remote" / "3669060" / "screenshots"
    assert sorted(p.name for p in pasta.glob("*.jpg")) == ["20160501201500_1.jpg", "20160502201500_1.jpg"]
    with Image.open(pasta / "thumbnails" / "20160502201500_1.jpg") as mini:
        assert mini.width == 200
    dados = steam_envio.ler_vdf((pasta_760 / "screenshots.vdf").read_text(encoding="utf-8"))
    novos = dados["screenshots"]["3669060"]
    assert novos["1"]["filename"] == "3669060/screenshots/20160502201500_1.jpg"
    assert novos["1"]["width"] == "800" and novos["1"]["height"] == "1200"
    assert novos["0"]["Permissions"] == "2" and novos["0"]["hscreenshot"] == steam_envio.HANDLE_INVALIDO
    assert dados["screenshots"]["1590730"]["0"]["filename"] == "1590730/screenshots/x.jpg"   # o resto intacto
    assert len(list((tmp_path / "dados" / "backups").glob("screenshots.vdf.*"))) == 1

    r2 = steam_envio.enviar(banco, ids, "3669060", pasta_760)
    assert r2["enviados"] == 0 and r2["pulados"] == 2
