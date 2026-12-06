# CLIO

Organizador de fotos pessoal do ecossistema GAIA. Lê uma pasta (inclusive um Google Takeout), separa cada arquivo em categorias com IA local, acha duplicatas, rajadas e fotos borradas, e organiza tudo em pastas, sem apagar nem sobrescrever nada.

## Recursos

- Classificação em categorias com IA local (CLIP em ONNX), sem enviar foto para fora.
- Detecção de duplicatas, rajadas e fotos borradas.
- Organização em `<pasta>/Clio/<Grupo>/<Categoria>/`, copiando ou movendo, com Desfazer do último lote.
- Importação automática de ZIPs do Google Takeout.
- Limpeza de fotos no Google Fotos, com as fotos indo para a lixeira do Google.

## Origem do nome e identidade visual

O nome vem de Clio, a musa da história, filha de Mnemosyne, a memória. A ligação com a função é direta: a CLIO guarda e ordena a memória de uma pessoa, que são as fotos.

Ainda sem logo própria.

## Requisitos

- Windows, Python 3.12 e [uv](https://docs.astral.sh/uv/).
- Placa de vídeo é opcional: a IA usa a GPU pelo DirectML e cai para a CPU se não houver.
- Chrome ou Edge instalado, só para apagar no Google Fotos.

## Instalação

```bash
uv sync
```

Para desenvolver: `uv sync --extra dev`.

## Como usar

```bash
uv run clio
```

1. Dê dois cliques em `iniciar_clio.vbs` (ou ligue pela bandeja da GAIA). A CLIO abre na janela dela; fechar a janela encerra a CLIO.
2. **Escolher pasta**: escolha a pasta da biblioteca (ex.: `E:\Fotos`); ela fica salva e a CLIO reabre direto nela. Na primeira vez a IA (~420 MB) é baixada.
   ZIPs do Google Takeout (`takeout-*.zip`) baixados na pasta de downloads são importados sozinhos para `Biblioteca\Google Fotos`.
3. **Separar** (ou `Espaço`): as miniaturas voam da pilha para os cards. `R` repete.
4. Clique num card para revisar e mover fotos que caíram no lugar errado.
5. **Organizar**: escolha Copiar ou Mover. Os arquivos vão para `<pasta>/Clio/<Grupo>/<Categoria>/`.
6. **Desfazer** volta o último lote (exclusão ou organização), depois de confirmar.

**Demo** mostra a animação com uma biblioteca falsa, sem tocar em arquivos.

### Apagar no Google Fotos

A API do Google não apaga fotos, então a CLIO usa a página do Google Fotos num Chrome só dela (perfil em `data/chrome_google`, separado do seu Chrome). Em **Limpar Google**: **Entrar no Google** abre esse Chrome; entre na conta e feche a janela (uma vez só). Depois, marque e **Apagar no Google**: a CLIO faz tudo em segundo plano, com andamento na tela. As fotos ficam 60 dias na lixeira do Google; a CLIO nunca esvazia a lixeira. As chamadas internas do Google Fotos vêm do [Google Photos Toolkit](https://github.com/xob0t/Google-Photos-Toolkit) (MIT).

## Integrações

Todas são opcionais: sozinha, a CLIO organiza qualquer pasta.

- **GAIA:** liga a CLIO pela bandeja e roda a vigia diária da biblioteca (`/api/vigiar`). A GAIA também exporta a agenda em `data/agenda.json`, que a CLIO lê para reconhecer aniversários nas fotos. Sem a GAIA, a análise só roda quando você abre a CLIO e a agenda fica sem uso.
- **THOTH:** deixa as fotos dos rolês dos grupos do WhatsApp em `<biblioteca>/WhatsApp/<álbum>/`, e a CLIO as mostra na categoria WhatsApp. Sem o THOTH, a categoria fica vazia.
- **HESTIA:** só ela fala com a conta da Steam. A CLIO usa o HESTIA para comparar as capturas da Steam Cloud com a pasta `Steam` da biblioteca, baixar as que faltam e apagar da nuvem as que já têm cópia. Sem o HESTIA ligado, essa limpeza avisa que ele está desligado e o resto da CLIO segue normal.

## Logs

`%LOCALAPPDATA%\Ecossistema\CLIO\Logs\AAAA-MM-DD.log` (um arquivo por dia, 30 dias guardados).

## Documentação

- [docs/FUNCIONALIDADES.md](docs/FUNCIONALIDADES.md): o que o app faz hoje.
- [docs/ARQUITETURA.md](docs/ARQUITETURA.md): decisões técnicas.
- [docs/TODO.md](docs/TODO.md): pendências.
- [CHANGELOG.md](CHANGELOG.md): histórico de versões.
- [Padrão dos projetos do ecossistema](../Project-GAIA/docs/PADRAO_PROJETOS.md).

Testes: `uv run pytest`.

## Situação atual

Em uso. A versão atual está no [CHANGELOG.md](CHANGELOG.md).

## Créditos

- Nomes das cidades das viagens: [GeoNames](https://www.geonames.org/) (`cities1000`, CC-BY 4.0), baixado uma vez para `data/modelos/cidades.npz`.
