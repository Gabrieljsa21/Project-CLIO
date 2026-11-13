# Arquitetura do CLIO

## Visão geral (0.1.0, 2026-11-13)

Satélite híbrido, no padrão do HERMES: backend Python faz o trabalho pesado e
uma página web servida pelo próprio backend faz a interface.

```
clio/
  main.py           ponto de entrada (uvicorn, log em logs/clio.log)
  api.py            rotas /api/* e a interface em /app/
  config.py         caminhos, porta e limiares de classificação
  categorias.py     catálogo único de grupos e categorias (backend + interface)
  banco.py          SQLite: tabela arquivos (1 linha por arquivo) e operacoes (desfazer)
  midia.py          leitura de foto/vídeo: EXIF, miniatura, dHash, nitidez, .json do Takeout
  ia.py             CLIP em ONNX Runtime (download, carga, embeddings, classificação)
  classificacao.py  regras puras que decidem a categoria final (testadas)
  analise.py        thread de análise com andamento
  organizar.py      copiar/mover/desfazer
  seletor.py        janela nativa de escolher pasta (tkinter em subprocesso)
  web/              index.html, css, js (sem build)
data/               clio.db, miniaturas/, modelos/ (ignorado no git)
```

## Decisões

- **Híbrido em vez de HTML puro.** A página só no navegador teria permissão de
  pasta a cada sessão, sem HEIC, sem análise agendada e sem integração com a
  GAIA. Em Python temos disco inteiro, SQLite, GPU e a porta HTTP para a GAIA;
  a animação continua no navegador, onde é fácil e fluida.
- **ONNX Runtime + DirectML em vez de PyTorch.** Usa a GPU de qualquer
  fabricante no Windows com um pacote pequeno, sem CUDA. Modelos do repositório
  `Xenova/clip-vit-base-patch32`: visão em fp32 (352 MB, GPU) e texto
  quantizado (64 MB, CPU, roda só na carga para os prompts).
- **Prompt ensembling.** Cada categoria tem vários prompts em inglês; o vetor da
  categoria é a média normalizada deles. A confiança é o softmax entre
  categorias (escala 100). Abaixo de `LIMIAR_CONFIANCA_IA` vira "Dia a dia".
- **Regras antes da IA.** Ordem em `classificacao.categoria_final`: correção
  manual > outros > duplicata > vídeo > print > quase igual > borrada > viagem
  > IA. Regras são baratas, explicáveis e testáveis.
- **Rajadas.** Fotos em sequência (até 30 s) parecidas por dHash ou por
  embedding do CLIP formam um grupo; a mais nítida fica na categoria dela e as
  outras vão para "Quase iguais".
- **Viagens.** "Casa" é a célula de ~50 km com mais fotos com GPS; fotos a mais
  de 150 km viram Viagens quando a IA as pôs em Paisagens, Cidade, Comida ou
  Dia a dia (pessoas continuam em Pessoas).
- **Análise incremental.** Mesmo caminho, tamanho e data de modificação não é
  reprocessado. A categoria final é recalculada sempre (barato) para refletir
  regras novas e correções.
- **Segurança dos arquivos.** Nunca sobrescreve (sufixo " (2)"), Mover no mesmo
  disco usa `os.rename`, entre discos copia, confere o tamanho e só então
  remove. Toda operação é gravada em `operacoes` e pode ser desfeita.
- **Download com truststore.** A rede do trabalho faz inspeção SSL; o httpx
  passa a confiar no repositório de certificados do Windows.
- **Animação.** Amostra de até 320 miniaturas na pilha (espiral de girassol com
  ângulo de ouro, inclinada em 54°); os contadores sobem proporcionalmente até
  o total real. Só `transform` e `requestAnimationFrame`.

## Janela própria (0.2.0, 2026-11-13)

