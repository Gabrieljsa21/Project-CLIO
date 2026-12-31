# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/); versões em [SemVer](https://semver.org/lang/pt-BR/).

## [Unreleased]

## [0.52.1] - 2026-12-31

### Segurança
- **Só a janela do programa usa o servidor local:** um pedido vindo de outra página aberta no navegador, ou com outro endereço no cabeçalho, agora é recusado (403).
- **ZIP do Takeout conferido antes de abrir:** se algum arquivo do pacote apontar para fora da pasta de destino, o ZIP inteiro é recusado e nada é extraído.
- **Nomes de arquivo, álbum e jogo** aparecem na tela sempre como texto, mesmo com símbolos de HTML; a página também só roda os scripts dela (CSP).

### Interno
- Componente `guarda-local` v1 da GAIA (`clio/guarda_local.py`), com teste.

## [0.52.0] - 2026-12-31

### Adicionado
- **Mídias de um evento para a GAIA:** `python -m clio.consulta` acha a coleção, o evento da agenda ou os dias pedidos e devolve a lista de fotos e vídeos, com a janela da CLIO aberta ou fechada. Só lê o banco. Cópias da mesma foto entram uma vez, e coleção oculta não aparece.

## [0.51.3] - 2026-12-27

### Corrigido
- **Abrir de novo não trazia a janela para a frente**, e o ícone às vezes ficava o genérico: o Windows guarda miniaturas de janelas da CLIO já fechadas, com o mesmo título, e uma delas era pega no lugar da janela.

## [0.51.2] - 2026-12-26

### Corrigido
- **Nada rola para o lado:** na comparação, a fileira de fotos de um grupo grande passa para a linha de baixo. Em Duplicatas, um grupo com muitas cópias espremia o texto até uma letra por linha.
- **Nomes com reticências** de jogo, coleção e aniversariante mostram o nome inteiro ao passar o mouse.
- **Fotos cortadas ao meio** na ponta das sugestões de evento e aniversário: agora só aparecem as que cabem inteiras.
- **Tela estreita (celular):** o Fechar das janelas fica sempre à vista, os botões passam para a linha de baixo e a lista de jogos dos Prints fica em cima das fotos.

## [0.51.1] - 2026-12-26

### Corrigido
- **Contagens no formato brasileiro em todas as telas:** fotos por pessoa e por coleção, sugestões, "para confirmar", grupos da comparação e avisos ganham o ponto a cada 3 casas ("Grupo 1.101 de 1.234").

### Alterado
- `Clio.formatarNumero` recebe o número de casas decimais e serve também ao tamanho dos arquivos. O teste `tests/test_numeros.py` acusa tela que formata decimal por conta própria.

## [0.51.0] - 2026-12-24

### Alterado
- **Balão novo nas dicas.** Todo hover abre no balão com seta do ecossistema (componente `dica-web`, `clio/web/js/dica.js`), no lugar do balão do navegador. É o modelo que o usuário escolheu para todos os projetos.
- **Textos revistos.** Toda dica abre com título em dourado, e as teclas da revisão e da comparação viraram lista. O teste `tests/test_dicas.py` acusa dica sem título ou com mais de 180 letras.

## [0.50.0] - 2026-12-08

### Alterado
- **Nome e classificação dos jogos da Steam pela HESTIA:** a CLIO deixou de chamar a loja da Steam e pergunta à HESTIA (`GET /jogo/<appid>`), que é a fonte única desses dados no ecossistema. Com a HESTIA desligada, o nome sai do `appmanifest` local como antes e a próxima importação tenta de novo. As leituras locais (pastas de prints em `userdata`, `SteamPath` no registro) continuam na CLIO, porque só ela usa.
- Componente de log na v2: linhas de `print` com erro ou aviso entram no log com o nível certo.

## [0.49.0] - 2026-12-07

### Alterado
- **Coleções e revisões durante o "Conferindo..."**: continuam respondendo enquanto a CLIO confere o disco depois de abrir. Só esperam quando as categorias estão sendo refeitas, o que acontece quando chegou ou mudou alguma foto. Antes, recusavam com "Aguarde a análise terminar".
- **Sem login no Google, o aviso vem na hora**: conferir os álbuns sem estar logado mostrava "Entre no Google" só depois de 24 a 27 s, o tempo de abrir o Chrome da CLIO para descobrir isso. Agora a CLIO lembra o resultado da última conferência e só abre o Chrome depois de Entrar no Google.
- A primeira lista depois de abrir não é montada duas vezes: a tela espera a que já estava sendo preparada (6,9 s na primeira abertura da 0.48.0).
- Log e janela única passam a usar os componentes do ecossistema (`log` e `instancia-unica`), iguais aos dos outros projetos. O mutex continua com o mesmo nome.

### Corrigido
- Falta de login no Google não aparece mais no log como erro com traceback; vira um aviso de uma linha.

### Removido
- "Comando de voz na GAIA" saiu do TODO: você decidiu que não vale a pena.
## [0.48.0] - 2026-12-06

### Corrigido
- **Uma CLIO por vez**: abrir a CLIO de novo, com ela já aberta, só traz a janela para a frente. Com o servidor ocupado (análise, Google Fotos), uma segunda janela abria por cima da primeira.

### Alterado
- **Abrir sem recarregar**: a tela abre na hora com a última distribuição e confere o disco por trás ("Conferindo..." no topo). Os cards só se atualizam se chegou, mudou ou saiu alguma foto. Antes, cada abertura apagava os cards e refazia a análise inteira (de 1 a 8 min).
- A conferência sem fotos novas caiu de minutos para cerca de 4 s: o que cada `.json` do Takeout diz fica guardado e só é lido de novo se o arquivo mudar, e as categorias só são refeitas quando algo mudou.
- A lista da tela principal vem do cache enquanto nada muda no banco (antes, de 5 a 55 s a cada pedido).

## [0.47.0] - 2026-12-06

### Adicionado
- **Google Fotos em Coleções**: cada coleção e cada jogo vira um álbum no Google Fotos. A coleção que veio de um álbum do Google usa o mesmo álbum (o da edição do ano da foto, como "RDPA 2025"); as outras ganham um álbum novo com o nome delas. Jogo que já tem álbum próprio (Blade & Soul em "B&S") não ganha outro. A CLIO só acrescenta: nunca tira foto de álbum nem apaga álbum.
- **Enviar ao Google**: as fotos dos álbuns que ainda não estão no Google, e as de pessoas, momentos e lugares do celular e do WhatsApp, podem subir junto, para o Google marcar os rostos (o Takeout traz as marcações de volta). A tela mostra quantas e quantos MB antes.
- **Saber o que está no Google sem Takeout**: a CLIO acha cada foto no Google pelo SHA-1 do arquivo, o mesmo hash que o Google guarda do original.

