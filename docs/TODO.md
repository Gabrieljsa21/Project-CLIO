# TODO

Só pendências. Item implementado sai daqui (vai para o CHANGELOG).

## Calibrar Borradas
- **Prioridade:** Baixa · **Complexidade:** Baixa
- `LIMIAR_NITIDEZ` ainda é o da pasta de teste; conferir a categoria Borradas (34 fotos) com o usuário. As outras categorias foram calibradas na 0.31.0.

## Pessoas por rosto (sem marcação do Google)
- **Prioridade:** Baixa · **Complexidade:** Alta
- Para fotos que nunca passaram pelo Google (só celular): detecção e agrupamento de rostos (InsightFace em ONNX, mesmo runtime).

## Comando de voz na GAIA
- **Prioridade:** Baixa · **Complexidade:** Baixa
- "Gala, abre a Clio" e "quantas fotos novas?" (a bandeja e a vigia diária já existem).

## Lado do Google Fotos
- **Prioridade:** Baixa · **Complexidade:** Média
- Exportar a lista do que apagar ou agrupar no Google Fotos (a API não permite ler a biblioteca toda; Takeout continua sendo a entrada).
