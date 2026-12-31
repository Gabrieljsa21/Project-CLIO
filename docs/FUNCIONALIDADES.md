# Funcionalidades da CLIO

Estado atual do app (0.11.0).

A CLIO abre numa janela própria; fechar a janela encerra a CLIO. Abrir de novo com ela aberta só traz a janela para a frente. Pela bandeja da GAIA: "CLIO" > "Ligar" ou "Configurações" (traz a janela para a frente).

## Tela principal

| Elemento | O que faz |
|---|---|
| Escolher pasta | Abre a janela do Windows e analisa a pasta e as subpastas (menos `Clio/`). |
| Dicas | Passar o mouse num botão ou num ⓘ abre um balão com título, explicação curta e atalhos. |
| Demo | Biblioteca falsa só para ver a animação; não toca em arquivos. |
| Separar (`Espaço`) | Miniaturas voam da pilha para os cards; contadores sobem até o total. |
| Replay (`R`) | Remonta a pilha e separa de novo. |
| Organizar | Pergunta Copiar ou Mover e leva os arquivos para `Clio/<Grupo>/<Categoria>/`. |
| Desfazer | Volta o último lote (exclusão, Organizar ou a separação da Lixeira e da Pasta trancada). Pede confirmação dizendo o que vai voltar. |
| Números | Arquivos, fotos, vídeos, duplicatas, espaço liberável (duplicatas + quase iguais + borradas) e estado da IA. |
| Card | Clique abre a revisão da categoria. |
| Neste dia | Aparece quando há fotos do mesmo dia em anos anteriores; abre a coleção Neste dia. |

## Revisão

Grade com as miniaturas da categoria, aberta em **A conferir** (o que ninguém
confirmou ainda; **Todas** mostra também as conferidas, e um ponto dourado marca as que faltam).
O rodapé diz quantas faltam. Clique marca, Shift+clique marca o intervalo,
Ctrl+A (ou "Selecionar tudo") marca todas; Del exclui as marcadas (com confirmação). O botão ⤢ no topo põe a tela cheia (lembrado). Na foto ampliada (duplo clique, ⤢ ou Espaço): **Excluir** (Del, sem diálogo; print da Steam pede um segundo Del na primeira vez, porque sai também da Steam Cloud), **Mover para…** e **Conferir** (Enter), sempre passando para a foto seguinte. Em **Prints**, uma coluna à esquerda lista Todos, cada jogo (com a contagem do filtro) e Outros prints; clicar num jogo mostra só os prints dele, e Selecionar tudo vale para ele. As ações abaixo só aparecem com
alguma foto marcada.

- **Conferir** (Enter): estão na categoria certa. A categoria vira manual, a IA não
  muda mais, e elas saem de A conferir.
- **Mover para…**: escolher a categoria já leva as marcadas para ela (o
  arquivo fica onde está). "Devolver para a IA" apaga a correção manual.
  **+ Nova categoria**, no fim da lista, abre o nome e o grupo (Pessoas,
  Momentos, Lugares ou Utilitários); Criar cria a categoria e move as marcadas
  para ela. Categoria sua não recebe nada da IA: as fotos entram só pelo Mover para.
- **Jogo…** (só em Prints): põe as marcadas num jogo que já existe, em
  "Sem jogo" (vão para Outros prints) ou num **+ Novo jogo** (nome ao lado,
  Enter cria). Vale também para Virtual Realms. A foto ampliada tem o mesmo
  seletor na barra do topo, e as páginas de jogo de Virtual Realms (Sem jogo
  também) o têm na foto ampliada. Arrastar as marcadas para um jogo da lista
  da esquerda faz o mesmo; soltar em Outros prints tira o jogo. Em Outros
  prints, o topo sugere jogos ("Parece Blade & Soul") com Selecionar e Aceitar.
- **Excluir** (com confirmação): as marcadas e as cópias delas
  nas pastas de álbum vão para `Clio/Descartadas`, com Desfazer; prints da Steam
  saem também da Steam Cloud, com a HESTIA ligada.

A tela muda na hora e continua aberta. **Ver grande**: duplo clique, o ⤢ da
miniatura (ao passar o mouse) ou Espaço (a última clicada) abrem a foto ampliada,
com ← → para andar e Esc para fechar. O 📂 de cada miniatura abre o Explorer
com o arquivo selecionado; ele também aparece na foto grande da comparação e na
foto ampliada das coleções. A correção fica no banco e vale nas próximas análises.

## Categorias

