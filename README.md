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
6. **Desfazer** volta a última organização.

**Demo** mostra a animação com uma biblioteca falsa, sem tocar em arquivos.

### Apagar no Google Fotos

A API do Google não apaga fotos; quem apaga é a extensão `extensao/` no Chrome, com a sua sessão. Instalação (uma vez):

1. Abra `chrome://extensions` e ative o **Modo do desenvolvedor**.
2. **Carregar sem compactação** → escolha a pasta `extensao` deste repositório.

Depois: **Limpar Google** (topo da CLIO) → marque → **Apagar no Google**. O Google Fotos abre e a extensão mostra o botão "Mover para a lixeira". As fotos ficam 60 dias na lixeira do Google; a CLIO nunca esvazia a lixeira. As chamadas internas do Google Fotos vêm do [Google Photos Toolkit](https://github.com/xob0t/Google-Photos-Toolkit) (MIT).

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