### Corrigido
- Coleções não se redesenha mais por cima de outra janela quando os aniversários terminam de carregar (cerca de 22 s depois de abrir).

### Removido
- "Lado do Google Fotos" saiu do TODO (feito nesta versão).

## [0.46.0] - 2026-12-06

### Adicionado
- **Neste dia**: botão no topo (com a contagem) e primeiro ladrilho de Coleções com as fotos do mesmo dia em anos anteriores, separadas por ano ("há 3 anos · 12 fotos"). Só pessoas, momentos e lugares; prints, artes e documentos ficam de fora.
- **Melhores**: em coleções com 40 fotos ou mais, o botão Melhores mostra só as 20 melhores (nítidas, olhos abertos, boa luz), espalhadas pelo evento em vez de 20 fotos do mesmo minuto. Clicar de novo volta para todas.

### Alterado
- **Limpar Google abre na hora também na primeira vez**: o nome de cada foto no Google, lido do `.json` do Takeout, fica guardado no banco. A primeira abertura depois de ligar o PC caiu de cerca de 1 min para 2,4 s; as seguintes, 0,3 s.

### Removido
- "Pessoas por rosto" saiu do TODO: as fotos só do celular podem passar pelo Google Fotos, que marca os rostos, e voltam pelo Takeout.

## [0.45.0] - 2026-12-06

### Alterado
- **Limpar o Google Fotos abre muito mais rápido**: a busca da cópia que fica usava uma consulta de ~1 s por foto (2.386 fotos: dezenas de minutos no pior caso, 2 min 40 s de média nos logs). Agora é um mapa montado uma vez: 6 s com o HD já lido, cerca de 1 min na primeira leitura depois de ligar o PC, 0,1 s nas aberturas seguintes. Enquanto isso, a CLIO não trava mais esperando o banco.
- **Mudar a categoria responde na hora**: o servidor respondia só depois de reclassificar a biblioteca (9,5 s de média, até 40 s). A reclassificação vai para o segundo plano, uma por vez, juntando correções seguidas, e a tela busca o resultado quando ela termina.
- **Reclassificar ficou 2,7 vezes mais rápido** (13 s para 4,9 s na biblioteca atual): caminho relativo comparado como texto, só as linhas que mudaram são gravadas, e um acesso ao HD por foto descartada em vez de dois. As coleções e os jogos também calculam mais rápido (1,9 s para 1 s).

## [0.44.0] - 2026-12-06

### Adicionado
- **Arrastar para um jogo** em Prints: as fotos marcadas (ou só a arrastada) vão para o jogo em que forem soltas na lista da esquerda; soltar em Outros prints tira o jogo.
- **Sugestões em Outros prints**: "Parece Blade & Soul" com Selecionar e Aceitar, a partir dos prints parecidos com os de um jogo.
- **Jogo… nas páginas de jogo de Virtual Realms** (Sem jogo também), na foto ampliada.

### Alterado
- O rodapé de Prints conta só o jogo aberto ("Faltam X de Y").
- A pasta da Steam "Blade & Soul NEO" aparece como Blade & Soul (os prints dela já estavam lá por decisão sua; vale para os próximos).

### Corrigido
- A coleção Virtual Realms não é mais sugerida como nome de jogo.
- Tornar privado um jogo com apelido (Black Desert, Blade & Soul) acha a pasta da Steam com o nome original.

## [0.43.0] - 2026-12-05

### Alterado

- **Sem dados pessoais no repositório**, para ele poder ser aberto: nomes de amigos e da família nos testes, nos comentários e neste arquivo viraram nomes fictícios, a data de aniversário dos testes mudou de mês, e a cidade de casa saiu do teste de viagens e do comentário de `LONGE_KM`.
- A pasta do Takeout passa a ter como padrão só a Downloads do Windows; quem usa outra põe `pasta_takeout` em `data/config.json` (a deste PC já está lá). Textos que citavam caminhos deste PC dizem "a pasta Steam da biblioteca".

## [0.42.0] - 2026-12-05

### Adicionado
- **Categoria WhatsApp**: as fotos e vídeos que o THOTH traz dos rolês (`<biblioteca>/WhatsApp/`) ficam numa categoria só delas, em Momentos, para o usuário excluir o que não quiser (pedido: "So leva p o CLIO, p uma area separada, ai la eu apago as q n quero"). Correção manual (Mover para) continua vencendo.

## [0.41.0] - 2026-12-05

### Adicionado
- **Álbuns do WhatsApp**: cada pasta em `<biblioteca>/WhatsApp/` é lida como álbum, igual às de álbum do Takeout, e vira coleção. O THOTH 0.46.0 põe ali as fotos de um rolê quando o usuário aceita no Discord.

## [0.40.0] - 2026-12-02

### Adicionado
- **Jogo à mão nos prints** (pedido do usuário: "Como eu envio imagens para dentro de uma pasta de jogo?"): em Prints, com fotos selecionadas, o rodapé ganha **Jogo…** (os jogos que já existem, Sem jogo e + Novo jogo); a foto ampliada ganha o mesmo seletor na barra do topo e passa para a seguinte. A escolha vale também para Virtual Realms e vence a pasta da Steam.

## [0.39.0] - 2026-12-01

### Adicionado
- **Ações na foto ampliada** (pedido do usuário: "qnd tiver passando por ela na forma visualização única, deletar ou fazer qq ação, principalmente deletar apertando del"): aberta de uma categoria, a foto grande ganha Excluir (Del), Mover para… e Conferir (Enter) no topo, e passa para a seguinte. O Del não pergunta (o Desfazer volta); print da Steam, que sai também da Steam Cloud, pede um segundo Del na primeira vez. Na grade, Del exclui as selecionadas (com confirmação).
- **Tela cheia na categoria** (pedido do usuário: "quero poder aumentar janela"): botão ⤢ no topo, lembrado neste PC; a tela de categoria abre maior.

## [0.38.1] - 2026-12-01

### Corrigido
- **Prints com uma lista de jogos ao lado** (pedido do usuário: "N ta acessivel ter de rodar toda categoria p ver as outras"): os títulos no meio da grade obrigavam a rolar a categoria inteira. Agora uma coluna à esquerda lista Todos, cada jogo com a contagem e Outros prints; clicar mostra só os prints daquele jogo, e Selecionar tudo e Conferir valem para ele.