- **Pessoas:** Selfies, Grupos, Retratos (IA).
- **Momentos:** Comida, Pets, Festas (IA); Dia a dia (confiança baixa da IA).
- **Lugares:** Paisagens, Cidade (IA); Viagens (GPS longe de casa).
- **Utilitários:** Prints (capturas de tela de celular, PC e jogos: nome, PNG sem câmera no formato de tela, tudo da pasta Steam, ou IA), Documentos, Artes (ilustrações, desenhos, memes; IA). Foto com câmera nunca vira Prints: se é de pessoa, vai para a categoria de pessoas; senão, Dia a dia. As capturas de cada jogo ficam agrupadas em Coleções.
- **Vídeos:** Curtos (até 10 s), Médios (10 a 60 s), Longos (mais de 60 s).
- **Limpeza:** Duplicatas (SHA-256, mais a mesma foto recomprimida, como a cópia do Google de um print da Steam, ou reduzida, como a que voltou pelo WhatsApp; fica a de maior resolução), Quase iguais (rajadas de até 30 s, a mesma cena em até 3 minutos e a mesma cena em qualquer data, como a foto cortada ou editada baixada de novo; prints só entram pela rajada), Borradas (nitidez), Outros arquivos.

## Pessoas

- Campo **Pessoa** no topo: lista as pessoas marcadas no Google Fotos (as mais fotografadas primeiro). Aceita parte do nome, sem acento. Com uma pessoa escolhida, a pilha, os cards, os números e as coleções mostram só as fotos dela; o × volta para todas.

## Coleções

- Botão **Coleções**: cada álbum do Google vira uma coleção (o ano no fim do nome sai: "RDPA 2025" → "RDPA"). Coleções → Coleção → Divisão → fotos; clicar numa foto amplia (← → navegam, Esc fecha).
- **Divisões**: cada coleção se divide do jeito que faz sentido para ela. Evento que se repete, **por edição** ("2024", "2025"); poucas saídas grandes, **por saída** ("mai 2023 · Serra do Cipó"), com as fotos soltas em "Avulsas"; fotos espalhadas por 3 anos ou mais, **por ano**; coleção com menos de 50 fotos ou de um dia só abre direto nas fotos. O seletor no topo da coleção troca a divisão (Automática, Por ano, Por saída, Por edição, Sem divisão).
- **Sugestões**, no fim da página de uma coleção: até 60 fotos da biblioteca parecidas com as dela (prints, artes, documentos e vídeos não). Clique marca as que são; "Adicionar N" põe as marcadas e as que ficaram sem marca não voltam (sem nenhuma marcada, o botão é "Nenhuma é"). Duplo clique amplia.
- Coleção concentrada num lugar longe de casa (mais de 5 km) puxa as outras fotos tiradas ali (ⓘ no título mostra quantas).
- Seção **Viagens**: dias seguidos com fotos a mais de 50 km de casa (pelo GPS), com o nome da cidade e o mês ("Ouro Preto e Mariana · abr 2023"); as fotos sem GPS desses dias entram junto (prints, jogos, artes e documentos não). Abrem, renomeiam e ocultam como qualquer coleção. Só aparecem viagens com fotos que têm localização: na biblioteca atual, 3 (o Takeout e o WhatsApp perdem o GPS da maioria).
- **Da agenda**: eventos da agenda com fotos naquelas datas. "Criar coleção" usa o nome do evento; se já existe uma coleção com esse nome (RDPA 5.0 → RDPA), as fotos entram nela. "Ignorar" esconde.
- Na página de uma coleção: **Renomear** (Enter salva, Esc cancela, vazio volta ao nome do álbum) e **Ocultar** (com "Desfazer" no aviso). **Ocultas (N)**, no fim da lista, traz de volta com "Mostrar". Dois álbuns com o mesmo nome novo viram uma coleção só. Aniversários não se renomeia nem se oculta.
- **Fotos do WhatsApp**: cada pasta em `<biblioteca>/WhatsApp/` é um álbum e vira coleção como os do Google. É onde o THOTH põe sozinho as fotos de um rolê dos grupos ("RDPA 12-2026" cai na coleção RDPA). Elas ficam também na categoria **WhatsApp** (Momentos), a área separada para conferir e excluir o que não quiser; Mover para tira de lá.
- **Neste dia**: primeiro ladrilho de Coleções, com as fotos de hoje em anos anteriores separadas por ano. Só pessoas, momentos e lugares.
- **Melhores**: em páginas com 40 fotos ou mais, mostra só as 20 melhores (nítidas, olhos abertos, boa luz), espalhadas pelo evento. Clicar de novo volta para todas.
- Coleção de evento que se repete mostra "Talvez seja ...": dias de outros anos com 3+ pessoas da turma juntas. "É ..." põe o dia inteiro na coleção; "Não é" esconde.
- **No celular:** peça à GAIA, na Conversa, as mídias de um evento ("me manda as fotos da RDPA 2025"). Ela procura nas coleções e na agenda, com a CLIO aberta ou fechada, e mostra tudo numa pasta só. Coleção oculta não aparece.

