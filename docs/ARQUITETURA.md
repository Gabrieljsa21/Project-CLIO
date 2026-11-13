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

## Pendências

Ver `docs/TODO.md`.