## [0.38.0] - 2026-12-01

### Adicionado
- **Prints separada por jogo** (pedido do usuário: "Pq no prints ta tudo junto ainda em vez de ter separado por jogo"): na tela da categoria Prints, um título por jogo (o com mais prints primeiro) e "Outros prints" no fim, para os que não são de jogo. Clicar no título seleciona todos daquele jogo.

## [0.37.2] - 2026-12-01

### Corrigido
- **Quase iguais pega a mesma cena em poucos minutos** (pedido do usuário, com selfies na rede de 12/10/2022 fora dos grupos): além da rajada de 30 s, fotos tiradas em até 3 minutos com semelhança de 0,90 ou mais se juntam (prints não). Na biblioteca atual: 16 grupos para revisar, 8 deles grupos que você já tinha mantido e voltam com uma foto nova (como o da rede, agora num grupo só).

## [0.37.1] - 2026-12-01

### Corrigido
- **Excluir de dentro de uma categoria sem carregamento** (pedido do usuário: "eu removi 2 fotos e peguei um loading demorado e desnecessario"): depois de excluir, a tela reanalisava a biblioteca inteira (cerca de 30 s com a tela travada). Agora as fotos somem na hora e o servidor só reclassifica, em segundo plano; o Desfazer continua valendo. Organizar e Desfazer ainda reanalisam, porque trazem arquivos de volta ao disco.

## [0.37.0] - 2026-12-01

### Adicionado
- **Álbuns que crescem e se dividem** (pedido do usuário: "acho interessante trazermos os albuns do google fotos p dentro da clio", com Shots on Shots para bares, SSS para praia e Virtual Realms para jogos):
  - **Virtual Realms** é a coleção dos jogos, um ladrilho por jogo, no lugar do antigo "Jogos". Os álbuns BDO e B&S entram nela como Black Desert e Blade & Soul ("Black Desert SA" da Steam é o mesmo jogo); fotos sem jogo identificado ficam em "Sem jogo".
  - **Divisões com bom senso**: RDPA por edição (2023, 2024, 2025), SSS e Shots on Shots por saída ("mai 2023 · Serra do Cipó", com Avulsas no fim), Boardgame por ano; coleções pequenas abrem direto nas fotos. O seletor no topo da coleção troca a divisão (o Eu ficou sem divisão).
  - **Sugestões**: no fim de cada coleção, fotos da biblioteca parecidas com as dela para marcar e adicionar; as não marcadas não voltam.

## [0.36.2] - 2026-12-01

### Corrigido
- **Botão Confirmar virou Conferir** na tela de categoria (pedido do usuário: "esses confirmar é confuso, ele serve como conferir e mover?"): ao lado do "Mover para…", Confirmar parecia confirmar a mudança. Conferir usa a mesma palavra do filtro "A conferir": as fotos estão certas onde estão; mudar é só pelo Mover para.

## [0.36.1] - 2026-12-01

### Corrigido
- **Tela de categoria menos confusa** (pedido do usuário: "essa tela ta confusa"): sem nada selecionado, o rodapé mostra só o andamento e "Selecionar tudo"; Excluir, "Mover para…" e Confirmar aparecem ao selecionar. Escolher o destino em "Mover para…" já move (sai o botão Mudar), e "+ Nova categoria" abre o nome ao lado, com Criar. O selo "Conferida" em toda foto virou um ponto só nas que faltam conferir. Os campos de nova categoria apareciam sempre, porque o CSS passava por cima do `hidden`.

## [0.36.0] - 2026-12-01

### Alterado
- **Jogos entrou em Prints** (pedido do usuário: "Pq ainda tem diferença de Print e Jogos? Não é a msm coisa?"): uma categoria só para capturas de tela, de celular, computador ou jogo (2.401 na biblioteca atual). A IA continua reconhecendo captura de jogo, agora como Prints, e as capturas de cada jogo seguem agrupadas em Coleções. Fotos que você tinha confirmado em Jogos passam para Prints sozinhas.

## [0.35.1] - 2026-11-28

### Corrigido
- **Engrenagem da GAIA não abria a CLIO** (pedido do usuário: "qnd clico na engranagem da CLIO na bandeja, deveria abrir ela. Atualmente to tendo de desligar e ligar"): fechar a janela às vezes deixava o processo vivo com a janela oculta, e a GAIA, achando a CLIO ligada, só tentava trazer à frente uma janela que não aparecia. Agora o fechamento da janela (pelo evento `closed` do pywebview) encerra o processo em até 2 s, mesmo com requisição longa em andamento; a próxima engrenagem sobe a CLIO de novo.

## [0.35.0] - 2026-11-28

### Adicionado
- **Viagens com destino** (pedido do usuário: "Viagens eu acho bem genérico, vc n consegue identificar para onde foi a viagem?"): nas Coleções, a seção Viagens junta os dias seguidos com fotos a mais de 50 km de casa e dá o nome da cidade pelo GPS ("Ouro Preto e Mariana · abr 2023"); as fotos sem GPS desses dias entram junto. A base de cidades (GeoNames) é baixada uma vez e depois funciona sem internet. Na biblioteca atual: 3 viagens, porque o Takeout e o WhatsApp perdem o GPS da maioria das fotos; as do celular, pelo Syncthing, trazem.

## [0.34.0] - 2026-11-28

### Adicionado
- **Categorias suas** (pedido do usuário: "quero poder criar categorias, as vezes eu tiro foto de desenhos q desenhei"): na tela de uma categoria, "+ Nova categoria" no seletor pede o nome e o grupo, cria o card e move as fotos marcadas. A IA não põe nada nelas; as fotos entram pelo Mudar.
- **Ver a foto grande na tela da categoria** (pedido do usuário: "visualizar a imagem maximizada de forma fácil, sem precisar ir pra pasta"): duplo clique, o ⤢ da miniatura ou Espaço abrem a foto ampliada, com ← → e Esc.

### Corrigido
- **Prints e Jogos misturados** (relato do usuário: "N vejo diferença entre Jogos e Prints"): captura de jogo com nome de print ("Screenshot_...", "Captura de Tela") ia para Prints mesmo com a IA dizendo jogo. Agora vai para Jogos; na biblioteca, 70 das 129 fotos de Prints eram jogo.

## [0.33.0] - 2026-11-27

