# CLIO

Organizador de fotos pessoal, satélite do ecossistema GAIA. Backend Python
(FastAPI na porta 8795) + interface web em `clio/web/` (HTML/CSS/JS sem build).

## Ao mudar o código

- Visual: tokens da GAIA em `clio/web/css/clio.css`; uma ação dourada por estado da tela; explicação em ⓘ com hover, no balão do componente `dica-web` (`clio/web/js/dica.js`): `# Título` na primeira linha, texto curto e `- Escolha: explicação` nas listas.
- Categorias só em `clio/categorias.py` (a interface lê de `/api/catalogo`).
- Regras de classificação ficam puras em `clio/classificacao.py`, com teste em `tests/`.
- Nunca apagar nem sobrescrever arquivo do usuário; toda operação passa por `organizar.py` e tem Desfazer.
- Testar em pasta descartável, nunca nas fotos reais. `uv run pytest` antes de commitar.
- Log em `%LOCALAPPDATA%\Ecossistema\CLIO\Logs\`; ler antes de perguntar ao usuário o que aconteceu.
- Repositório público: nenhum nome, cidade, caminho ou conta pessoal em código, docs ou testes. O que é pessoal fica em `data/`.

## Ao subir para o git

Cada PR leva, no mesmo commit:

- versão nova em `pyproject.toml` e `clio/__init__.py` e entrada no `CHANGELOG.md` sob `## [X.Y.Z] - AAAA-MM-DD`; tag `vX.Y.Z` no commit mesclado;
- `docs/ARQUITETURA.md` quando a decisão técnica mudar;
- `docs/FUNCIONALIDADES.md` quando mudar botão, categoria ou comportamento (estado atual, conferido no código);
- `docs/TODO.md` só com pendências: item feito sai do arquivo.

Padrão completo: `../Project-GAIA/docs/PADRAO_PROJETOS.md`.
