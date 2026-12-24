# TODO

Só pendências. Item implementado sai daqui (vai para o CHANGELOG).

## Calibrar Borradas
- **Prioridade:** Baixa · **Complexidade:** Baixa
- `LIMIAR_NITIDEZ` (60) ainda é o da pasta de teste; conferir a categoria Borradas com o usuário. As outras categorias foram calibradas na 0.31.0.
- Medido em 2026-12-24, só lendo: 687 fotos passam pelo teste de nitidez. Quantas iriam para Borradas com cada limiar: 40 → 11, 50 → 20, **60 → 32 (atual)**, 70 → 37, 80 → 43, 100 → 51.
- Segunda medida, para separar borrada de foto com fundo liso ou desfocado: a nitidez do melhor pedaço da foto (percentil 95 de uma grade 8×8, em 1024 px). Nas nítidas ela quase sempre passa de 350; em 28 das 32 Borradas fica abaixo de 120, e nas outras 4 há um pedaço mais nítido (possível engano). Entre 60 e 100 há 18 fotos fora de Borradas, 13 delas com esse valor abaixo de 120 (possíveis borradas que escaparam).
- Opções: **A)** manter 60 (32 fotos); **B)** subir para 80 (43, mais 11); **C)** 100 com melhor pedaço abaixo de 120 (42: tira as 4 duvidosas e põe as 13 e mais um documento), que exige guardar a segunda medida no banco. A sugestão é a C, depois de o usuário olhar essas 18 fotos; sem isso, manter 60.

## Ícone da CLIO
- **Prioridade:** Baixa · **Complexidade:** Média
- `assets/logo_clio.png` e `assets/icone_clio.png` + `.ico` (padrão de dois arquivos), com o `.ico` em `clio/web/icone.ico` para a janela e o favicon. Hoje a barra de tarefas usa o ícone padrão e o log registra `/favicon.ico` 404. Fica para depois, junto com os ícones dos outros projetos.
- Artes prontas separadas para o usuário escolher (2026-12-24, fora do repositório): para o logo, as pinturas da musa Clio de Johannes Moreelse (domínio público) e de Charles Meynier (CC0, Cleveland Museum of Art), as duas no Wikimedia Commons; para o ícone pequeno, a câmera com flash do Fluent Emoji da Microsoft (MIT).