### Adicionado
- **Conferir categoria em lote** (pedido do usuário: "entrar numa categoria, selecionar várias imagens, p de fato confirmar de qual categorias elas pertencem"): a tela da categoria abre em "A conferir", com Confirmar (Enter) para marcar que estão no lugar certo. A IA não as muda mais, elas ganham o selo "Conferida" e o rodapé diz quantas faltam. Shift+clique marca um intervalo, e Ctrl+A ou o botão "Todas" marca todas.
- **Excluir por dentro da categoria** (pedido do usuário: "deveria ser possível excluir imagens de vez por dentro das categorias"): com confirmação, as marcadas e as cópias delas nas pastas de álbum vão para `Clio/Descartadas` (com Desfazer); prints da Steam saem também da Steam Cloud. Novo `POST /api/excluir`.

### Alterado
- Confirmar e Mudar atualizam a grade na hora e a tela continua aberta (antes fechava a cada correção).

## [0.32.1] - 2026-11-27

### Corrigido
- **Quase iguais revisados voltando a cada Excluir** (relato do usuário: "os 14 itens de Quase iguais que acabei de revisar continuam reaparecendo"): o Takeout guarda a mesma foto em cada álbum, e o Excluir movia só uma das cópias. A cópia do álbum seguinte virava a oficial e voltava para a revisão. Agora excluir uma foto leva junto as cópias dela nas pastas de álbum.
- As cópias que já tinham ficado de exclusões antigas (182 na biblioteca, 158 MB, por decisão do usuário) saem da revisão e vão no próximo Excluir, que diz quantas são. Sem grupo para revisar, o card de Quase iguais abre direto o Excluir.

## [0.32.0] - 2026-11-26

### Alterado
- **Lista de duplicatas com as informações para conferir** (pedido do usuário: "essa tela fraca, sem info relevante p o espaço dela. Eu poderia conferir se a seleção está correta só de ver as infos"): cada cópia mostra resolução, tamanho, data, origem e nome do arquivo, com o dado que decidiu em dourado, e a linha diz o motivo da escolha ("Maior resolução", "Origem Steam", "Arquivo maior"). "Menor resolução" avisa quando a cópia mantida é a pior.
- Tamanhos abaixo de 1 MB aparecem em KB (antes, "0 MB").

## [0.31.1] - 2026-11-26

### Corrigido
- **A mesma foto em outra resolução aparecia em Quase iguais** (relato do usuário: "em quase iguais, tem varias imagens identicas porem de proporcao diferente"): a original e a cópia reduzida (ex.: 4128×2322 e 1032×581) não viravam duplicata, porque a proporção arredondava diferente e o CLIP das duas ficava abaixo do exigido. Agora a CLIP compara os pixels das miniaturas, e elas vão para Duplicatas, ficando a maior resolução. Na biblioteca atual: 42 grupos de duplicatas novos, e Quase iguais cai de 116 para 80.

## [0.31.0] - 2026-11-23

### Adicionado
- **Categoria Jogos** (decisão do usuário na calibração): capturas de jogo saem de Prints, que fica só para telas de celular e PC. Tudo da pasta Steam vai para Jogos. Na biblioteca atual: Jogos 2.270, Prints de 1.839 para 146.
- Mudar os prompts da IA refaz a classificação das fotos já analisadas, com os vetores salvos (sem reabrir as fotos).

### Alterado
- **Memes virou Artes** (ilustrações, desenhos, memes e figurinhas), com prompts para arte de anime e desenho a lápis.
- **Categorias calibradas com a biblioteca real:** confiança mínima da IA de 0,30 para 0,25 (retratos e festas reais saem do Dia a dia, que cai de 535 para 198). Foto com câmera que a IA confunde com jogo volta para Selfies, Grupos ou Retratos quando é de pessoa; foto de monitor fica no Dia a dia.

## [0.30.0] - 2026-11-23

### Adicionado
- **A mesma cena em qualquer data cai em Quase iguais** (pedido do usuário: a foto tirada num dia e baixada de novo meses depois, cortada ou editada): fotos com CLIP ≥ 0,95 se juntam mesmo com anos de diferença. Prints ficam de fora dessa regra, porque telas diferentes do mesmo jogo também passam de 0,95.
- **Exposição na sugestão:** a foto bem mais escura ou estourada que a melhor do grupo perde a ★ e mostra "Escura ou estourada". A comparação é dentro do grupo, então fotos de noite não são penalizadas.

### Alterado
- **Rajada compara com todas as fotos dos 30 s**, não só com a anterior: na sequência A, X, B com X diferente, A e B ficam no mesmo grupo desde o início (antes só se juntavam depois que X era excluída).
- **Fim dos grupos de cenas escuras diferentes:** o dHash só junta fotos quando o CLIP também concorda (≥ 0,84). Imagem quase preta engana o dHash.
- Na biblioteca atual: 118 grupos para revisar (341 fotos), além dos 122 já resolvidos que continuam escondidos.

## [0.29.1] - 2026-11-23

### Corrigido
- **Quase iguais voltando a cada revisão** (relato do usuário: "ainda esta aparecendo fotos la a cd nova passada. E sempre as msm fotos, soq em menor qnt"): a etiqueta "parecidas mantidas" da 0.29.0 só era gravada se a CLIO reclassificasse antes do Excluir, o que não acontecia. Agora ela entra no momento da decisão. Fotos mantidas em grupos diferentes que se juntam depois de um descarte também não voltam mais.

### Adicionado
- Log da reclassificação com quantos grupos de quase iguais ficaram escondidos e quais voltam, com as fotos novas de cada um.

## [0.29.0] - 2026-11-23

### Adicionado
- **Parecidas mantidas** (pedido do usuário: "qnd manter mais de uma imagem parecida, coloca elas com uma tag nova, p elas n voltarem a aparecer a menos q tenha uma nova imagem parecida com elas"): o grupo de quase iguais em que você manteve duas ou mais não volta à revisão depois do Excluir. Ele só reaparece se chegar uma foto nova parecida, com as mantidas como sugestão. Os grupos já revisados assim também ganham a etiqueta: na biblioteca atual, os Quase iguais pendentes caem de 240 para 109.

## [0.28.0] - 2026-11-19

### Adicionado
- **Mostrar na pasta** (pedido do usuário: "eu cliquei em mover um vídeo, o que aconteceu com ele? Só queria ver ele na pasta"): 📂 nas miniaturas da revisão de categoria (ao passar o mouse), na foto grande da comparação e na foto ampliada das coleções. Abre o Explorer com o arquivo selecionado, sem mexer nele.

