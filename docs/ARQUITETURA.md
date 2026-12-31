# Arquitetura da CLIO

## Visão geral (0.1.0, 2026-11-13)

Satélite híbrido, no padrão do HERMES: backend Python faz o trabalho pesado e
uma página web servida pelo próprio backend faz a interface.

```
clio/
  main.py           ponto de entrada (uvicorn)
  registro.py       log no padrão do ecossistema (%LOCALAPPDATA%\Ecossistema\CLIO\Logs)
  api.py            rotas /api/* e a interface em /app/
  consulta.py       mídias de um evento em JSON, para a GAIA (processo à parte, só leitura)
  config.py         caminhos, porta e limiares de classificação
  categorias.py     catálogo único de grupos e categorias (backend + interface)
  banco.py          SQLite: tabela arquivos (1 linha por arquivo) e operacoes (desfazer)
  midia.py          leitura de foto/vídeo: EXIF, miniatura, dHash, nitidez, .json do Takeout
  olhos.py          olho fechado (MediaPipe Face Landmarker), cache por SHA na tabela olhos
  google_fotos.py   descartadas do Google (link do .json do Takeout) e a tarefa de mandar para a lixeira
  chrome_google.py  Chrome próprio da CLIO (login uma vez; trabalho em segundo plano pelo CDP)
  nuvem.py          capturas da Steam Cloud pela HESTIA: comparar com o HD, baixar, apagar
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
- **Cópia reduzida (0.26.0).** `chaves_de_copia` agrupa por proporção e orientação, não pela resolução exata: com resolução diferente vale dHash a até `COPIA_DHASH_REDUZIDA` (2) bits, na mesma resolução continua só o dHash igual (foto de rajada fica de fora), sempre com CLIP ≥ 0,995. Medido: o original da câmera e a cópia do WhatsApp dão dHash 0 ou 1 e CLIP 0,9965 a 0,9984. `resolver_copias` põe a maior resolução antes da origem. A matriz de Hamming (`_distancias_dhash`) é a mesma das rajadas.
- **Cópia reduzida confirmada pelos pixels (0.31.1).** Na biblioteca real, 42 pares da mesma foto em outra resolução estavam em Quase iguais: a proporção ia para baldes vizinhos (2322/4128 = 562 e 581/1032 = 563) e o CLIP da original com a reduzida dá de 0,96 a 0,995. Agora o balde é de 1% e cada um também compara com o vizinho; com resolução diferente, `chaves_de_copia(linhas, diferenca)` aceita, além do CLIP, a diferença média de pixels das miniaturas em cinza 48×48 suavizadas (`midia.assinatura_pixels`) até `COPIA_DIFERENCA_PIXELS` 1,6. Medido: a mesma foto dá 0,46 a 1,38; quadros diferentes da rajada, 1,8 ou mais (na mesma resolução, que esta regra nem testa); fotos diferentes em resolução diferente, 9,2 ou mais. Só 45 pares chegam ao teste de pixels (0,3 s).
- **Excluir leva as cópias de álbum (0.32.1).** O Takeout grava a mesma foto (mesmos bytes) em `Fotos de AAAA` e em cada álbum; `resolver_copias` esconde as de álbum atrás da oficial. O Excluir movia só a oficial, e a cópia de álbum seguinte virava a oficial e voltava a Quase iguais a cada rodada (a foto `20211114_003142.jpg` estava em três pastas e voltou duas vezes). Agora `revisao.ids_para_descartar(banco, raiz)` soma, nas decisões de quase iguais, todos os arquivos com o mesmo SHA (fora os SHAs mantidos em qualquer revisão), e `revisao.sobras` acha as cópias que já tinham ficado: SHA igual ao de um arquivo movido para `Clio/Descartadas` por um Excluir (sem a Lixeira do Google), lido com o cache de `google_fotos.sha_com_cache` e só para os nomes que existem na biblioteca. A reclassificação tira as sobras dos grupos; elas vão no próximo Excluir (decisão do usuário: as 182 da biblioteca, 158 MB). Primeira leitura 12 s (hash das descartadas), depois cache.
- **Jogos dentro de Prints (0.36.0).** Pedido do usuário: "Pq ainda tem diferença de Print e Jogos? Não é a msm coisa?". A categoria Jogos saiu; os prompts de jogo viraram `variantes` de Prints, cada conjunto com o seu vetor (a média de "tela de celular" com "jogo 3D" não pareceria com nenhum dos dois) e `ia._melhores` soma a probabilidade das variantes da mesma categoria. A assinatura dos prompts mudou, então a classificação salva é refeita. `PRAGMA user_version` 3 troca `jogos` por `prints` em `categoria`, `categoria_manual` e `categoria_ia`. A separação por jogo continua nas Coleções (`jogos.py`). Medido numa cópia do banco: Prints 59 + 2.342 = 2.401, as outras categorias iguais.
- **Categorias do usuário (0.34.0).** Tabela `categorias_usuario` (id `u_<nome sem acento>`, nome, grupo); `categorias.definir_do_usuario` as põe em `USUARIO` e no `POR_ID` (o mesmo dicionário que `api` e `ia` importam), na abertura e a cada `POST /api/categorias`. Sem prompts: o CLIP só usa `CATEGORIAS`, então a classificação e a assinatura dos prompts não mudam; a foto entra pela categoria manual, que `categoria_final` já põe na frente de tudo. Só nos grupos de foto (vídeos e limpeza são por regra). Prints e Jogos: o nome de print ("Screenshot", "Captura de Tela") vencia a IA, e 70 das 129 de Prints eram jogo; agora, com a IA dizendo jogo, vai para Jogos.
- **Mesma cena em poucos minutos (0.37.2).** Quarta regra de `agrupar_rajadas`: entre as `soltas` (não print), até `CENA_SEGUNDOS` (180) com CLIP ≥ `CENA_SIMILARIDADE_IA` (0,90); a rajada de 30 s segue com as regras dela. Medido antes: +176 fotos agrupáveis; depois de descontar as já mantidas, 16 grupos para revisar (8 voltam com foto nova). Prints ficam fora porque telas do mesmo jogo em minutos seguidos passam de 0,90.
- **Excluir sem reanalisar (0.37.1).** `POST /api/excluir` devolve os ids (com as cópias) e, ao fim do lote, roda `analise.reclassificar` (rápido, só banco) junto da limpeza da Steam Cloud; mover já apaga as linhas de `arquivos`. A web (`Clio.app.excluidas`) tira os itens na hora e só espera o lote fechar para mostrar o Desfazer. O `acompanharOrganizar` com reanálise fica para Organizar e Desfazer, que mudam o disco. Medido: 2 fotos somem em ~0,2 s; antes, 20 s de análise e 8 s de `/api/resultado`.
- **Álbuns: jogos, divisões e sugestões (0.37.0).** Pedido do usuário: trazer os álbuns do Google para dentro da CLIO, com Virtual Realms reunindo os jogos e divisões "com bom senso". (1) `colecoes.COLECAO_JOGOS` ("Virtual Realms", o mesmo nome em `colecoes.js`) e todo álbum em que 60%+ das fotos têm jogo ficam com `jogos=True`: somem da lista e as fotos aparecem no ladrilho dos jogos por jogo (sem jogo: "Sem jogo"). A regra "maioria é print" de `jogos.album_de_jogo` continua só para sugerir jogo; aqui ela pegaria o álbum Wallpaper. `jogos.APELIDOS` junta nomes do mesmo jogo ("Black Desert SA" da Steam = "Black Desert"). (2) `divisoes.py` (puro): `automatica` escolhe edição (álbum com ano no nome, encontros cortados por 7 dias sem foto), saída (até 20 saídas de 5+ fotos com 60%+ das fotos; saída = corte de 24 h; rótulo mês + cidade do GeoNames), ano (3+ anos) ou nenhuma (menos de 50 fotos ou um dia só); `dividir` dá o rótulo de cada foto. `colecao_ajustes.divisao` guarda a escolha do usuário (`PRAGMA user_version` 4). `calcular` devolve `divisao`, `divisao_auto` e `secoes` ({id: rótulo}); a web agrupa. (3) `sugestoes_fotos`: nota = média das 3 fotos da coleção mais parecidas (CLIP), mínimo 0,80, até 60; a decisão fica em `colecao_fotos` (incluir 1/0) no nome original, e as incluídas entram em `_calcular_original`. Medido no banco real: Shots 12 divisões e 46 sugestões; SSS 10 e 60; RDPA 3 edições; calcular ~1,9 s.
- **Viagens (0.35.0).** `viagens.detectar` (puro): fotos com GPS a mais de 50 km da casa (`calcular_casa`), cortadas em viagens quando passam 36 h sem foto longe, mínimo 2; entram as fotos sem GPS do primeiro ao último dia (fora tela, artes, documentos) e saem as com GPS perto de casa. Nome pela cidade mais frequente, mais a segunda com 30% ou mais, e o mês. `cidades.py`: GeoNames `cities1000` + `countryInfo`, baixados uma vez pela análise (`baixar_se_faltar`, mesmo truststore do CLIP) e guardados em `data/modelos/cidades.npz` (2,8 MB, ~172 mil cidades); a busca é haversine vetorizado contra todas (poucas fotos longe, então barato). Entram em `colecoes._calcular_original` como coleções com `viagem=True`: Renomear e Ocultar funcionam pelo nome gerado. Medido: só 20 das 363 fotos com GPS estão longe de casa, 3 viagens.
- **Mostrar na pasta (0.28.0).** `POST /api/mostrar/{id}` roda `explorer /select,"<caminho>"` (404 se o arquivo sumiu); a tela chama por `Clio.mostrarNaPasta`.
- **Girar (0.25.0).** `midia.girar_arquivo` grava o giro no arquivo: JPEG muda só a tag Orientation do EXIF (piexif, sem recomprimir; foto sem EXIF ganha um), PNG/WebP/BMP giram os pixels sem perda; HEIC e vídeo recusam. `Analise.girar` refaz a análise só daquele arquivo (SHA, miniatura, dHash, CLIP) mantendo data, lugar e câmera, que podiam vir do .json do Takeout. A tela muda a URL da imagem (`?v=`) para fugir do cache.
- **Cópias recomprimidas (0.22.0).** `classificacao.chaves_de_copia`: arquivos com bytes diferentes e a mesma imagem (mesma resolução, dHash igual, CLIP ≥ `COPIA_SIMILARIDADE_IA` 0,995) ganham a mesma chave, o menor SHA do conjunto; `resolver_copias` agrupa por ela (na mesma origem vence o arquivo maior). A tabela `copias` (SHA → grupo) fica mesmo depois do descarte, porque o Limpar Google consulta a cópia que já saiu da biblioteca; a view `arquivos_copia` expõe `grupo_copia` (o grupo ou o próprio SHA) para a revisão de duplicatas. Decisões antigas por SHA passam para o grupo novo (`Analise._juntar_decisoes`, comum às duplicatas e às rajadas).
- **Rajadas que se repetem (0.21.0).** Rajadas com uma foto praticamente igual (dHash a até 4 bits, `RAJADA_DHASH_COPIA`) viram um grupo só, mesmo dias depois: é a mesma rajada reenviada pelo WhatsApp. Fica a chave do grupo mais antigo; as decisões já salvas são somadas quando todas as partes estavam decididas, senão o grupo volta para a revisão (`Analise._juntar_decisoes`). Comparação de todos os pares por matriz (0,1 s com 1.600 fotos em rajada).
- **Rajadas.** Fotos em sequência (até 30 s) parecidas por dHash ou por
  embedding do CLIP formam um grupo; a mais nítida fica na categoria dela e as
  outras vão para "Quase iguais".
- **Agrupamento e exposição (0.30.0).** `agrupar_rajadas` passou a uma união única (union-find, grupo = foto mais antiga) com três regras: (1) cada foto contra todas as da janela de 30 s, não só a anterior (A, X, B com X diferente juntava só depois do descarte de X); o dHash só vale com CLIP ≥ `RAJADA_CLIP_MINIMO` 0,84 (medido: abaixo disso, pares que o dHash aprovava eram cenas escuras diferentes de jogo); (2) a mesma cena em qualquer data, CLIP ≥ `PARECIDA_SIMILARIDADE_IA` 0,95, só entre fotos que não são print (nem pelo nome, nem pela IA, nem da pasta Steam: telas diferentes do mesmo jogo passam de 0,95), em blocos de 2.000 linhas; (3) `_juntar_copias` como antes. Exposição: `midia.luz_perdida` (fração de pixels < 20 ou > 245) da miniatura, só das fotos em grupo, com cache por SHA na tabela `exposicao`; `classificacao.mal_expostas` é relativa ao grupo (mais de `EXPOSICAO_TOLERANCIA` 0,15 acima da melhor), porque noite e fogueira são escuras de propósito. Ordem da sugestão: olhos abertos, bem exposta, mais nítida. Biblioteca real: 255 grupos, 118 para revisar (341 fotos, 18 mal expostas); reclassificar 2,2 s na primeira vez, 1,6 s depois.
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

- **pywebview (WebView2) em vez de aba do navegador.** Pedido do usuário: "prefiro q seja uma janela". O servidor roda numa thread e a janela no processo principal; fechar a janela encerra o processo inteiro (0.35.1): o evento `closed` chama `_encerrar`, que dá 2 s ao uvicorn e faz `os._exit(0)`. Esperar as threads terminarem deixou o processo vivo com a janela oculta, e a bandeja da GAIA, vendo o PID, não religava. A janela abre na hora com uma tela de "Abrindo" e troca para a página quando o uvicorn fica pronto (Doherty). Dados da WebView (localStorage) em `data/janela/`.
- **Instância única (2026-12-06).** Mutex nomeado do Windows (`Local\Nordware.Clio`, criado no início de `main` pelo componente `instancia_unica`): se já existe, o segundo início só traz a janela existente para a frente (espera até 60 s por ela, caso a primeira ainda esteja abrindo) e sai. Antes a checagem era um GET em `/api/saude` com 0,5 s; com o servidor ocupado (análise, Google Fotos) ou ainda subindo, ela falhava, o segundo servidor não conseguia a porta e a segunda janela abria apontando para o primeiro (visto no log de 2026-12-06: erro 10048 e duas linhas "Janela fechada"). O Windows solta o mutex quando o processo morre, então não sobra trava. O `--vigiar` só consulta o mutex, sem reservar, e espera o servidor responder antes de pedir a análise.
- **Escolher pasta** usa `create_file_dialog` da janela; o tkinter em subprocesso fica só para `--navegador`.
- **Ícone.** `clio/web/icone.ico`, se existir, vira o ícone da janela e da barra de tarefas (WM_SETICON); o processo tem AppUserModelID próprio para não agrupar com outros Python. O emblema da CLIO ainda vai ser criado.
- **Sem console.** O `pythonw.exe` do venv do uv é um atalho que abre o `python.exe` base: quem inicia a CLIO deve usar CREATE_NO_WINDOW (console invisível herdado), nunca DETACHED_PROCESS, que fazia o filho abrir um terminal.

## Biblioteca, Takeout e vigia (0.3.0, 2026-11-13)

- **Por que Takeout.** Desde 2025-03-31 a Library API do Google Fotos só lê o que o próprio app enviou; a biblioteca inteira só sai pelo Takeout. Fotos novas do celular chegam por sincronização direta (Syncthing) para `<biblioteca>/Celular`.
- **`preferencias.py`**: `data/config.json` com `biblioteca` (última pasta escolhida) e `pasta_takeout` (padrão: a Downloads do Windows).
- **`takeout.py`**: extrai só `Takeout/Google Fotos|Google Photos/...` para `<biblioteca>/Google Fotos/...`, por arquivo temporário `.parcial` (pulado pela varredura), com a data do ZIP no arquivo para a análise incremental. Arquivo igual (mesmo tamanho) é pulado; diferente ganha " (2)". Cada ZIP vira uma linha em `importacoes` (nome + tamanho) e não é lido de novo.
- **Fase "importando"** antes da varredura, só quando a pasta analisada é a biblioteca.
- **`--vigiar`** para o agendador da GAIA: com a CLIO aberta usa `POST /api/vigiar` e acompanha `/api/estado`; fechado, roda a análise no próprio processo. Resumo `{novos, importados, total}` em JSON na saída padrão.

## Revisão e estrutura do Takeout (0.4.0, 2026-11-13)

- **`biblioteca.py`**: origem de cada arquivo (`ano` = "Fotos de AAAA", `album`, `celular`, `outro`) e as pastas especiais. Lixeira e Pasta trancada já extraídas saem de `Google Fotos/` num lote de `operacoes` (Desfazer); na importação, a Lixeira é pulada e a Pasta trancada vai direto para `.privado` (atributo oculto do Windows, que só esconde no Explorer).
- **`Analise.resolver_copias`**: entre arquivos de mesmo SHA-256, a "oficial" é a mantida na revisão; senão ano > álbum > outro > celular (o Google traz o .json). Cópias em pasta de álbum viram categoria oculta `copia_album` (fora de `/api/resultado` e do Organizar) e o álbum vai para a tabela `albuns` na oficial; as demais são duplicatas.
- **`revisao.py` + tabela `revisoes`**: decisão por grupo (`duplicatas` por SHA, `quase_iguais` por `grupo_rajada`) com `manter`/`descartar`. A reclassificação respeita as decisões (a mantida deixa de ser duplicata/quase igual). Decidir consulta só o grupo (instantâneo) e a tela avança antes da resposta; "aceitar sugestões" grava tudo numa transação (de >10 s para 0,5 s com 194 grupos).
- **`Organizador.descartar`**: move para `Clio/Descartadas/<subpasta de origem>` pelo mesmo `_transferir_lote` do Organizar (o .json do Takeout vai junto; Desfazer volta). Depois de aplicadas, as decisões ficam `aplicada = 1`. Na tela a ação se chama **Excluir** (0.22.1), para não se confundir com Desfazer; a pasta continua `Descartadas`. `Organizador.resumo_desfazer` diz o que o Desfazer volta (tipo, data, fotos sem os JSON) para a confirmação, e `POST /api/desfazer` recebe o lote mostrado, recusando se o último lote mudou.
- **`/api/previa/{id}`**: foto em até 1600 px para comparar, com cache em `data/previas/<sha>.jpg`; a tela pré-carrega o próximo grupo.

## Pessoas e coleções (0.5.0, 2026-11-13)

- **Pessoas**: `ler_json_takeout` lê o campo `people` (só nomes dados pelo usuário no Google). A varredura já lê todos os .json; `Analise._gravar_pessoas` refaz a tabela `pessoas` a cada análise. `/api/resultado` devolve `pessoas` por item agrupando por SHA (a cópia do celular herda as marcações) e o filtro é todo no navegador (`Clio.visiveis`), instantâneo.
- **`colecoes.py`**: coleções calculadas na hora a partir de `albuns` (nome sem o ano no fim; "recorrente" se o álbum tinha ano), de `colecao_dias` (dias confirmados) e do lugar. Lugar: ≥5 fotos com GPS e 80% num raio de 1 km da mediana, a mais de 5 km de casa (`calcular_casa`): perto de casa, álbuns de tema (jogos, pet) puxavam a casa inteira. Na biblioteca real: "Virtual Realms" e "Doggie Days" cresciam centenas de fotos antes da trava.
- **Sugestões pela turma**: turma = pessoas com ≥3 fotos na coleção; dia candidato = 3+ da turma no mesmo dia (não a soma de dias seguidos: alguém que aparece todo dia encadearia semanas); dias candidatos com até 1 dia de intervalo viram um evento. Na biblioteca real o RDPA (só o álbum de 2025, 3 a 6/out) sugeriu 27 a 29/mai/2023 com 146 fotos e 7 da turma.
- **Cache**: middleware põe `Cache-Control: no-cache` em `/app/*`; antes o WebView/Chrome reaproveitava o JS antigo depois de uma atualização.

## Aniversários (0.6.0, 2026-11-13)

- **`aniversarios.py`**: nota de "bolo" por foto a partir dos embeddings já salvos (softmax entre a média dos prompts de aniversário e 8 cenas de contraste, escala 100, limiar 0,5); `Clip.vetor_texto` passou a ser público para isso. Dias com bolo são agrupados (até 1 dia de intervalo) antes da regra: evento com 2+ fotos de bolo ou 5+ fotos.
- **Sugestão**: nota = fração das fotos de bolo em que a pessoa aparece + presença no dia + 2 × (festas da pessoa na mesma época de outros anos) × especificidade (essas festas / todas as festas da pessoa) + 5 se já confirmada perto dessa data. O dono (mais marcado no álbum "Eu", senão o mais marcado) perde 0,5. Na biblioteca real, sem especificidade o dono era sugerido em quase todas.
- **Aprendizado**: dias de outros anos a ±10 dias de um aniversário confirmado, com a pessoa em 3+ fotos, viram eventos "data".
- **Tabela `aniversarios`** (chave = primeiro dia, dias, pessoa, status). `/api/aniversarios` carrega a IA se preciso (primeira chamada ~8 s; a tela mostra "Procurando..." no ladrilho) e devolve também o dono.

## Renomear e ocultar coleções (0.7.0, 2026-11-13)

- **Tabela `colecao_ajustes`** (original, nome, oculta). `colecoes._calcular_original` faz todo o cálculo pelo nome original do álbum; `calcular` só aplica os ajustes na saída (troca o nome, tira as ocultas, junta nomes iguais e lista os `originais` de cada uma). `colecao_dias` continua no nome original, então renomear não perde as confirmações; `sugestoes` e `decidir_dias` recebem o nome mostrado e voltam para o original.
- **Tela otimista**: `POST /api/colecoes-ajustar`, depois troca o nome nos itens já carregados e redesenha com `/api/colecoes` (~0,2 s); `/api/resultado` (~2 s) recarrega solto e confere.

## Agenda pessoal (0.8.0, 2026-11-13)

- **Origem**: a GAIA (que já tem o OAuth do Google Agenda) grava `data/agenda.json` com título, início e fim (dia) dos eventos do calendário `primary` da conta pessoal, de 2010 até o ano que vem, um ano por chamada (a API devolve até 250 por página). Roda na vigia diária e ao ligar a CLIO se a cópia tiver mais de 20 h. Feriados, Duolingo e lançamentos da Steam ficam de fora por estarem em outros calendários.
- **`agenda.py`**: lê o arquivo; `casar_nome` tenta nome exato, primeiro nome (não vale para parentesco: tio, tia, vô...) e prefixo de 3+ letras, sempre exigindo um único candidato; `nome_da_colecao` tira emoji, versão e ano ("RDPA 5.0" → "RDPA").
- **Aniversários**: bônus da agenda = (10 se a pessoa está nas fotos, senão 3) − 2 × distância em dias (até 3); o dono só leva a penalidade de "está em toda festa" quando a agenda não diz que a data é dele. Eventos "agenda": pessoa em 3+ fotos a até 3 dias da data. `agenda` no evento lista todos os aniversariantes da agenda naquela época (festas conjuntas).
- **`colecoes.sugestoes_agenda`**: eventos (menos aniversários) com 5+ fotos nos dias; some se 80% das fotos já estão na coleção de destino (estar em "Eu" não conta) ou se os dias já foram decididos. Confirmar usa `colecao_dias`, então uma coleção pode existir só de dias, sem álbum.

## Jogos e Steam (0.10.0, 2026-11-13)

- **`steam.py`**: acha a Steam pelo registro (`HKCU\Software\Valve\Steam\SteamPath`) e os prints em `userdata/*/760/remote/<appid>/screenshots` (sem `thumbnails`). Nome e marca adulta pela HESTIA (`GET /jogo/<appid>`, fonte única da loja da Steam desde a 0.50.0; cópia em `data/steam_jogos.json`; sem a HESTIA, `appmanifest` local ou o appid, e a próxima importação pergunta de novo). Adulto, calculado na HESTIA = descritor 3 ou 4 (idade 18 sozinha é violência: Cyberpunk, Resident Evil; o descritor 1 aparece até em Persona 3). `privado_manual` vence a loja. Importa na fase "importando" da análise da biblioteca, copiando com `copy2` (mantém a data) e pulando arquivo igual.
- **`jogos.py`**: jogo por arquivo = decisão do usuário (`jogo_arquivos`, NULL = não é jogo) > pasta `Steam/<Jogo>`. Sugestões: álbum com 5+ fotos e 60%+ prints; print sem jogo com cosseno ≥ 0,86 ao vizinho rotulado mais próximo (3+ por jogo). `/api/resultado` devolve `jogo` por item; a tela agrupa no navegador. Jogo à mão (0.40.0): o seletor Jogo… de Prints (rodapé e foto ampliada) grava por `/api/jogos/decidir` e muda `item.jogo` na hora; a lista de jogos sai dos `item.jogo` já carregados. Em 0.44.0: `revisao.salvarJogo` é a única gravação (Prints, arrastar e as páginas de jogo de Virtual Realms); arrastar usa o DnD do HTML com os ids em `text/plain`; as sugestões de Outros prints vêm de `/api/jogos/sugestoes` (uma vez por abertura da categoria), sem o álbum `COLECAO_JOGOS`; `jogos.pastas_do_jogo` desfaz o apelido para o Tornar privado.

## Data pelo nome (0.10.1)

- Sem EXIF nem .json do Takeout, `midia.data_do_nome` vem antes da data de modificação (que pode ser a do download): `AAAAMMDDhhmmss`, `AAAAMMDD-hhmmss`/`_`, ou `AAAA-MM-DD` (meio-dia). Anos fora de 1990 até o ano que vem são ignorados. A importação da Steam também acerta a data de modificação das cópias pelo nome.

## Enviar para a Steam (0.11.0, 2026-11-13)

- **`steam_envio.py`**: não há API; a Steam aceita prints de fora pela pasta `userdata/<conta>/760/remote/<appid>/screenshots` + registro em `760/screenshots.vdf` (é como os prints importados já estavam na Steam do usuário). Leitor/escritor de KeyValues próprio: ler e regravar o registro real dá o mesmo arquivo, byte a byte.
- Só com a Steam fechada (ela regrava o registro ao sair); `fechar_steam` usa `steam.exe -shutdown`. Backup do registro em `data/backups/` antes de cada envio. Entrada nova: `type` 1, `imported` 1, `Permissions` = o valor mais comum do usuário, `hscreenshot` inválido (a Steam atribui) e sem `publishedfileid` (ainda não enviado). JPG copiado sem reprocessar; o resto vira JPG 95; miniatura de 200 px de largura. Tabela `steam_envios` (SHA + appid) evita mandar de novo.
- Conta: a pasta `760` com o `screenshots.vdf` mais recente. Jogo: `appid_de` aceita appid, link da loja ou da comunidade; `buscar_jogos` usa a busca da loja (que nem sempre acha o nome, por isso o link).

## Olho fechado e foto grande (0.12.0, 2026-11-14)

- `olhos.py` usa o MediaPipe Face Landmarker (`data/modelos/face_landmarker.task`, ~3,7 MB, baixado na primeira vez com truststore) e as notas `eyeBlinkLeft/Right`. Fechado = nota >= 0,55 no olho mais fechado; só contam rostos com 6% da largura e 50 px (abaixo disso, e com óculos escuros, a nota dá falso positivo).
- Calculado sob demanda por `/api/olhos?ids=` (até 40 por chamada), no grupo aberto e já no próximo; o resultado fica na tabela `olhos` por SHA, então cópias da mesma foto não repetem a análise. O detector não é seguro entre threads: chamadas passam por um lock.
- A interface só troca a sugestão se o grupo ainda não foi decidido e o usuário não mexeu nele; critério (menos olhos fechados, mais nitidez). Nunca descarta sozinho.
- Comparação em palco: foto em foco por `/api/previa` e fita de miniaturas; o foco é independente da marcação (Espaço marca a foto em foco).

## Duplicatas com a Steam (0.12.1, 2026-11-14)

- `biblioteca.origem` reconhece `Steam/<Jogo>/` (tipo "steam"), que tem a maior prioridade em `resolver_copias`: o usuário guarda prints na Steam e quer tirá-los do Google.
- `steam.importar(..., banco=)` registra em `steam_copias` cada arquivo de origem já copiado. Sem esse registro, descartar a cópia na CLIO fazia a análise seguinte copiar de novo (a importação só olhava se o destino existia).

## Nuvem da Steam pela HESTIA (0.13.0, 2026-11-14)

- Divisão combinada com o usuário: a HESTIA (`URL_HESTIA`, porta 8770) é a única que fala com a conta da Steam; ela lista (`GET /capturas/nuvem?pagina=N`, 50 por página), entrega a URL do original e apaga (`POST /capturas/nuvem/apagar`, até 50). A CLIO compara, baixa e confirma. Contrato em Project-HESTIA, `docs/ARQUITETURA.md`.
- Casamento por nome original (`AAAAMMDDhhmmss_N.jpg`) + tamanho em `Steam/`, `.privado/Steam/` e `Clio/Descartadas/Steam/` (medido: 147 de 147 batem). Situações: `hd`, `descartada`, `nuvem` e `ignorada` (já copiada antes e sumida do HD: não baixa nem apaga). A origem `nuvem:<appid>/<nome>` entra em `steam_copias` ao baixar.
- Baixa em 4 conexões para `<pasta do jogo>/<nome>.parte`, confere os bytes e renomeia; a data vem do nome. A pasta e a regra de adulto são as mesmas da importação da Steam.
- Apagar recebe os appids marcados na confirmação e reconfere cada cópia (existe, mesmo tamanho, `Image.verify`) antes de mandar à HESTIA; o que não passa volta como falha e fica na nuvem.
- Ler não espera a análise (só olha o HD); baixar espera, e no fim dispara a análise para as capturas entrarem na biblioteca. Página que falha (HESTIA reiniciando) tem 3 novas tentativas (3, 10 e 25 s); sem login não repete.
- O botão só aparece se a porta da HESTIA abre (teste de 0,5 s); sem ela, a CLIO segue igual.
- 0.27.0: o Excluir da revisão (`/api/revisao-aplicar`) passa a `Nuvem.apagar_excluidas` os destinos do lote em `Clio/Descartadas/Steam/`; ela lê a nuvem de novo e apaga só as capturas cuja cópia é um desses arquivos (mesma conferência do apagar manual). Sem a HESTIA, só registra no log. `revisao.resumo` conta os prints (`steam`) para a confirmação.
- 0.14.0: `ids_dos_jogos(..., so_descartadas)` limita a limpeza às capturas cuja cópia está em `Clio/Descartadas` (curadoria: a melhor fica na Steam). `POST /api/nuvem/comparar` refaz só a comparação com o HD (a tela chama ao abrir), e a última leitura fica em `data/nuvem_steam.json`.

## Origem a manter nas duplicatas (0.15.0, 2026-11-14)

- `revisao.manter_da_origem(grupo, origem)`: a cópia da origem escolhida (rótulo de `_rotulo_origem`: "Steam", "Google Fotos", "Celular"...; a de menor id se houver mais de uma); sem cópia dela, a sugestão. `aceitar_sugestoes(..., origem)` usa essa regra na mesma transação única.
- A tela calcula a mesma regra para a prévia (`manterNaLista`), sem gravar nada até o botão.

## Apagar no Google Fotos (0.16.0 e 0.17.0, 2026-11-14)

- A API oficial não apaga (e desde 31/03/2025 nem lê a biblioteca). A 0.16.0 fazia pela extensão do Chrome; a 0.17.0 trocou pelo Chrome próprio da CLIO (`chrome_google.py`), a pedido do usuário ("feito totalmente pelo projeto"). Perfil em `data/chrome_google`. Login: janela comum, sem porta de depuração (o Google recusa login em navegador controlado); o usuário fecha a janela e `Limpeza._entrar` confere. Trabalho: o mesmo perfil com `--headless=new`, `--remote-debugging-port` (porta livre) e user agent sem "Headless"; `Runtime.evaluate` injeta `google_lixeira.js` na página e chama `window.__clio.conferir/lixeira/naLixeira`. RPCs do Google Photos Toolkit (xob0t, MIT): `fDcn4b` (nome e dedup key pelo media key), `XwAOJf` `[null, 1, dedupKeys, 3]` (lixeira, lotes de 100) e `VrseUb` (confere a data de lixeira, chave `225032867`). Abrir o Chrome e carregar a página leva de 10 a 30 s.
- Conferência: o item que foi para a lixeira some das consultas (`fDcn4b` e `VrseUb` devolvem envelope vazio, "não encontrado"); isso conta como feito, e a data de lixeira (`225032867`) vale só se o item ainda aparecer (0.17.2).
- Segurança: só apaga o que o usuário marcou e confirmou na CLIO e que está em `Clio/Descartadas/Google Fotos`; recusa a foto se o nome no Google não bater com o `title` do `.json`; não apaga sem login conferido. Nunca esvazia a lixeira. O resultado é gravado a cada lote.
- `google_fotos.py`: media key pelo campo `url` do `.json` do Takeout (que o `organizar` move junto com a foto); cópia que fica pelo SHA-256 (cache em `google_hash`, as descartadas não estão em `arquivos`); cópia de álbum do Google não conta (é o mesmo item). A lista sem a situação fica em memória enquanto as pastas não mudam. Situações em `google_lixeira`.
- `idx_arquivos_sha`: a busca por SHA varria a tabela (com os embeddings): 0,17 s por consulta.

## Log de uso (0.17.2, 2026-11-14)

- O middleware HTTP registra toda ação (POST) e toda consulta lenta (mais de 2 s) ou com erro, com o tempo; `POST /api/log` recebe da tela os erros de JavaScript (`error`, `unhandledrejection`) e os avisos mostrados (`Clio.aviso`). Tudo no log da CLIO, para acompanhar o uso sem o usuário precisar descrever.
- 0.18.0: o log saiu do repositório para `%LOCALAPPDATA%\Ecossistema\CLIO\Logs\AAAA-MM-DD.log` (30 dias), padrão do ecossistema definido no CLAUDE.md global. `registro.py` é o modelo copiado pelos outros projetos (sem pacote compartilhado, para não acoplar os repositórios).

## Parecidas mantidas (0.29.0, 2026-11-23)

- Problema: a decisão de uma rajada só vale enquanto não foi aplicada (`revisoes.aplicada = 0`). Depois do Aplicar, um grupo em que o usuário manteve duas ou mais voltava a ter "a mais nítida" e as outras caíam de novo em Quase iguais.
- Tabela `parecidas_mantidas` (por SHA-256, sobrevive a mover arquivos e ao Aplicar). `Analise._marcar_parecidas` sincroniza com as decisões pendentes: 2+ mantidas etiqueta as mantidas; o resto do grupo (ou o grupo refeito com uma só) perde a etiqueta.
- Na reclassificação, grupo sem decisão pendente com 2+ etiquetadas fica com todas as etiquetadas como melhores: sem foto nova, ninguém cai em Quase iguais e o grupo some da revisão; com foto nova, ela cai e o grupo volta com as etiquetadas como sugestão (mesmo se a nova for mais nítida, para o usuário vê-la).
- Na criação da tabela, uma carga única etiqueta as mantidas das decisões já aplicadas com 2+ (biblioteca real: 158 grupos, 356 fotos; Quase iguais pendentes de 240 para 109).

- 0.29.1: a 0.29.0 etiquetava só na reclassificação, mas o Excluir aplica a decisão antes dela, e a etiqueta nunca era gravada; além disso, o descarte tira a foto do meio de uma sequência e dois grupos já revisados viram um só, que voltava. Agora `revisao._gravar` etiqueta junto com a decisão (mantidas entram, descartadas saem; `banco.etiquetar_parecidas`), qualquer quantidade de mantidas conta, e grupo sem decisão pendente com todas as fotos etiquetadas some. Carga única (`PRAGMA user_version` 1) refaz as etiquetas com todas as revisões de quase iguais, na ordem de decisão (biblioteca real: 625 fotos; pendentes de 4 para 1, uma foto nunca revisada). Log da reclassificação: grupos escondidos e cada grupo que volta, com as fotos novas.

## Categorias calibradas (0.31.0, 2026-11-23)

- Calibração com a biblioteca real (folhas de miniaturas por categoria e por mudança, testando prompts sobre os vetores salvos, sem reabrir fotos). Achados: Prints era quase só captura de jogo; Dia a dia tinha ~300 capturas de jogo e artes com confiança < 0,30; Memes era arte de anime e desenho a lápis.
- Decisões do usuário: categoria **Jogos** separada de Prints; **Memes** renomeada para **Artes** (id `artes`; `PRAGMA user_version` 2 migra `categoria`, `categoria_manual` e `categoria_ia`).
- Jogos: prompts de jogo (sem "personagem 3D", que puxava arte de anime 2D) e tudo da pasta Steam (`categoria_final(..., steam=True)`, depois de quase iguais). Artes ganhou prompts de ilustração de anime, fan art e desenho a lápis.
- `CATEGORIAS_TELA` (prints, jogos): foto com câmera que a IA põe em tela é reavaliada sem essas categorias em `Clip.classificar`; se a segunda opção é de pessoa (selfie no escuro), fica nela; senão segue tela e `categoria_final` a manda para Dia a dia (foto de monitor). Só 730 de 3.856 fotos têm câmera no EXIF (o Takeout perde), então a regra é rede de segurança.
- `LIMIAR_CONFIANCA_IA` 0,30 para 0,25: as fotos entre os dois eram retratos e festas reais. Descartado: prompts de documento de identidade (puxavam cartas de jogo de tabuleiro e fotos de monitor; só 2 identidades na biblioteca).
- Prompts mudaram, classificação refeita: `Analise._refazer_ia_se_mudou` compara `Clip.assinatura()` (hash dos prompts) com a tabela `estado` e reclassifica todos os vetores salvos (5.713 fotos em segundos).
- Resultado: Jogos 2.270, Prints 1.839 para 146, Dia a dia 535 para 198, Grupos 497 para 404 (cenas de jogo).

## Desempenho (0.45.0, 2026-12-06)

Medido nos logs (média de 3 dias) e numa cópia do banco:
- **`google_fotos._mapa_copias`**: a view `arquivos_copia` com `grupo_copia` calculado não usa índice e varria a biblioteca a cada foto (~1 s). Agora: `{sha: grupo}` de `copias` e `{grupo: caminhos}` de `arquivos`, uma vez por listagem. Cada consulta lenta segurava o `banco.lock`, e o resto da CLIO (até CSS e JS) esperava de 6 a 10 s.
- **`Analise.reclassificar_depois`**: `/api/categoria` grava com `executemany` e reclassifica numa thread própria (pedidos seguidos viram um só, depois do último). `/api/estado` diz `reclassificando`; a web espera ele cair e só aplica o `/api/resultado` se nenhuma correção mais nova veio depois (`versaoCorrecao`). Com a análise rodando, não agenda: ela reclassifica no fim.
- **`biblioteca.partes_na_biblioteca`**: mesmo resultado do `relative_to(...).parts`, comparando texto (o do pathlib custava ~0,5 ms por arquivo). Usado em `origem`, `do_whatsapp` e `steam.jogo_da_pasta`.
- **`reclassificar`**: grava só as linhas cuja categoria ou rajada mudou, num `executemany`; em `revisao.sobras`, o `stat` do cache de SHA substitui o `exists()`.
- Quase iguais (37 s de média nos logs) eram chamadas de 14 e 15/11, de versões antigas; hoje `revisao.grupos` leva menos de 0,3 s.

## Neste dia, Melhores e cache do Google (0.46.0, 2026-12-06)

- **Neste dia** é calculado só na web (`Clio.colecoes.nesteDia`), dos itens já carregados: mesmo dia e mês, ano anterior, grupo pessoas, momentos ou lugares. Sem rota nova.
- **`colecoes.melhores_fotos`** (`POST /api/melhores`): nota = percentil da nitidez, -0,5 com olhos fechados, +0,15 com rostos de olhos abertos, -0,3 com mais da metade da luz perdida; fica de fora o que está em duplicatas, quase iguais, borradas e cópia de álbum. Escolha gulosa com 2 min entre as fotos, completando sem espaçamento se faltar. A web guarda o resultado por coleção e só filtra a grade.
- **Tabela `google_info`** (caminho, tamanho, mtime, media key, título): `google_fotos._base` lê o `.json` de cada descartada só quando o arquivo mudou. A varredura usa `os.scandir` e os caches (`google_hash`, `google_info`) entram de uma vez em dicionários.

## Lado do Google Fotos (0.47.0, 2026-12-06)

- **Busca por hash**: a chamada interna `swbisb` da página do Google Fotos recebe SHA-1 em base64 (com `=`) e devolve o item da biblioteca (media key em `[1][0]`, dedup key em `[1][3]`). Conferido em 2026-12-06 com fotos do Takeout, inclusive uma editada (o Google guarda o hash do original). 80 hashes por chamada responderam em 0,6 s. Resultado em `google_remoto` (por SHA-256; `media_key` NULL = não está lá; só essas são buscadas de novo).
- **`google_albuns.py`**: `candidatos` monta `{álbum: fotos}` das coleções (`colecoes.calcular`) e dos jogos (`jogos.calcular`), e a lista do celular e do WhatsApp (grupos pessoas, momentos e lugares). `Lado.planejar` confere, lê os álbuns (`Z5xsfc`) e os itens de cada um (`snAcKc`, comparados pelo dedup key) e guarda o plano; `Lado.executar` envia, cria o que falta (`OXvT9d`) e põe as fotos (`E1Cajb`, 200 por vez). Nomes casados por `normal` (sem acento, caixa e pontuação: o Takeout troca `:` e `/` por `_` e `-`).
- **Envio**: sem chamada interna de upload conhecida. `Sessao.enviar_arquivos` abre o menu "Criar e adicionar fotos", clica com mouse de verdade (CDP `Input.dispatchMouseEvent`; o `click()` do JS não abre o seletor) em "Importar fotos do seu computador", intercepta o seletor (`Page.setInterceptFileChooserDialog` e o evento `Page.fileChooserOpened`, guardado em `_cdp` porque chega no meio de outra resposta) e entrega os arquivos (`DOM.setFileInputFiles`). Levas de 20, conferidas pelo hash a cada 5 s.
- Tudo roda na tarefa única do Chrome da CLIO (`Limpeza`, fases `planejando` e `sincronizando`), com o `passo` na tela.

## Abrir sem recarregar (0.48.0, 2026-12-06)

Toda abertura chamava `/api/vigiar`, que zerava os cards e refazia a análise com a barra na tela: de 60 a 502 s nos logs, quase sempre sem foto nova. Medido numa cópia do banco: listar a pasta levava 2 s, ler os ~7 mil `.json` do Takeout 157 s, `_pendentes` 5 s, `reclassificar` 6 s e `colecoes.calcular` 3 s.
- **Tabela `takeout_json`** (caminho, tamanho, mtime, título, info): `varrer(raiz, banco)` relê um `.json` só quando o tamanho ou a data mudaram e apaga do cache os que sumiram. Devolve também quantos releu.
- **Sem mudança, sem reclassificar**: `_executar` só roda `_gravar_pessoas` e `reclassificar` se houve importação, arquivo removido, pendente, `.json` relido, IA refeita ou se a assinatura `versão|pasta` (chave `classificado` em `estado`) é outra. As correções manuais já reclassificam na hora, então o banco está certo. O resumo ganha `removidos` e `mudou`.
- **`Analise.retomar`**: ao subir, a biblioteca que já tem linhas no banco vale como `pronta`, e a tela mostra a última distribuição na hora. A web confere por trás (`conferirEmSegundoPlano`, com "Conferindo..." no topo) e só chama `recarregarItens` se `mudou`. Pasta que não é a biblioteca não dispara a conferência.
- **Cache do `/api/resultado`**, pela chave (pasta, `conexao.total_changes`, dia, mtime da agenda da GAIA): qualquer gravação no banco passa pela conexão única e muda o contador.
- Com a conferência rodando, as rotas de `_raiz_pronta` (Coleções, revisão) continuam respondendo 409 "Aguarde a análise terminar", agora por segundos. A 0.49.0 liberou as de leitura (ver abaixo).

## Arestas da abertura (0.49.0, 2026-12-07)

- **`_raiz_legivel` e `_raiz_pronta`**: as rotas que só leem (aniversários, sugestões da agenda, de jogos e de coleção, revisão e resumo da revisão) usam `_raiz_legivel`, que só recusa com a fase `classificando`. Até ali o banco tem a última distribuição inteira. As que gravam (decidir, reclassificar, aplicar, Google) continuam em `_raiz_pronta` e esperam o fim da análise.
- **Trava no cache do `/api/resultado`** (`lock_resultado`): o aquecimento da subida e o primeiro pedido da tela montavam a mesma lista ao mesmo tempo. Agora o segundo espera e usa a do primeiro.
- **Login do Google lembrado**: `Limpeza.planejar` não abre o Chrome quando a última conferência da conta (`self.conta`) viu sem login; devolve o erro "Entre no Google" na hora. Entrar pela CLIO confere a conta de novo. `SemLogin` em `_proteger` é aviso de uma linha, sem traceback.
- **Componentes** (`Project-GAIA/docs/COMPONENTES.md`): `clio/registro.py` é o `log` v1 e `clio/instancia_unica.py` o `instancia-unica` v1, cópias marcadas na primeira linha que não se editam aqui. O nome do mutex segue `Local\Nordware.Clio`.
- Medido na cópia dos dados: com o HD já lido, a conferência sem mudança leva de 4 a 7 s, e os aniversários respondem em 0,9 s no meio dela. Com o HD parado (meia-noite), a conferência leva cerca de 1 min, por trás.

## Números na tela (0.51.1, 2026-12-26)

A API devolve o número cru e a página o escreve com `Clio.formatarNumero(valor, casas)` (`clio/web/js/util.js`): ponto a cada 3 casas e vírgula no decimal. Nenhum outro arquivo usa `toFixed`; o `tests/test_numeros.py` confere.

## Tudo cabe na largura (0.51.2, 2026-12-26)

Da largura de 375 px à janela maximizada, nenhuma tela rola para o lado. O `body` quebra palavra comprida (`overflow-wrap: anywhere`), fileira de botões e de fotos usa `flex-wrap`, e nome com reticências leva o texto inteiro no `title`. Abaixo de 720 px, o cabeçalho das janelas põe título e Fechar na primeira linha e o resto na de baixo.

## Consulta de evento pela GAIA (0.52.0)

- **Processo à parte, sem rota.** O servidor da CLIO só existe com a janela aberta, e o pedido vem do celular, quase sempre com ela fechada. `python -m clio.consulta '{"evento", "inicio", "fim"}'` responde em JSON em poucos segundos nos dois casos.
- **Só leitura.** `Banco.so_leitura` abre o SQLite com `mode=ro`, sem criar tabela nem migrar. O erro sai só com o tipo, porque o texto dele poderia trazer nome ou caminho.
- A busca vai das coleções (com os nomes que você deu) para a agenda exportada. Dois ou mais que servem voltam em `candidatos`, e quem pergunta é a GAIA. Só com o período, ficam de fora prints, artes, documentos, outros e as categorias criadas por você.
- `iguais` traz o tamanho e o SHA de todas as cópias da foto, para a GAIA reconhecer a mesma mídia no WhatsApp.

## Pendências

Ver `docs/TODO.md`.

## Segurança (0.52.1)

Escutar em `127.0.0.1` não basta: uma página qualquer aberta no navegador do PC também alcança a porta. O componente `guarda-local` (`clio/guarda_local.py`, fonte na GAIA) confere cada pedido antes da rota: `Host` tem de ser `127.0.0.1`, `localhost` ou `[::1]`; `Origin`, quando vem, tem de ser a própria página; e `Sec-Fetch-Site` de outra origem é recusado. Programa local não manda esses dois últimos e passa. Resposta da recusa: 403 com JSON. Em `takeout.py`, `_dentro` resolve cada caminho do ZIP e o compara com o destino antes de extrair. Na tela, texto que vem de arquivo passa por `Clio.esc` quando entra em `innerHTML`.
