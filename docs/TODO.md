# TODO

Só pendências. Item implementado sai daqui (vai para o CHANGELOG).

## Calibrar a IA com fotos reais
- **Prioridade:** Alta · **Complexidade:** Baixa · **Status:** aguardando o Takeout do usuário
- Os limiares (`LIMIAR_CONFIANCA_IA`, `LIMIAR_NITIDEZ`) e os prompts foram ajustados com uma pasta de teste quase sem fotos reais.

## Pessoas e coleções (0.5.0)
- **Prioridade:** Alta · **Complexidade:** Média · **Status:** próxima entrega
- Filtro **Pessoa** no topo a partir das marcações do Google (campo `people` do .json do Takeout: 3.016 fotos, 59 nomes): a pilha e os cards mostram só as fotos da pessoa.
- Grupo **Coleções** a partir dos álbuns (tabela `albuns`), com navegação Coleção → Ano.
- RDPA dos outros anos: aprender o local do sítio pelo GPS das fotos do álbum "RDPA 2025" e achar as fotos tiradas lá em outros anos.

## Aniversários (0.6.0)
- **Prioridade:** Média · **Complexidade:** Média
- Detectar festas com bolo por dia; navegação Ano → Aniversariante, com o aniversariante sugerido pelas pessoas marcadas naquele dia e confirmado uma vez.

## Nota de qualidade além da nitidez
- **Prioridade:** Baixa · **Complexidade:** Média
- Na sugestão de "Quase iguais", considerar olhos abertos e exposição, não só a nitidez.

## Pessoas por rosto (sem marcação do Google)
- **Prioridade:** Baixa · **Complexidade:** Alta
- Para fotos que nunca passaram pelo Google (só celular): detecção e agrupamento de rostos (InsightFace em ONNX, mesmo runtime).

## Comando de voz na GAIA
- **Prioridade:** Baixa · **Complexidade:** Baixa
- "Gala, abre o Clio" e "quantas fotos novas?" (a bandeja e a vigia diária já existem).

## Lado do Google Fotos
- **Prioridade:** Baixa · **Complexidade:** Média
- Exportar a lista do que apagar ou agrupar no Google Fotos (a API não permite ler a biblioteca toda; Takeout continua sendo a entrada).
