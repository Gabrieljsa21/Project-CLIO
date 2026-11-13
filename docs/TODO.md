# TODO

Só pendências. Item implementado sai daqui (vai para o CHANGELOG).

## Calibrar a IA com fotos reais
- **Prioridade:** Alta · **Complexidade:** Baixa · **Status:** aguardando o Takeout do usuário
- Os limiares (`LIMIAR_CONFIANCA_IA`, `LIMIAR_NITIDEZ`) e os prompts foram ajustados com uma pasta de teste quase sem fotos reais.

## Escolher a melhor de cada rajada
- **Prioridade:** Alta · **Complexidade:** Média
- Tela que mostra cada grupo de "Quase iguais" lado a lado, com a sugestão destacada, e decide com uma tecla. Nota de qualidade além da nitidez (olhos abertos, exposição).

## Pessoas por rosto
- **Prioridade:** Média · **Complexidade:** Alta
- Detecção e agrupamento de rostos (InsightFace em ONNX, mesmo runtime) para álbuns por pessoa.

## Eventos por data e lugar
- **Prioridade:** Média · **Complexidade:** Média
- Agrupar por dias seguidos e lugar em álbuns ("Praia, jan 2025"), além das categorias.

## Comando de voz na GAIA
- **Prioridade:** Baixa · **Complexidade:** Baixa
- "Gala, abre o Clio" e "quantas fotos novas?" (a bandeja e a vigia diária já existem).

## Lado do Google Fotos
- **Prioridade:** Baixa · **Complexidade:** Média
- Exportar a lista do que apagar ou agrupar no Google Fotos (a API não permite ler a biblioteca toda; Takeout continua sendo a entrada).
