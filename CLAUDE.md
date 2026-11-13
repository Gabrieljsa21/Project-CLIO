# CLIO

Organizador de fotos pessoal, satélite do ecossistema GAIA. Backend Python
(FastAPI na porta 8795) + interface web em `clio/web/` (HTML/CSS/JS sem build).

## Documentação (atualizar no mesmo commit da mudança)

- `docs/ARQUITETURA.md`: decisão técnica nova.
- `docs/FUNCIONALIDADES.md`: botão, categoria ou comportamento novo ou que mudou (estado atual, conferido no código).
- `docs/TODO.md`: só pendências; item feito sai.
- `CHANGELOG.md`: entrada sob a versão nova da PR; bump também em `pyproject.toml` e `clio/__init__.py`.

## Convenções

- Visual: tokens da GAIA em `clio/web/css/clio.css`; uma ação dourada por estado da tela; explicação em ⓘ com hover.
- Categorias só em `clio/categorias.py` (a interface lê de `/api/catalogo`).
- Regras de classificação ficam puras em `clio/classificacao.py`, com teste em `tests/`.
- Nunca apagar nem sobrescrever arquivo do usuário; toda operação passa por `organizar.py` e tem Desfazer.
- Testar em pasta descartável, nunca nas fotos reais. `uv run pytest` antes de commitar.
