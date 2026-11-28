# CLIO

Organizador de fotos pessoal do ecossistema GAIA. Lê uma pasta (inclusive um
Google Takeout), separa cada arquivo em categorias com IA local, acha
duplicatas, rajadas e fotos borradas, e organiza tudo em pastas, sem apagar
nem sobrescrever nada.

O nome vem de Clio, a musa da história, filha de Mnemosyne (a memória).

## Como usar

1. Dê dois cliques em `iniciar_clio.vbs` (ou ligue pela bandeja da GAIA). A CLIO abre na janela dele; fechar a janela encerra a CLIO.
2. **Escolher pasta**: escolha a pasta da biblioteca (ex.: `E:\Fotos`); ela fica salva e a CLIO reabre direto nela. Na primeira vez a IA (~420 MB) é baixada.
   ZIPs do Google Takeout (`takeout-*.zip`) baixados na pasta de downloads são importados sozinhos para `Biblioteca\Google Fotos`.
3. **Separar** (ou `Espaço`): as miniaturas voam da pilha para os cards. `R` repete.
4. Clique num card para revisar e mover fotos que caíram no lugar errado.
5. **Organizar**: escolha Copiar ou Mover. Os arquivos vão para `<pasta>/Clio/<Grupo>/<Categoria>/`.
6. **Desfazer** volta o último lote (exclusão ou organização), depois de confirmar.

**Demo** mostra a animação com uma biblioteca falsa, sem tocar em arquivos.

### Apagar no Google Fotos

A API do Google não apaga fotos, então a CLIO usa a página do Google Fotos num Chrome só dela (perfil em `data/chrome_google`, separado do seu Chrome). Em **Limpar Google**: **Entrar no Google** abre esse Chrome; entre na conta e feche a janela (uma vez só). Depois, marque e **Apagar no Google**: a CLIO faz tudo em segundo plano, com andamento na tela. As fotos ficam 60 dias na lixeira do Google; a CLIO nunca esvazia a lixeira. As chamadas internas do Google Fotos vêm do [Google Photos Toolkit](https://github.com/xob0t/Google-Photos-Toolkit) (MIT). Precisa do Chrome (ou Edge) instalado.

## Log

`%LOCALAPPDATA%\Ecossistema\CLIO\Logs\AAAA-MM-DD.log` (um arquivo por dia, 30 dias guardados).

## Requisitos

- Windows, Python 3.12 e [uv](https://docs.astral.sh/uv/).
- Placa de vídeo é opcional: a IA usa a GPU pelo DirectML e cai para a CPU se não houver.

```bash
uv sync
uv run clio
```

## Desenvolvimento

```bash
uv sync --extra dev
uv run pytest
```

Arquitetura e decisões técnicas em `docs/ARQUITETURA.md`; o que o app faz hoje em
`docs/FUNCIONALIDADES.md`; pendências em `docs/TODO.md`.

## Créditos

- Nomes das cidades das viagens: [GeoNames](https://www.geonames.org/) (`cities1000`, CC-BY 4.0), baixado uma vez para `data/modelos/cidades.npz`.
