# TODO

Só pendências. Item implementado sai daqui (vai para o CHANGELOG).

## Calibrar a IA com fotos reais
- **Prioridade:** Alta · **Complexidade:** Baixa · **Status:** aguardando o Takeout do usuário
- Os limiares (`LIMIAR_CONFIANCA_IA`, `LIMIAR_NITIDEZ`) e os prompts foram ajustados com uma pasta de teste quase sem fotos reais.

## Aniversários (0.6.0)
- **Prioridade:** Alta · **Complexidade:** Média · **Status:** próxima entrega
- Detectar festas com bolo por dia; navegação Ano → Aniversariante, com o aniversariante sugerido pelas pessoas marcadas naquele dia e confirmado uma vez.

## Esconder ou renomear coleções
- **Prioridade:** Baixa · **Complexidade:** Baixa
- Álbuns automáticos do Google ("Shots on Shots", "Virtual Realms") aparecem como coleções; permitir esconder ou renomear.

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