### Alterado
- O botão "Mover" da revisão de categoria virou "Mudar categoria", e o aviso diz "Categoria de N alterada": ele só troca a categoria na CLIO, o arquivo fica onde está.

## [0.27.0] - 2026-11-16

### Adicionado
- **Excluir na revisão apaga também da Steam Cloud** (pedido do usuário: "as imagens semelhantes, as que eu excluir, tem de excluir dentro da Steam também"): os prints da pasta Steam que vão para `Clio/Descartadas` saem da Steam Cloud pela HESTIA logo depois, só os desse lote e só com a cópia no HD conferida. A confirmação do Excluir avisa quantos prints saem da nuvem e que o Desfazer não os traz de volta; com a HESTIA desligada, avisa que eles continuam lá (o "Limpar a nuvem", com "Só as excluídas", resolve depois).

## [0.26.0] - 2026-11-16

### Adicionado
- **A mesma foto em outra resolução vira duplicata** (pedido do usuário: "tem algumas fotos que são as mesmas mas em resolução diferente, deveriam ter entrado no duplicadas, e priorizado a de melhor resolução"): o original da câmera (3456×4608) e a cópia que voltou pelo WhatsApp (864×1152) saem dos quase iguais e viram duplicata, e a sugestão é a de maior resolução. Na biblioteca atual: 33 grupos novos, quase iguais de 375 para 297.

### Alterado
- Nas duplicatas, a maior resolução vem antes da origem na escolha de qual fica.

## [0.25.0] - 2026-11-16

### Adicionado
- **Girar fotos** na comparação (pedido do usuário: "coloca uma opção para girar fotos 90 graus"): ↺ ↻ no canto da foto grande, ou R e Shift+R. Gira o próprio arquivo: JPEG pela orientação EXIF, sem recomprimir; PNG, WebP e BMP pelos pixels. A miniatura, a prévia e a análise da foto são refeitas na hora.

## [0.24.0] - 2026-11-16

### Adicionado
- **Total de mantidas e excluídas** no topo da comparação (pedido do usuário: "ir contando quantas tão ficando em manter e quantas em excluir, no total"): "Manter 87 · Excluir 22", somando os grupos já decididos; muda a cada Confirmar.

### Alterado
- Rodapé da comparação invertido (pedido do usuário: "o excluir, manter e confirmar na esquerda, que é próximo às fotos"): Excluir todas, Manter todas e Confirmar à esquerda; Voltar, Pular e Finalizar à direita.

## [0.23.0] - 2026-11-16

### Adicionado
- **Manter todas** na comparação de Duplicatas e Quase iguais (pedido do usuário: "deveria ter um manter todas ao lado do descartar todas, e o confirmar lá perto também"): mantém o grupo inteiro e vai para o próximo; atalho M.

### Alterado
- Rodapé da comparação: Voltar, Pular e Finalizar (antes "Parar aqui") à esquerda; Excluir todas, Manter todas e Confirmar juntos à direita.

## [0.22.1] - 2026-11-16

### Corrigido
- **Desfazer confundido com descartar** (pedido do usuário: "confundi o nome descarte com desfazer, renomeia para excluir, e pede confirmação para ambos, avisando o que vai ser feito"): o Desfazer voltou sem aviso 353 fotos que tinham acabado de sair. Agora a ação da revisão se chama **Excluir** (Excluir todas, Excluir, excluídas no Limpar Google e na Steam) e as duas pedem confirmação: "Excluir 354 fotos?" diz para onde elas vão, e "Desfazer?" diz o que volta e de quando (exclusão, Organizar ou a separação da Lixeira e da Pasta trancada). A pasta continua `Clio/Descartadas`.

## [0.22.0] - 2026-11-15

### Adicionado
- **Cópia recomprimida vira duplicata** (pedido do usuário: "tem foto duplicada da steam e google fotos ainda, a 2 e 9 do grupo 49 por exemplo"): o Google Fotos recomprime o print da Steam (850 KB vira 400 KB, com o horário 4 h adiantado pelo fuso) e o WhatsApp reenvia fotos; os bytes mudam e o SHA não pegava. Agora a mesma resolução, o dHash igual e o CLIP acima de 0,995 contam como a mesma foto (prints diferentes tirados segundos depois ficam em 0,96). Ela sai dos quase iguais e entra em Duplicatas com o print da Steam como sugestão; na mesma origem fica o arquivo maior. Na biblioteca atual: 336 cópias, 315 grupos de duplicatas.
- **Limpar Google reconhece a cópia recomprimida:** a tabela `copias` guarda o conjunto mesmo depois do descarte, e a cópia do Google aparece em "Fica em Steam".

### Corrigido
- Decisão de quase iguais cujo grupo deixou de existir (era o print e a própria cópia) é apagada, para não descartar nada fora da tela.

## [0.21.0] - 2026-11-15

### Adicionado
- **Parar aqui na comparação** (pedido do usuário: "n consigo parar por hora e descartar as marcadas até então?"): botão no rodapé que abre o resumo com "Mover descartadas" e "Continuar"; os grupos que faltam ficam para depois.

### Corrigido
- **A mesma foto em grupos diferentes** (pedido do usuário: "se tem parecido com ela em 2 grupos diferentes, os 2 grupos deveriam ser iguais e tar em 1 grupo só"): a rajada original e a mesma rajada reenviada pelo WhatsApp dias depois viravam dois grupos, porque só se comparavam fotos com até 30 s de diferença. Agora rajadas com uma foto praticamente igual juntam num grupo (562 para 478 na biblioteca atual). As decisões já tomadas são somadas; se só uma parte estava decidida, o grupo volta para a revisão.

## [0.20.2] - 2026-11-14

### Alterado
- **Lupa maior e retangular** (pedido do usuário: "pode deixar o zoom maior, e retangular"): o aumento passou de 2,5 para 4 vezes, e o círculo de 240 px virou um retângulo de 420 × 280 px, no formato das capturas.

## [0.20.1] - 2026-11-14

### Corrigido
- **`print` com vários argumentos em linhas soltas no log** (sugestão da sessão da GAIA): o `print("a", "b")` chega ao `write` em pedaços, e cada pedaço virava uma linha. O `registro.py` agora acumula por thread até a quebra de linha, e o `flush` grava o que sobrar.

## [0.20.0] - 2026-11-14

### Adicionado
- **Lupa na comparação** (pedido do usuário: "aquele efeito de lupa, ao passar o mouse sobre a imagem, a parte dela que tá o mouse dá um zoom"): um círculo segue o mouse sobre a foto grande e mostra aquele trecho 2,5 vezes maior, usando o arquivo original (rota `/api/original/{id}`; a prévia aparece enquanto o original carrega).