- **pywebview (WebView2) em vez de aba do navegador.** Pedido do usuário: "prefiro q seja uma janela". O servidor roda numa thread e a janela no processo principal; fechar a janela encerra o servidor. A janela abre na hora com uma tela de "Abrindo" e troca para a página quando o uvicorn fica pronto (Doherty). Dados da WebView (localStorage) em `data/janela/`.
- **Instância única.** Se a porta 8795 já responde, o segundo início só traz a janela existente para a frente.
- **Escolher pasta** usa `create_file_dialog` da janela; o tkinter em subprocesso fica só para `--navegador`.
- **Ícone.** `clio/web/icone.ico`, se existir, vira o ícone da janela e da barra de tarefas (WM_SETICON); o processo tem AppUserModelID próprio para não agrupar com outros Python. O emblema do CLIO ainda vai ser criado.
- **Sem console.** O `pythonw.exe` do venv do uv é um atalho que abre o `python.exe` base: quem inicia o CLIO deve usar CREATE_NO_WINDOW (console invisível herdado), nunca DETACHED_PROCESS, que fazia o filho abrir um terminal.

## Biblioteca, Takeout e vigia (0.3.0, 2026-11-13)

- **Por que Takeout.** Desde 2025-03-31 a Library API do Google Fotos só lê o que o próprio app enviou; a biblioteca inteira só sai pelo Takeout. Fotos novas do celular chegam por sincronização direta (Syncthing) para `<biblioteca>/Celular`.
- **`preferencias.py`**: `data/config.json` com `biblioteca` (última pasta escolhida) e `pasta_takeout` (padrão: a Downloads do Windows).
- **`takeout.py`**: extrai só `Takeout/Google Fotos|Google Photos/...` para `<biblioteca>/Google Fotos/...`, por arquivo temporário `.parcial` (pulado pela varredura), com a data do ZIP no arquivo para a análise incremental. Arquivo igual (mesmo tamanho) é pulado; diferente ganha " (2)". Cada ZIP vira uma linha em `importacoes` (nome + tamanho) e não é lido de novo.
- **Fase "importando"** antes da varredura, só quando a pasta analisada é a biblioteca.
- **`--vigiar`** para o agendador da GAIA: com o CLIO aberto usa `POST /api/vigiar` e acompanha `/api/estado`; fechado, roda a análise no próprio processo. Resumo `{novos, importados, total}` em JSON na saída padrão.

## Revisão e estrutura do Takeout (0.4.0, 2026-11-13)

- **`biblioteca.py`**: origem de cada arquivo (`ano` = "Fotos de AAAA", `album`, `celular`, `outro`) e as pastas especiais. Lixeira e Pasta trancada já extraídas saem de `Google Fotos/` num lote de `operacoes` (Desfazer); na importação, a Lixeira é pulada e a Pasta trancada vai direto para `.privado` (atributo oculto do Windows, que só esconde no Explorer).
- **`Analise.resolver_copias`**: entre arquivos de mesmo SHA-256, a "oficial" é a mantida na revisão; senão ano > álbum > outro > celular (o Google traz o .json). Cópias em pasta de álbum viram categoria oculta `copia_album` (fora de `/api/resultado` e do Organizar) e o álbum vai para a tabela `albuns` na oficial; as demais são duplicatas.
- **`revisao.py` + tabela `revisoes`**: decisão por grupo (`duplicatas` por SHA, `quase_iguais` por `grupo_rajada`) com `manter`/`descartar`. A reclassificação respeita as decisões (a mantida deixa de ser duplicata/quase igual). Decidir consulta só o grupo (instantâneo) e a tela avança antes da resposta; "aceitar sugestões" grava tudo numa transação (de >10 s para 0,5 s com 194 grupos).
- **`Organizador.descartar`**: move para `Clio/Descartadas/<subpasta de origem>` pelo mesmo `_transferir_lote` do Organizar (o .json do Takeout vai junto; Desfazer volta). Depois de aplicadas, as decisões ficam `aplicada = 1`.
- **`/api/previa/{id}`**: foto em até 1600 px para comparar, com cache em `data/previas/<sha>.jpg`; a tela pré-carrega o próximo grupo.

## Pendências

Ver `docs/TODO.md`.
