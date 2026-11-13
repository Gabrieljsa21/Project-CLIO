# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/); versões em [SemVer](https://semver.org/lang/pt-BR/).

## [Unreleased]

## [0.3.1] - 2026-11-13

### Alterado
- A caixa de andamento (importar, analisar, organizar, desfazer) mostra a porcentagem ao lado do título, em dourado (pedido do usuário: "podia mostrar %").

## [0.3.0] - 2026-11-13

### Adicionado
- **Biblioteca fixa**: a pasta escolhida fica salva (`data/config.json`) e o CLIO abre direto nela, analisando só o que mudou.
- **Importação automática do Google Takeout**: ZIPs `takeout-*.zip` que chegam na pasta de downloads (a do Windows, ou a escolhida) são extraídos para `<biblioteca>/Google Fotos`, com as subpastas e a data original; nunca sobrescreve, nunca apaga o ZIP e não reimporta o mesmo ZIP. Uma exportação nova só acrescenta as fotos que faltam.
- **Modo `--vigiar`**: importa ZIPs novos, analisa o que mudou, imprime o resumo em JSON e sai (feito para o agendador da GAIA). Com o CLIO aberto, pede a ele.
- **Tela de início** com os 3 passos do Takeout (detalhes no ⓘ) e o botão "Abrir Takeout"; ao terminar uma análise, aviso de quantas fotos são novas ou vieram do Takeout.

## [0.2.0] - 2026-11-13

### Alterado
- O CLIO abre numa janela própria do Windows (WebView2, o motor do Edge, via pywebview), não mais numa aba do navegador. A janela aparece na hora com "Abrindo o Clio..." e carrega quando o servidor fica pronto; fechar a janela encerra o CLIO. Abrir de novo com ele já aberto traz a janela para a frente.
- "Escolher pasta" usa o diálogo da própria janela.
- `--navegador` mantém o modo antigo (servidor + navegador padrão) e `--sem-janela` sobe só o servidor.

## [0.1.0] - 2026-11-13

### Adicionado (primeira versão)
- Servidor local (FastAPI, porta 8795) com interface web no visual da GAIA.
- Análise incremental de pastas e subpastas em SQLite: SHA-256, miniatura, EXIF (data, câmera, GPS), `.json` do Google Takeout, nitidez, duração de vídeo.
- IA local: CLIP ViT-B/32 em ONNX, imagem na GPU pelo DirectML, texto na CPU; classificação zero-shot por média dos prompts de cada categoria.
- 20 categorias em 6 grupos (Pessoas, Momentos, Lugares, Utilitários, Vídeos, Limpeza), com regras para prints, duplicatas, rajadas (fica a mais nítida), borradas e viagens (GPS longe de casa).
- Pilha em espiral girando e voo das miniaturas até os cards (`Espaço` separa, `R` repete), modo Demo.
- Revisão por card: corrigir a categoria de várias fotos de uma vez; a correção vale nas próximas análises.
- Organizar com Copiar ou Mover para `Clio/<Grupo>/<Categoria>/`, sem sobrescrever, levando o `.json` do Takeout, e Desfazer do último lote.
- Download do modelo com os certificados do Windows (redes com inspeção SSL).