## Aniversários

- Primeira coleção do botão **Coleções**: Aniversários → Ano → Aniversariante → fotos (o dia inteiro do aniversário).
- Cada ano mostra os confirmados (ladrilho por aniversariante) e "Para confirmar": data, fotos de amostra, nome sugerido (editável, com a lista de pessoas), "Não é" e "Confirmar".
- Com a agenda pessoal (exportada pela GAIA), "Aniversário X" vira a data de X: festas perto dela sugerem X, e dias com X nas fotos perto da data aparecem "pela agenda". Os aniversariantes da agenda naquela época aparecem como atalhos clicáveis.
- Ao confirmar, a CLIO aprende a data da pessoa e sugere o aniversário dela nos outros anos.
- Com o filtro de pessoa, aparecem só os aniversários em que ela está.

## Jogos e Steam

- Os prints da Steam do PC são copiados sozinhos para `Biblioteca\Steam\<Jogo>` (só os novos; a pasta da Steam não muda). Jogos adultos (classificação da loja) vão para a pasta privada.
- **Coleções → Virtual Realms**: a coleção dos jogos, um ladrilho por jogo; dentro, os prints em ordem de data e a foto ampliada. Os álbuns de jogo do Google (BDO, B&S) entram nela pelo jogo e não aparecem sozinhos; as fotos do álbum Virtual Realms sem jogo identificado ficam em "Sem jogo" até a sugestão por parecidos acertar o jogo.
- **Para confirmar**: álbuns de print (B&S, BDO...) e prints parecidos com os de um jogo conhecido; edite o nome e confirme, ou "Não é jogo".
- **Enviar para a Steam** (página de um jogo que não veio da Steam, ex.: Blade & Soul do Google): escolha o jogo da Steam (nome, link da loja ou appid); com a Steam fechada, os prints vão para a pasta de prints dele. Depois, na Steam: Biblioteca → o jogo → Prints → selecione → Enviar.
- **Privado** (página de um jogo da Steam): os prints vão para a pasta privada e somem da CLIO.
- **Nuvem da Steam** (página Jogos; só aparece com a HESTIA ligada): mostra quantas capturas estão na Steam Cloud, quantas já têm cópia no HD e quantas só estão na nuvem, por jogo. **Baixar** traz as que faltam (jogo adulto vai para a pasta privada). **Limpar a nuvem** pede confirmação, com um jogo por linha, e apaga da nuvem só as que têm cópia no HD conferida; as cópias no HD ficam. Na confirmação: "Só as excluídas" (as repetidas excluídas na revisão de Quase iguais; a melhor fica na Steam) ou "Todas com cópia no HD".

## Revisão de duplicatas e quase iguais

- Clicar no card **Duplicatas** abre a lista de grupos de arquivos idênticos. Cada cópia tem uma ficha (Manter/Excluir, resolução, tamanho e data, origem, nome do arquivo), com o dado que decidiu em dourado; à direita, o motivo ("Maior resolução", "Origem Steam", "Arquivo maior", ou "Menor resolução" quando a sua escolha contraria a regra). A sugestão fica com a maior resolução; empatada, a origem (Steam, depois Google Fotos) e o arquivo maior. Em **Manter**, no rodapé, dá para escolher outra origem para todos os grupos pendentes (ex.: "Google Fotos"); o botão vira "Manter <origem>". "Aceitar sugestões" decide todos; "Um a um" ou clicar numa linha abre a comparação.
- Clicar no card **Quase iguais** abre a comparação: um grupo por vez, a foto em foco grande e as outras numa fita embaixo (clicar na miniatura muda o foco), ★ na sugerida, selo "Manter"/"Descartar" em cada uma.
- **Olho fechado:** selo ◡ na foto em que alguém está de olho fechado. **Escura ou estourada:** aviso na foto bem pior de luz que a melhor do grupo (noite não conta). A sugerida é a sem olho fechado, depois a bem exposta, depois a mais nítida. Só avisos: nada é descartado por isso.
- Teclado: ← → mudam a foto em foco, Espaço marca ou desmarca a foto em foco, 1 a 9 marca ou desmarca pelo número, Enter confirma, Delete exclui o grupo inteiro, M mantém o grupo inteiro, R gira a foto em foco (Shift+R para a esquerda), Backspace volta ao grupo anterior, PageDown pula, F (ou o botão ⤢) amplia a comparação para a janela inteira, Esc sai e guarda. Passar o mouse sobre a foto grande abre a lupa (retangular, 4 vezes, do arquivo original). Pode ficar mais de uma, todas ("Manter todas") ou nenhuma ("Excluir todas"). Rodapé: Excluir todas, Manter todas e Confirmar à esquerda, perto das miniaturas; Voltar, Pular e Finalizar à direita. No topo, o total de fotos mantidas e excluídas nos grupos já decididos. ↺ ↻ no canto da foto grande giram 90° o próprio arquivo (JPEG pela orientação EXIF, sem recomprimir; PNG, WebP e BMP pelos pixels). "Finalizar" abre o resumo para excluir as marcadas até o momento; o resto continua depois. A mesma rajada em duas datas (reenviada pelo WhatsApp) aparece num grupo só.
- **Parecidas mantidas:** toda foto que você mantém num grupo ganha essa etiqueta na hora. Grupo só com fotos etiquetadas não volta à revisão, mesmo que tenham sido mantidas em grupos diferentes. Só volta se tiver uma foto que você ainda não viu, e aí as mantidas vêm como sugestão.
- Excluir uma foto em Quase iguais leva junto as cópias dela nas pastas de álbum do Takeout (o mesmo item no Google). Cópias de fotos já excluídas antes disso não aparecem na revisão e entram no próximo Excluir; a tela diz quantas são. Sem grupo para revisar, o card abre direto essa tela.
- Ao fim (ou "Depois"), a tela mostra quantas serão excluídas e o espaço liberado; "Excluir" pede confirmação e leva para `Clio/Descartadas` (com Desfazer). Nada é apagado do HD. Prints da Steam excluídos saem também da Steam Cloud, com a HESTIA ligada; isso o Desfazer não volta.