### Corrigido
- **Laço infinito no log** (a CLIO parou de responder logo depois da 0.18): iniciada pela GAIA, o processo parecia ter console (`isatty` verdadeiro), mas escrever nele dava "Função incorreta"; o erro ia para o stderr, que vira log, que tentava o console de novo. `registro.py` agora grava só no arquivo do dia, com `logging.raiseExceptions = False` e uma trava de reentrada. As sessões dos projetos que copiaram o modelo foram avisadas.

## [0.19.0] - 2026-11-14

### Adicionado
- **Ampliar a comparação** (pedido do usuário: "deixa ser possível maximizar a janela também p ver ainda melhor"): botão ⤢ no topo dos quase iguais, ou a tecla F, faz a comparação ocupar a janela inteira; fica lembrado entre os grupos e as aberturas.

### Corrigido
- **Foto grande sem escurecer** (pedido do usuário: "não escurece ela só por estar desmarcada, essa visão maximizada é p ver a imagem em boa condição"): a foto em foco marcada para descartar aparece com o brilho normal; o selo "Descartar" e a borda continuam mostrando a escolha. As miniaturas da fita seguem esmaecidas.

## [0.18.1] - 2026-11-14

### Corrigido
- `logs/clio.log` entrou no commit da 0.18.0 por engano (o `logs/` saiu do `.gitignore` antes de o log antigo ser movido). O arquivo saiu do repositório, e o conteúdo foi para `%LOCALAPPDATA%\Ecossistema\CLIO\Logs`. O repositório é privado e o log não tinha senha, token nem chave.

## [0.18.0] - 2026-11-14

### Alterado
- **Log fora do projeto, no padrão do ecossistema** (pedido do usuário: "não quero poluir o projeto"): o log saiu de `logs/clio.log` e foi para `%LOCALAPPDATA%\Ecossistema\CLIO\Logs\AAAA-MM-DD.log`, um arquivo por dia, guardando 30 dias. `clio/registro.py` é o modelo de referência que os outros projetos vão copiar: configuração só no ponto de entrada, `print`, stderr e exceções não tratadas (inclusive de threads) também no log, e a tela no terminal quando há um. `logs/` saiu do `.gitignore`.

## [0.17.2] - 2026-11-14

### Corrigido
- **Apagadas no Google marcadas como falha** (relato do usuário: "ele excluiu, porém na CLIO eles ficaram como falha"): na conferência depois da lixeira, o Google responde "não encontrado" para o item que saiu da biblioteca, e a CLIO tratava isso como falha. Agora "não encontrado" conta como feito, tanto na conferência final quanto antes de apagar (foto que já saiu do Google não vai para a lixeira de novo). As 375 do usuário foram reconferidas no Google (só leitura) e marcadas como na lixeira.
- **Separar de novo depois de Mover descartadas** (relato do usuário: "tive que fazer a separação toda de novo"): ao voltar de Mover descartadas, Organizar ou Desfazer com a tela já separada, os cards voltam preenchidos, sem pedir a animação de novo.

### Adicionado
- **Mais log em `logs/clio.log`** (pedido do usuário: "pode pôr logs em tudo para você acompanhar"): toda ação (POST) com o tempo, toda consulta lenta ou com erro, os erros de JavaScript e os avisos mostrados na tela (`/api/log`), e cada passo da limpeza do Google (conta, conferidas, recusadas com o motivo, lotes da lixeira, tempo do Chrome). O log passa de 5 MB para `clio.log.1`, e as linhas de cada download do httpx saíram.

## [0.17.1] - 2026-11-14

### Corrigido
- **Entrar no Google sem resposta** (relato do usuário: "fiz o passo 1 mas não apareceu janela"): ao abrir Limpar Google, o botão "Entrar no Google" aparecia por um instante antes de a conferência da conta começar, e um clique nesse intervalo era recusado sem aviso visível. Agora o rodapé mostra "Conferindo a conta do Google..." até a conferência terminar, e o botão vira "Abrindo o Chrome..." no clique (o Chrome leva alguns segundos para aparecer).

## [0.17.0] - 2026-11-14

### Alterado
- **Limpar o Google Fotos sem extensão** (pedido do usuário: "o mais automatizado possível, e de preferência feito totalmente pelo projeto"): a CLIO abre um Chrome só dela (perfil em `data/chrome_google`). **Entrar no Google** abre esse Chrome numa janela comum para entrar na conta uma vez; depois, **Apagar no Google** roda tudo em segundo plano (Chrome sem janela, comandado pela CLIO), com andamento na tela: confere o nome de cada foto no Google, manda para a lixeira em lotes de 100 e confere se entrou. O rodapé mostra a conta conectada. A extensão `extensao/` da 0.16.0 saiu.
- Dependência nova: `websockets` (fala com o Chrome pelo protocolo de depuração).

## [0.16.0] - 2026-11-14

### Adicionado
- **Limpar o Google Fotos** (pedido do usuário: "além da lista ela tem que conseguir apagar"): botão "Limpar Google" no topo, com quantas descartadas vieram do Google. A tela agrupa pela cópia que continua na biblioteca ("Fica em Steam", "Celular"...; "Sem outra cópia" vem desmarcado), com miniaturas para marcar ou desmarcar. Confirmando, o Google Fotos abre no navegador e a extensão **CLIO no Google Fotos** (`extensao/`, Chrome) confere o nome de cada foto no Google, manda para a lixeira em lotes de 100 e confere de novo; o resultado volta para a CLIO ("Na fila", "Falhou" com o motivo, "na lixeira do Google"). A lixeira do Google guarda por 60 dias. O link de cada foto vem do `.json` do Takeout, que acompanha a foto até `Clio\Descartadas`.

### Alterado
- Índice por SHA-256 na tabela `arquivos` (a busca de cópias varria a tabela inteira: 69 s para 400 fotos, agora 3 s).

## [0.15.0] - 2026-11-14

### Adicionado
- **Escolher qual cópia manter nas duplicatas** (pedido do usuário: "podia permitir escolher qual base manter"): o rodapé da lista de duplicatas mostra "Manter: Sugestão · Steam · Google Fotos..." com quantos grupos pendentes têm cópia de cada origem. A lista mostra a escolha na hora, e o botão vira "Manter <origem>": decide todos os grupos pendentes mantendo a cópia daquela origem (grupo sem cópia dela fica com a sugestão). Grupos já decididos não mudam.

