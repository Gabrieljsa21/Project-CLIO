# Funcionalidades do CLIO

Estado atual do app (0.2.0).

O CLIO abre numa janela própria; fechar a janela encerra o CLIO. Pela bandeja da GAIA: "CLIO" > "Ligar" ou "Configurações" (traz a janela para a frente).

## Tela principal

| Elemento | O que faz |
|---|---|
| Escolher pasta | Abre a janela do Windows e analisa a pasta e as subpastas (menos `Clio/`). |
| Demo | Biblioteca falsa só para ver a animação; não toca em arquivos. |
| Separar (`Espaço`) | Miniaturas voam da pilha para os cards; contadores sobem até o total. |
| Replay (`R`) | Remonta a pilha e separa de novo. |
| Organizar | Pergunta Copiar ou Mover e leva os arquivos para `Clio/<Grupo>/<Categoria>/`. |
| Desfazer | Volta o último Organizar (apaga só as cópias, ou devolve os movidos). |
| Números | Arquivos, fotos, vídeos, duplicatas, espaço liberável (duplicatas + quase iguais + borradas) e estado da IA. |
| Card | Clique abre a revisão da categoria. |

## Revisão

Grade com as miniaturas da categoria. Clique marca; "Mover" leva as marcadas
para a categoria escolhida. "Devolver para a IA" apaga a correção manual. A
correção fica no banco e vale nas próximas análises.

## Categorias

- **Pessoas:** Selfies, Grupos, Retratos (IA).
- **Momentos:** Comida, Pets, Festas (IA); Dia a dia (confiança baixa da IA).
- **Lugares:** Paisagens, Cidade (IA); Viagens (GPS longe de casa).
- **Utilitários:** Prints (nome, PNG sem câmera no formato de tela, ou IA), Documentos, Memes (IA).
- **Vídeos:** Curtos (até 10 s), Médios (10 a 60 s), Longos (mais de 60 s).
- **Limpeza:** Duplicatas (SHA-256), Quase iguais (rajadas), Borradas (nitidez), Outros arquivos.

## Google Takeout

O `.json` ao lado de cada foto completa data e GPS quando o EXIF não tem, e
acompanha a foto ao Copiar ou Mover.