## Limpar o Google Fotos

- **Limpar Google** (topo, aparece quando há excluídas que vieram do Google): fotos excluídas na CLIO agrupadas pela cópia que fica na biblioteca. "Sem outra cópia" (quase iguais excluídas) vem desmarcado. Clique numa miniatura para marcar ou desmarcar; a caixa do grupo marca todas.
- Rodapé: a conta do Google conectada ao Chrome da CLIO. Na primeira vez, **Entrar no Google** abre esse Chrome (perfil só da CLIO, separado do seu Chrome): entre na conta e feche a janela.
- **Apagar no Google** pede confirmação e faz tudo em segundo plano, com andamento: confere o nome de cada foto no Google, manda para a lixeira e confere se entrou. "Falhou" fica marcado na miniatura, com o motivo no hover. As fotos ficam 60 dias na lixeira do Google; a CLIO nunca esvazia a lixeira.

## Google Fotos (álbuns e envio)

- **Google Fotos**, no topo de Coleções: confere sozinha o que já está no Google (sem Takeout) e mostra os álbuns com algo a fazer: "+N" fotos a pôr, "N fora do Google", e "novo" quando o álbum ainda não existe lá. Cada álbum tem a sua caixa.
- **Enviar**: "Para os álbuns" (as fotos dos álbuns marcados que não estão no Google) e "Celular e WhatsApp" (pessoas, momentos e lugares), com quantidade e MB. Ocupam espaço na conta do Google.
- **Sincronizar** envia as escolhidas, cria os álbuns novos e põe as fotos. Nunca tira foto de álbum nem apaga nada. Usa o mesmo Chrome da CLIO do Limpar Google (Entrar no Google uma vez).
- Sem login na última conferência, a tela pede **Entrar no Google** na hora, sem abrir o Chrome antes.

## Google Takeout

- As cópias que o Takeout grava em cada pasta de álbum não aparecem: viram etiqueta do álbum na foto oficial.
- A **Lixeira** do Google não é importada; a **Pasta trancada** vai para `Biblioteca\.privado`, oculta e ignorada pela CLIO.
- A pasta escolhida vira a **biblioteca** e fica salva. Ao abrir, a tela mostra na hora a última distribuição; por trás, com "Conferindo..." no topo, a CLIO importa ZIPs novos e analisa só o que mudou. Os cards só se atualizam se algo mudou, com o aviso de quantas fotos chegaram. Coleções e as revisões continuam abertas durante a conferência; só esperam se as categorias estiverem sendo refeitas.
- ZIPs `takeout-*.zip` na pasta de downloads são extraídos sozinhos para `Biblioteca\Google Fotos` (sem sobrescrever nem apagar o ZIP).
- Sem biblioteca, a tela mostra os 3 passos do Takeout e o botão "Abrir Takeout".
- `--vigiar` faz a mesma importação e análise sem janela (usado pela GAIA uma vez por dia).

O `.json` ao lado de cada foto completa data e GPS quando o EXIF não tem, e
acompanha a foto ao Copiar ou Mover.