## [0.14.0] - 2026-11-14

### Adicionado
- **Limpar só as descartadas** (pedido do usuário: "quero selecionar as melhores e apagar as repetidas"): a confirmação de "Limpar a nuvem" ganha a escolha entre "Só as descartadas" (as repetidas descartadas na revisão; a melhor de cada cena fica na Steam), o padrão quando há alguma, e "Todas com cópia no HD".
- Ao abrir a Nuvem da Steam, a CLIO refaz a comparação com o HD sem ler a nuvem de novo, então o que foi descartado na revisão já aparece.
- A última leitura da nuvem fica em `data/nuvem_steam.json`: reiniciar a CLIO não obriga a ler as 34 páginas de novo.

## [0.13.0] - 2026-11-14

### Adicionado
- **Nuvem da Steam** (pedido do usuário: baixar e limpar as capturas da Steam Cloud pela HESTIA, comparando com `<biblioteca>/Steam` e pedindo confirmação antes de apagar): botão na página Jogos, que só aparece com a HESTIA (porta 8770) no ar. A CLIO lê a nuvem pela HESTIA (~4 s por página de 50, com andamento) e casa cada captura com o HD por nome original e tamanho. **Baixar** traz as que só estão na nuvem para a pasta do jogo (jogo adulto vai para a pasta privada), conferindo o tamanho. **Limpar a nuvem** abre a confirmação com um jogo por linha (dá para desmarcar) e apaga só as que têm cópia no HD que abre como imagem, conferida de novo na hora. Na conta do usuário: 1.669 capturas, 155 já no HD, 1.514 só na nuvem (~680 MB).
- Print baixado da nuvem e depois descartado não é baixado de novo (`steam_copias`).

## [0.12.1] - 2026-11-14

### Corrigido
- **Prints da Steam iguais a fotos do Google** (pedido do usuário: "pretendo tirar os prints do google fotos, deixar apenas na steam e um backup no hd externo"): a cópia em `Biblioteca\Steam\<Jogo>` passa a ser a oficial e a do Google vira a duplicata sugerida para descarte (antes era o contrário). Na biblioteca do usuário: os 329 prints do B&S enviados ao Blade & Soul NEO.
- **Print da Steam descartado não volta**: a CLIO guarda (tabela `steam_copias`) quais prints já copiou da Steam; um print descartado ou movido não é copiado de novo na análise seguinte.

## [0.12.0] - 2026-11-14

### Adicionado
- **Olho fechado** (pedido do usuário: "ela consegue checar se alguem da foto ficou com olho fechado?"): na comparação, cada foto ganha o selo ◡ quando alguém aparece de olho fechado (MediaPipe Face Landmarker, CPU, ~175 ms por foto, guardado por SHA na tabela `olhos`). A sugestão passa a preferir a foto sem olho fechado e, entre elas, a mais nítida. Rostos pequenos demais não contam (óculos escuros e rostos minúsculos davam falso positivo); o selo nunca descarta nada sozinho.

### Alterado
- **Foto grande na comparação** (pedido do usuário: "mostrar a imagem selecionada em tamanho maior"): a foto em foco aparece grande, com as outras do grupo numa fita embaixo. Teclas novas: ← → mudam a foto em foco, Espaço marca ou desmarca a foto em foco, Backspace volta ao grupo anterior, PageDown pula o grupo (1 a 9, Enter, Delete e Esc continuam iguais).

## [0.11.0] - 2026-11-13

### Adicionado
- **Enviar para a Steam** (pedido do usuário: "os do B&S, pretendo por na steam, no jogo Blade & Soul NEO"): na página de um jogo que não veio da Steam, o botão abre a escolha do jogo na Steam (nome, link da loja ou appid). Com a Steam fechada (há "Fechar a Steam" se ela estiver aberta), a CLIO faz backup do `screenshots.vdf`, copia os prints como `AAAAMMDDhhmmss_N.jpg` (com a data da foto) para a pasta de prints do jogo, gera as miniaturas de 200 px e registra cada um; depois o usuário envia pela própria Steam (Biblioteca → jogo → Prints). Print já enviado para o mesmo jogo não vai de novo.

## [0.10.1] - 2026-11-13

### Corrigido
- **Prints da Steam com a data certa**: todos apareciam em 2026, porque não têm EXIF e a data de modificação era a do download da nuvem da Steam. A data agora vem do nome (`20201211093104_1.jpg` = 11/12/2020 09:31), tanto na análise quanto nas cópias (as já copiadas são corrigidas na próxima análise). Vale para outros nomes com data e hora (`Screenshot_20240101-101010`, `IMG_20230527_141500`) ou só a data (`2017-07-20_...`, meio-dia).

## [0.10.0] - 2026-11-13

### Adicionado
- **Prints da Steam** (pedido do usuário: "seria bom conversar com a steam tbm, eu gosto de manter meus prints la"): a cada análise da biblioteca, os prints novos de `<Steam>/userdata/*/760/remote/<appid>/screenshots` são copiados para `Biblioteca\Steam\<Jogo>` (backup local; a pasta da Steam nunca muda). Nome e classificação vêm da loja (`data/steam_jogos.json`). No PC do usuário: 231 prints de 8 jogos.
- **Jogos adultos na pasta privada**: jogos com descritor de conteúdo sexual adulto ou frequente (3 ou 4) vão para `Biblioteca\.privado\Steam\<Jogo>`, oculta e ignorada pela CLIO (48 prints de 3 jogos). "Privado", na página de um jogo da Steam, faz o mesmo à mão (vence a classificação da loja).
- **Jogos** (pedido do usuário: "nos prints de jogos, quero q seja possivel separar por jogo"): coleção especial com um ladrilho por jogo. O jogo vem da pasta da Steam ou da confirmação do usuário; "Para confirmar" sugere álbuns do Google em que a maioria das fotos é print (B&S, BDO, Virtual Realms) e prints muito parecidos (CLIP) com os de um jogo já conhecido. O nome é editável; "Não é jogo" também fica guardado.

## [0.9.0] - 2026-11-13

### Adicionado
- **Descartar o grupo inteiro** na revisão (pedido do usuário: "no quase iguais, quero poder excluir todas"): botão "Descartar todas" (vermelho, longe do Confirmar) ou tecla Delete; também dá para desmarcar até a última foto e confirmar ("Descarta todas as N"). As fotos vão para `Clio/Descartadas` como as outras descartadas, com Desfazer.

## [0.8.0] - 2026-11-13

### Adicionado
- **Agenda pessoal** (pedido do usuário: "vc n consegue ver minha agenda p ter noção dos eventos?"): a GAIA exporta título e datas do calendário principal da conta pessoal para `data/agenda.json` (GAIA 0.54.0); a CLIO não tem login próprio no Google.
  - **Aniversários pela agenda**: "Aniversário X" dá a data de X e "Meu Aniversário"/"Parabéns!" a do dono. O nome é casado com as pessoas marcadas sem acento nem maiúsculas ("Fer" = "Fernanda", "Leo" = "leo"; parentesco como "Tio Zeca" não casa sozinho com outro tio). Festa perto da data sugere a pessoa (mais peso para quem está nas fotos e para a data mais próxima), e dias com a pessoa em 3+ fotos perto da data viram aniversário "pela agenda", mesmo sem bolo. Na biblioteca real: de 21 para 45 aniversários.
  - Cada aniversário para confirmar mostra os aniversariantes da agenda naquela época como atalhos; clicar preenche o nome (festa conjunta de 19/set/2022: você, Davi e Alice).
  - **Coleções pela agenda**: seção "Da agenda" nas coleções com eventos que têm fotos naquelas datas. "Criar coleção" faz uma coleção com o nome do evento ("Casamento Lucas"); se já existe uma com o mesmo nome, as fotos entram nela ("RDPA 5.0" → RDPA). "Ignorar" esconde.

### Alterado
- Textos no feminino: "a CLIO" (pedido do usuário).

## [0.7.0] - 2026-11-13

### Adicionado
- **Renomear e ocultar coleções** (pedido do usuário): na página de uma coleção, "Renomear" troca o nome ali mesmo (Enter salva, Esc cancela, vazio volta ao nome do álbum) e "Ocultar" tira a coleção da lista, com "Desfazer" no aviso. "Ocultas (N)", no fim da lista, mostra as ocultas com "Mostrar". Dois álbuns renomeados para o mesmo nome viram uma coleção só. Os dias confirmados ("É RDPA") ficam no nome original e não se perdem ao renomear.
- Aviso com ação (`Clio.aviso(texto, tipo, {rotulo, executar})`), usado pelo "Desfazer".

### Alterado
- Renomear e ocultar atualizam a tela na hora (de 3 a 5 s para menos de 0,4 s); a lista completa do servidor chega depois, em segundo plano.

## [0.6.0] - 2026-11-13

### Adicionado
- **Aniversários** (pedido do usuário: "q qnd entrasse escolhia o ano, e depois aniversariante"): primeira coleção do navegador, com Aniversários → Ano → Aniversariante → fotos.
  - Detecção pela IA: fotos de bolo com velas e parabéns, comparadas com festa, refeição, sobremesa e grupo; dias seguidos viram um evento só (festa que passa da meia-noite). Na biblioteca real: 21 aniversários.
  - Aniversariante sugerido pelas pessoas marcadas: quem aparece nas fotos do bolo e tem festas na mesma época em outros anos (especificidade: quanto das festas da pessoa cai naquela data). O dono da biblioteca, que está em quase toda festa, não domina as sugestões.
  - "Para confirmar" em cada ano: nome sugerido editável (lista com todas as pessoas), "Confirmar" ou "Não é".
  - Confirmar ensina a data: os outros anos perto dela, com a pessoa presente, passam a sugerir essa pessoa, inclusive dias sem foto de bolo ("perto da data de um aniversário").

## [0.5.0] - 2026-11-13

### Adicionado
- **Filtro por pessoa** (pedido do usuário: "filtrar so por fotos de uma pessoa especifica"): campo "Pessoa" no topo com as pessoas marcadas no Google Fotos (lidas do .json do Takeout), as mais fotografadas primeiro. Aceita parte do nome, sem acento nem maiúsculas. Escolhida a pessoa, a pilha, os cards, os números e as coleções mostram só as fotos dela (e a pilha já separa sozinha). A cópia do celular herda as marcações da cópia do Google.
- **Coleções** (botão "Coleções"): os álbuns do Google viram coleções, com o ano tirado do nome ("RDPA 2025" vira "RDPA"). Navegação Coleções → Coleção → Ano → fotos, com foto ampliada (← → navegam).
- **Coleção de lugar**: se as fotos com GPS de uma coleção se concentram num lugar a mais de 5 km de casa (o sítio), as outras fotos tiradas ali entram também.
- **Sugestões pela turma** (pedido do usuário: RDPA "todo ano"): em coleção de evento que se repete, os dias de outros anos com 3 ou mais pessoas da turma juntas aparecem como "Talvez seja RDPA"; "É RDPA" põe os dias inteiros na coleção e "Não é" esconde a sugestão.

### Corrigido
- A interface (HTML/JS/CSS) é servida com `Cache-Control: no-cache`: depois de atualizar o CLIO, a janela não fica mais com o JavaScript antigo do cache.

## [0.4.0] - 2026-11-13

### Adicionado
- **Revisão de duplicatas e quase iguais** (pedido do usuário: "validar caso a caso [...] p ficar so com 1 no final"). Clicar no card abre a revisão:
  - **Duplicatas** numa lista com a sugestão (manter a cópia do Google Fotos, que traz o .json); "Aceitar sugestões" decide todas de uma vez, e clicar numa linha abre o grupo.
  - **Quase iguais** um grupo por vez, lado a lado em até 1600 px, com a mais nítida sugerida (★). Clique ou teclas 1 a 9 marcam ou desmarcam (pode manter mais de uma), Enter confirma, ← volta, → pula, Esc sai guardando o que já decidiu; ao reabrir, continua do primeiro grupo pendente.
  - Tela final com quantas vão ser descartadas e o espaço liberado; "Mover descartadas" leva tudo para `Clio/Descartadas` com as subpastas de origem, num lote que o Desfazer volta.
- **Álbuns do Google como etiqueta**: a cópia que o Takeout grava na pasta de cada álbum deixa de ser duplicata (fica oculta, no lugar) e o álbum vira etiqueta da foto oficial (tabela `albuns`, base das coleções da 0.5.0). Na biblioteca do usuário: de 2.818 "duplicatas", 2.629 eram cópias de álbum.
- **Lixeira e Pasta trancada do Google**: a Lixeira não é mais importada (a já extraída vai para `Clio/Descartadas/Lixeira do Google`) e a Pasta trancada vai para a pasta oculta `<biblioteca>/.privado`, que o CLIO nunca lê nem mostra. As duas mudanças podem ser desfeitas.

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
