/* Navegador de coleções: Coleções → Coleção → Ano → fotos, com o filtro de
   pessoa valendo em todos os níveis. "Aniversários" é a primeira coleção:
   Aniversários → Ano → Aniversariante → fotos, com os aniversários sugeridos
   para confirmar em cada ano. Coleção de evento que se repete (RDPA)
   mostra os eventos sugeridos pela turma para confirmar. Clicar numa foto
   abre a visualização ampliada (← → navegam, Esc fecha). */
Clio.colecoes = {
  caminho: [],        // [] | [coleção] | [coleção, ano] | ["Aniversários", ano, pessoa]
  info: {},
  ANIV: 'Aniversários',
  NESTE: 'Neste dia',
  melhores: null,     // {chave do caminho: [ids]} quando "Melhores" está ligado
  // Coleção dos jogos (pedido do usuário, 2026-12-01): o álbum Virtual Realms
  // e os álbuns de jogo (BDO, B&S) ficam nela, separados por jogo. Mesmo nome
  // de `colecoes.COLECAO_JOGOS`.
  JOGOS: 'Virtual Realms',
  SEM_JOGO: 'Sem jogo',
  DIVISOES: { auto: 'Automática', ano: 'Por ano', saida: 'Por saída', edicao: 'Por edição', nenhuma: 'Sem divisão' },
  sugJogos: null,     // sugestões de /api/jogos/sugestoes
  aniv: null,         // {eventos, dono} de /api/aniversarios
  ampliada: null,     // {lista, indice} enquanto a foto ampliada está aberta

  ano: (item) => (item.data_foto ? new Date(item.data_foto * 1000).getFullYear() : null),

  /* {coleção: [itens]} a partir dos itens visíveis (filtro de pessoa aplicado). */
  agrupar() {
    const grupos = {};
    for (const item of Clio.visiveis()) for (const c of item.colecoes || []) (grupos[c] ||= []).push(item);
    return grupos;
  },

  async carregarInfo() {
    try {
      const [dados, agenda] = await Promise.all([Clio.api('/api/colecoes'), Clio.api('/api/agenda/sugestoes')]);
      this.info = dados.colecoes;
      this.ocultas = dados.ocultas || [];
      this.daAgenda = agenda.eventos || [];
    } catch { this.info = {}; this.ocultas = []; this.daAgenda = []; }
  },

  /* Eventos da agenda com fotos naquelas datas: coleção nova ou já existente. */
  /* Viagens com o nome do destino (pedido do usuário, 2026-11-28), da mais
     nova para a mais antiga. Abrem como qualquer coleção (Renomear, Ocultar). */
  secaoViagens(grupos, nomes) {
    if (!nomes.length) return '';
    const inicio = (n) => Math.min(...grupos[n].map((i) => i.data_foto || Infinity));
    nomes.sort((a, b) => inicio(b) - inicio(a));
    return `<h3 class="col-sub">Viagens
        <span class="info" title="# Viagens\nDias seguidos com fotos a mais de 50 km de casa, pelo GPS. As fotos sem GPS desses dias entram junto.">ⓘ</span></h3>
      <div class="col-grade">${nomes.map((n) => this.ladrilho(n, grupos[n], `${Clio.formatarNumero(grupos[n].length)} fotos`, 'colecao')).join('')}</div>`;
  },

  secaoAgenda() {
    if (!(this.daAgenda || []).length) return '';
    const datas = (dias) => (dias.length > 1 ? `${this.dataCurta(dias[0])} a ${this.dataCurta(dias[dias.length - 1])}` : this.dataCurta(dias[0]))
      + ` de ${dias[0].slice(0, 4)}`;
    return `<h3 class="col-sub">Da agenda
        <span class="info" title="# Eventos da agenda\nEventos da sua agenda com fotos naquelas datas. Criar põe os dias inteiros numa coleção; se já existe uma com o nome, as fotos entram nela.">ⓘ</span></h3>
      ${this.daAgenda.map((e, n) => `
      <div class="col-evento agenda-evento" data-n="${n}">
        <div class="col-evento-topo">
          <strong>${Clio.esc(e.titulo)}</strong>
          <small>${datas(e.dias)} · ${Clio.formatarNumero(e.fotos)} fotos</small>
          <span class="espaco"></span>
          <button class="bt" data-incluir="0">Ignorar</button>
          <button class="bt principal" data-incluir="1">${e.existente ? `Pôr em ${e.colecao}` : 'Criar coleção'}</button>
        </div>
        <div class="col-evento-fotos">${e.amostra.map((id) => `<img src="/api/miniatura/${id}" loading="lazy" alt="">`).join('')}</div>
      </div>`).join('')}`;
  },

  ligarAgenda(modal) {
    modal.querySelectorAll('.agenda-evento').forEach((bloco) => {
      const evento = this.daAgenda[Number(bloco.dataset.n)];
      bloco.querySelectorAll('[data-incluir]').forEach((b) => b.addEventListener('click', async () => {
        const incluir = b.dataset.incluir === '1';
        bloco.classList.add('decidido');
        try {
          await Clio.api(`/api/colecoes/${encodeURIComponent(evento.colecao)}/dias`, { method: 'POST', body: { dias: evento.dias, incluir } });
          if (!incluir) { this.daAgenda = this.daAgenda.filter((x) => x !== evento); bloco.remove(); return; }
          await Clio.app.recarregarItens();   // as fotos ganham a coleção nova
          await this.carregarInfo();
          if (this.aberta()) this.ir([evento.colecao]);
          Clio.aviso(evento.existente ? `Fotos em ${evento.colecao}` : `Coleção "${evento.colecao}" criada`, 'ok');
        } catch (erro) {
          bloco.classList.remove('decidido');
          Clio.aviso(erro.message, 'erro');
        }
      }));
    });
  },

  async abrir(caminho = []) {
    if (Clio.demo || !Clio.itens.length) { Clio.aviso('Escolha a biblioteca primeiro'); return; }
    await this.carregarInfo();
    this.aniv = null;
    this.sugJogos = null;
    this.melhores = null;
    this.caminho = caminho;
    this.desenhar();
    this.carregarAniversarios();
    this.carregarJogos();
  },

  async carregarAniversarios() {
    try { this.aniv = await Clio.api('/api/aniversarios'); } catch { this.aniv = { eventos: [] }; }
    if (this.aberta() && (!this.caminho.length || this.caminho[0] === this.ANIV)) this.desenhar();
  },

  diaLocal: (item) => {
    const d = new Date(item.data_foto * 1000);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  },

  /* Fotos de um evento (dias inteiros), com o filtro de pessoa. */
  fotosDoEvento(evento) {
    const dias = new Set(evento.dias);
    return Clio.visiveis().filter((i) => i.data_foto && dias.has(this.diaLocal(i)));
  },

  dataCurta: (dia) => new Date(`${dia}T12:00:00`).toLocaleDateString('pt-BR', { day: 'numeric', month: 'short' }),

  ir(caminho) { this.caminho = caminho; this.desenhar(); },

  /* A janela aberta é a de Coleções? (uma resposta que chega tarde, como a
     dos aniversários, não pode redesenhar por cima de outra janela). */
  aberta() { return Clio.modal.aberto() && !!document.querySelector('#modal .col-migalhas'); },

  /* Neste dia (pedido do usuário, 2026-12-06): fotos de anos anteriores no
     dia de hoje, só de Pessoas, Momentos e Lugares (prints, documentos e
     limpeza ficam fora). */
  nesteDia() {
    const hoje = new Date();
    const grupos = new Set(['pessoas', 'momentos', 'lugares']);
    return Clio.visiveis().filter((i) => {
      if (!i.data_foto || i.tipo !== 'foto') return false;
      const d = new Date(i.data_foto * 1000);
      const cat = Clio.categoria(i.categoria);
      return d.getDate() === hoje.getDate() && d.getMonth() === hoje.getMonth()
        && d.getFullYear() < hoje.getFullYear() && cat && grupos.has(cat.grupo);
    }).sort((a, b) => a.data_foto - b.data_foto);
  },

  /* [[ano, itens]], do ano mais recente para o mais antigo. */
  nesteDiaPorAno() {
    const anos = {};
    for (const item of this.nesteDia()) (anos[this.ano(item)] ||= []).push(item);
    return Object.entries(anos).sort((a, b) => b[0] - a[0]);
  },

  ladrilhoNesteDia() {
    const itens = this.nesteDia();
    if (!itens.length) return '';
    const anos = this.nesteDiaPorAno().length;
    return this.ladrilho(this.NESTE, itens, `${Clio.formatarNumero(itens.length)} fotos · ${anos} ${anos > 1 ? 'anos' : 'ano'}`, 'colecao');
  },

  corpoNesteDia(ano) {
    const porAno = this.nesteDiaPorAno();
    if (ano) return this.grade((porAno.find(([a]) => a === ano) || [null, []])[1]);
    if (!porAno.length) return '<p class="col-vazio">Nenhuma foto deste dia em anos anteriores.</p>';
    const atual = new Date().getFullYear();
    return `<div class="col-grade">${porAno.map(([a, itens]) => this.ladrilho(a, itens,
      `há ${atual - a} ${atual - a > 1 ? 'anos' : 'ano'} · ${Clio.formatarNumero(itens.length)} fotos`, 'ano')).join('')}</div>`;
  },

  /* Melhores (pedido do usuário, 2026-12-06): em grades grandes, mostra só
     as 20 melhores fotos, espalhadas pelo evento. */
  MELHORES_A_PARTIR: 40,
  chaveMelhores() { return this.caminho.join('\u0001'); },

  async alternarMelhores(itens) {
    const chave = this.chaveMelhores();
    if (this.melhores && this.melhores[chave]) { delete this.melhores[chave]; this.desenhar(); return; }
    try {
      const { ids } = await Clio.api('/api/melhores', { method: 'POST', body: { ids: itens.map((i) => i.id) } });
      this.melhores = { ...(this.melhores || {}), [chave]: ids };
      this.desenhar();
    } catch (erro) { Clio.aviso(erro.message, 'erro'); }
  },

  capa(itens) {
    const comFoto = itens.filter((i) => i.miniatura && i.tipo === 'foto');
    const item = comFoto[comFoto.length - 1] || itens[itens.length - 1];
    return item && item.miniatura ? `<img src="/api/miniatura/${item.id}" loading="lazy" alt="">` : '<div class="falso"></div>';
  },

  faixaAnos(itens) {
    const anos = itens.map(this.ano).filter(Boolean);
    if (!anos.length) return '';
    const [min, max] = [Math.min(...anos), Math.max(...anos)];
    return min === max ? `${min}` : `${min}–${max}`;
  },

  migalhas() {
    const partes = [`<a data-nivel="0">Coleções</a>`];
    this.caminho.forEach((parte, n) => partes.push(n === this.caminho.length - 1
      ? `<span>${parte}</span>` : `<a data-nivel="${n + 1}">${parte}</a>`));
    const pessoa = Clio.filtro.pessoa ? `<span class="col-pessoa">· ${Clio.esc(Clio.filtro.pessoa)}</span>` : '';
    return partes.join('<i>›</i>') + pessoa;
  },

  async desenhar() {
    this.gradeCompleta = null;   // grade() preenche quando a página tem fotos
    const grupos = this.agrupar();
    let corpo = '';
    const [colecao, ano] = this.caminho;
    if (colecao === this.NESTE) {
      corpo = this.corpoNesteDia(ano);
    } else if (colecao === this.ANIV) {
      corpo = this.corpoAniversarios();
    } else if (colecao === this.JOGOS) {
      corpo = this.corpoJogos();
    } else if (!colecao) {
      const viagem = (n) => (this.info[n] || {}).viagem;
      const deJogo = (n) => (this.info[n] || {}).jogos;
      const nomes = Object.keys(grupos).filter((n) => !viagem(n) && !deJogo(n)).sort((a, b) => grupos[b].length - grupos[a].length);
      corpo = `<div class="col-grade">${this.ladrilhoNesteDia()}${this.ladrilhoAniversarios()}${this.ladrilhoJogos()}${nomes.map((n) => this.ladrilho(n, grupos[n],
        `${Clio.formatarNumero(grupos[n].length)} fotos · ${this.faixaAnos(grupos[n])}`, 'colecao')).join('')}</div>`;
      corpo += this.secaoViagens(grupos, Object.keys(grupos).filter(viagem));
      corpo += this.secaoAgenda();
      if ((this.ocultas || []).length) {
        corpo += `<details class="col-ocultas"><summary>Ocultas (${Clio.formatarNumero(this.ocultas.length)})</summary>
          ${this.ocultas.map((c, n) => `<div class="col-oculta"><span>${Clio.esc(c.nome)}</span><small>${Clio.formatarNumero(c.fotos)} fotos</small>
            <button class="bt" data-mostrar="${n}">Mostrar</button></div>`).join('')}</details>`;
      }
    } else if (!ano) {
      const itens = grupos[colecao] || [];
      const secoes = this.secoes(colecao, itens);
      if (secoes) {
        corpo = `<div class="col-grade">${secoes.map(([nome, lista]) => this.ladrilho(nome, lista,
          `${Clio.formatarNumero(lista.length)} fotos`, 'ano')).join('')}</div>`;
      } else {
        corpo = this.grade(itens);
      }
      if ((this.info[colecao] || {}).recorrente) corpo += '<div id="col-sugestoes"></div>';
      corpo += '<div id="col-fotos-sugeridas"></div>';
    } else {
      corpo = this.grade(((this.secoes(colecao, grupos[colecao] || []) || []).find(([nome]) => nome === ano) || [null, []])[1]);
    }
    const lugar = colecao && (this.info[colecao] || {}).pelo_lugar
      ? `<span class="info" title="# Pelo lugar\nEsta coleção reúne também as fotos tiradas no mesmo lugar (${this.info[colecao].pelo_lugar} além do álbum).">ⓘ</span>` : '';
    // Renomear e Ocultar só na página de uma coleção comum (Aniversários é fixa).
    const ajustavel = colecao && !ano && colecao !== this.ANIV && colecao !== this.JOGOS && this.info[colecao];
    const info = ajustavel ? this.info[colecao] : null;
    const modal = Clio.modal.abrir(`
      <div class="modal-topo">
        <h2 class="col-migalhas">${this.migalhas()} ${lugar}</h2>
        ${this.jogoParaEnviar() ? `<div class="col-acoes">
          <button class="bt pequeno" id="col-enviar-steam" title="Enviar para a Steam\nPõe estes prints num jogo da Steam. O envio final é feito pela própria Steam.">Enviar para a Steam</button></div>` : ''}
        ${this.jogoDaSteam() ? `<div class="col-acoes">
          <button class="bt pequeno perigo" id="col-privado" title="Privado\nOs prints deste jogo vão para a pasta oculta e somem da CLIO.">Privado</button></div>` : ''}
        ${colecao === this.JOGOS && !ano ? `<div class="col-acoes">
          <button class="bt pequeno" id="col-nuvem" hidden title="Nuvem da Steam\nBaixa as capturas que faltam e limpa a nuvem.">Nuvem da Steam</button></div>` : ''}
        ${ajustavel ? `<div class="col-acoes">
          ${info.viagem ? '' : `<select class="col-divisao" id="col-divisao" title="Divisão\nComo separar as fotos desta coleção.">
            ${Object.entries(this.DIVISOES).filter(([v]) => v !== 'edicao' || info.recorrente).map(([v, rotulo]) => `<option value="${v}"
              ${(v === 'auto' && info.divisao === info.divisao_auto) || (v !== 'auto' && v === info.divisao && info.divisao !== info.divisao_auto) ? 'selected' : ''}>${v === 'auto' ? `${rotulo} (${this.DIVISOES[info.divisao_auto].toLowerCase()})` : rotulo}</option>`).join('')}
          </select>`}
          <button class="bt pequeno" id="col-renomear">Renomear</button>
          <button class="bt pequeno" id="col-ocultar" title="Ocultar\nSome da lista. Dá para mostrar de novo em Ocultas.">Ocultar</button></div>` : ''}
        ${!colecao ? `<div class="col-acoes">
          <button class="bt pequeno" id="col-google" title="Google Fotos\nColeções e jogos viram álbuns lá. As fotos que faltam vão junto.">Google Fotos</button></div>` : ''}
        ${(this.gradeCompleta || []).length >= this.MELHORES_A_PARTIR && corpo.includes('class="grade"') ? `<div class="col-acoes">
          <button class="bt pequeno ${this.melhores && this.melhores[this.chaveMelhores()] ? 'ativo' : ''}" id="col-melhores"
            title="Melhores\nSó as 20 melhores: nítidas, sem olho fechado nem luz ruim, espalhadas pelo evento.">Melhores</button></div>` : ''}
        <button class="fechar" data-fechar title="Fechar\nAtalho: Esc.">×</button>
      </div>
      <div class="modal-corpo">${corpo}</div>`, 'grande');
    if (Clio.$('col-melhores')) {
      const todas = this.gradeCompleta;
      Clio.$('col-melhores').addEventListener('click', () => this.alternarMelhores(todas));
    }
    modal.querySelectorAll('[data-nivel]').forEach((a) => a.addEventListener('click', () =>
      this.ir(this.caminho.slice(0, Number(a.dataset.nivel)))));
    modal.querySelectorAll('.col-ladrilho').forEach((l) => l.addEventListener('click', () =>
      this.ir([...this.caminho, l.dataset.chave])));
    modal.querySelectorAll('.grade .miniatura').forEach((m) => m.addEventListener('click', () =>
      this.ampliar(this.listaAtual, Number(m.dataset.n), this.acoesDoJogo())));
    if (colecao && colecao !== this.ANIV && !ano && (this.info[colecao] || {}).recorrente) this.sugestoes(colecao);
    if (ajustavel) this.fotosSugeridas(colecao);
    if (colecao === this.ANIV) this.ligarConfirmacoes(modal);
    if (colecao === this.JOGOS) this.ligarJogos(modal);
    if (colecao === this.JOGOS && !ano) Clio.nuvemSteam.mostrarBotao(Clio.$('col-nuvem'));
    if (this.jogoDaSteam()) Clio.$('col-privado').addEventListener('click', () => this.tornarPrivado(ano));
    if (this.jogoParaEnviar()) Clio.$('col-enviar-steam').addEventListener('click', () => Clio.envioSteam.abrir(ano, this.porJogo()[ano] || []));
    if (!colecao) this.ligarAgenda(modal);
    if (!colecao) Clio.$('col-google').addEventListener('click', () => Clio.googleLado.abrir());
    if (ajustavel) {
      if (Clio.$('col-divisao')) Clio.$('col-divisao').addEventListener('change', (e) =>
        this.ajustar(this.info[colecao].originais, { divisao: e.target.value }, [colecao]));
      Clio.$('col-renomear').addEventListener('click', () => this.renomear(colecao));
      Clio.$('col-ocultar').addEventListener('click', () => this.ocultar(colecao));
    }
    modal.querySelectorAll('[data-mostrar]').forEach((b) => b.addEventListener('click', () =>
      this.ajustar([this.ocultas[Number(b.dataset.mostrar)].original], { oculta: false }, [])));
  },

  // --- renomear e ocultar -------------------------------------------------
  /* Doherty: renomear e ocultar mudam a tela na hora (troca o nome nos itens
     já carregados, `trocar`); a lista completa do servidor (~2 s) vem depois. */
  async ajustar(originais, mudanca, irPara, trocar = null) {
    try {
      await Clio.api('/api/colecoes-ajustar', { method: 'POST', body: { originais, ...mudanca } });
    } catch (erro) {
      Clio.aviso(erro.message, 'erro');
      return false;
    }
    if (trocar) trocar();
    await this.carregarInfo();   // rápida (~0,2 s): nomes e ocultas
    if (this.aberta()) this.ir(irPara);
    Clio.app.recarregarItens().then(() => {
      if (this.aberta() && !this.ampliada) this.desenhar();   // confere com a lista completa
    });
    return true;
  },

  /* Troca (ou tira, com `novo` nulo) o nome de uma coleção nos itens carregados. */
  trocarNome(ids, antigo, novo) {
    for (const item of Clio.itens) {
      if (!ids.has(item.id)) continue;
      item.colecoes = (item.colecoes || []).filter((c) => c !== antigo);
      if (novo && !item.colecoes.includes(novo)) item.colecoes.push(novo);
    }
  },

  idsDa(colecao) {
    return new Set(Clio.itens.filter((i) => (i.colecoes || []).includes(colecao)).map((i) => i.id));
  },

  renomear(colecao) {
    const titulo = document.querySelector('.col-migalhas');
    const originais = this.info[colecao].originais;
    titulo.innerHTML = `<a data-nivel="0">Coleções</a><i>›</i>
      <input class="col-nome" value="${Clio.esc(colecao)}" title="Renomear\n- Enter: salva\n- Esc: cancela\n- Vazio: volta ao nome do álbum">`;
    titulo.querySelector('[data-nivel]').addEventListener('click', () => this.ir([]));
    const campo = titulo.querySelector('.col-nome');
    campo.focus();
    campo.select();
    campo.addEventListener('keydown', async (e) => {
      e.stopPropagation();   // Esc aqui cancela a edição, não fecha o navegador
      if (e.key === 'Escape') this.desenhar();
      if (e.key !== 'Enter') return;
      const novo = campo.value.trim();
      const nomeFinal = novo || originais[0];
      if (nomeFinal === colecao) { this.desenhar(); return; }
      const ids = this.idsDa(colecao);
      if (await this.ajustar(originais, { nome: novo }, [nomeFinal], () => this.trocarNome(ids, colecao, nomeFinal))) {
        Clio.aviso('Coleção renomeada', 'ok');
      }
    });
  },

  async ocultar(colecao) {
    const originais = this.info[colecao].originais;
    const ids = this.idsDa(colecao);
    if (await this.ajustar(originais, { oculta: true }, [], () => this.trocarNome(ids, colecao, null))) {
      Clio.aviso(`"${colecao}" oculta`, 'ok', {
        rotulo: 'Desfazer',
        executar: () => this.ajustar(originais, { oculta: false }, [colecao], () => this.trocarNome(ids, null, colecao)),
      });
    }
  },

  // --- aniversários -------------------------------------------------------
  eventosVisiveis() {
    const pessoa = Clio.filtro.pessoa;
    return ((this.aniv || {}).eventos || []).filter((e) => e.status !== 'nao_e'
      && (!pessoa || e.pessoa === pessoa || this.fotosDoEvento(e).length));
  },

  // --- jogos -------------------------------------------------------------
  porJogo() {
    const grupos = {};
    const deJogo = (c) => (this.info[c] || {}).jogos;
    for (const item of Clio.visiveis()) {
      if (item.jogo) (grupos[item.jogo] ||= []).push(item);
      else if ((item.colecoes || []).some(deJogo)) (grupos[this.SEM_JOGO] ||= []).push(item);
    }
    return grupos;
  },

  /* Divisões da coleção ([[nome, itens]], da mais nova para a mais antiga,
     "Avulsas" e "Sem data" no fim), ou null quando ela não se divide. */
  secoes(colecao, itens) {
    const mapa = (this.info[colecao] || {}).secoes || {};
    const grupos = {};
    for (const item of itens) {
      const nome = mapa[item.id];
      if (nome) (grupos[nome] ||= []).push(item);
    }
    const nomes = Object.keys(grupos);
    if (nomes.length < 2) return null;
    const fim = (n) => ['Avulsas', 'Sem data'].includes(n);
    const inicio = (n) => Math.max(...grupos[n].map((i) => i.data_foto || 0));
    nomes.sort((a, b) => (fim(a) - fim(b)) || inicio(b) - inicio(a));
    return nomes.map((n) => [n, grupos[n]]);
  },

  grade(itens) {
    this.gradeCompleta = itens;
    const escolhidas = this.melhores && this.melhores[this.chaveMelhores()];
    if (escolhidas) {
      const ids = new Set(escolhidas);
      itens = itens.filter((i) => ids.has(i.id));
    }
    this.listaAtual = itens;
    return `<div class="grade">${itens.map((i, n) => `
      <div class="miniatura" data-n="${n}" title="${Clio.esc(i.nome)}">${i.miniatura ? `<img src="/api/miniatura/${i.id}" loading="lazy" alt="">` : '<div class="falso"></div>'}</div>`).join('')}</div>`;
  },

  /* Fotos da biblioteca parecidas com as da coleção (pedido do usuário,
     2026-12-01). Marca as que são e Adicionar põe essas; as que ficaram sem
     marca não voltam a aparecer. */
  async fotosSugeridas(colecao) {
    let fotos = [];
    try { fotos = (await Clio.api(`/api/colecoes/${encodeURIComponent(colecao)}/fotos-sugeridas`)).fotos; } catch { return; }
    const alvo = Clio.$('col-fotos-sugeridas');
    if (!alvo || !fotos.length || this.caminho[0] !== colecao || this.caminho[1]) return;
    const marcadas = new Set();
    alvo.innerHTML = `
      <h3 class="col-sub">Sugestões <small>${Clio.formatarNumero(fotos.length)}</small>
        <span class="info" title="# Fotos parecidas\nParecidas com as de ${colecao}. Marque as que são e clique em Adicionar; as sem marca não voltam a aparecer.">ⓘ</span>
        <span class="espaco"></span>
        <button class="bt pequeno" id="sug-decidir">Nenhuma é</button></h3>
      <div class="grade sugeridas">${fotos.map((f) => `
        <div class="miniatura" data-id="${f.id}"><img src="/api/miniatura/${f.id}" loading="lazy" alt=""></div>`).join('')}</div>`;
    const botao = Clio.$('sug-decidir');
    alvo.querySelectorAll('.miniatura').forEach((m) => {
      m.addEventListener('click', () => {
        const id = Number(m.dataset.id);
        if (marcadas.has(id)) marcadas.delete(id); else marcadas.add(id);
        m.classList.toggle('marcada', marcadas.has(id));
        botao.textContent = marcadas.size ? `Adicionar ${Clio.formatarNumero(marcadas.size)}` : 'Nenhuma é';
        botao.classList.toggle('principal', marcadas.size > 0);
      });
      m.addEventListener('dblclick', () => {
        const lista = Clio.itens.filter((i) => fotos.some((f) => f.id === i.id));
        this.ampliar(lista, lista.findIndex((i) => i.id === Number(m.dataset.id)));
      });
    });
    botao.addEventListener('click', async () => {
      const incluir = [...marcadas];
      const recusar = fotos.map((f) => f.id).filter((id) => !marcadas.has(id));
      alvo.classList.add('decidido');
      try {
        await Clio.api(`/api/colecoes/${encodeURIComponent(colecao)}/fotos`, { method: 'POST', body: { incluir, recusar } });
        if (incluir.length) {
          for (const item of Clio.itens) if (marcadas.has(item.id)) item.colecoes = [...(item.colecoes || []), colecao];
          Clio.aviso(`${Clio.formatarNumero(incluir.length)} foto(s) em ${colecao}`, 'ok');
          await this.carregarInfo();   // as divisões contam as fotos novas
        }
        this.desenhar();
      } catch (erro) {
        alvo.classList.remove('decidido');
        Clio.aviso(erro.message, 'erro');
      }
    });
  },

  async carregarJogos() {
    try { this.sugJogos = (await Clio.api('/api/jogos/sugestoes')).sugestoes; } catch { this.sugJogos = []; }
    if (this.aberta() && this.caminho[0] === this.JOGOS && !this.caminho[1]) this.desenhar();
  },

  ladrilhoJogos() {
    const grupos = this.porJogo();
    const todos = Object.values(grupos).flat();
    const pendentes = (this.sugJogos || []).length;
    if (!todos.length && !pendentes) return '';
    return `<div class="col-ladrilho jogos" data-chave="${this.JOGOS}">
      <div class="col-capa">${this.capa(todos)}</div>
      <div class="col-texto"><strong>${this.JOGOS}</strong><small>${Object.keys(grupos).filter((n) => n !== this.SEM_JOGO).length} jogos · ${Clio.formatarNumero(todos.length)} fotos${pendentes ? ` · ${Clio.formatarNumero(pendentes)} para confirmar` : ''}</small></div></div>`;
  },

  corpoJogos() {
    const [, jogo] = this.caminho;
    const grupos = this.porJogo();
    if (jogo) {
      const itens = (grupos[jogo] || []).sort((a, b) => (a.data_foto || 0) - (b.data_foto || 0));
      this.listaAtual = itens;
      return `<div class="grade">${itens.map((i, n) => `
        <div class="miniatura" data-n="${n}" title="${Clio.esc(i.nome)}">${i.miniatura ? `<img src="/api/miniatura/${i.id}" loading="lazy" alt="">` : '<div class="falso"></div>'}</div>`).join('')}</div>`;
    }
    if (this.sugJogos === null) this.carregarJogos();
    const nomes = Object.keys(grupos).sort((a, b) => (a === this.SEM_JOGO) - (b === this.SEM_JOGO) || grupos[b].length - grupos[a].length);
    let html = nomes.length ? `<div class="col-grade">${nomes.map((n) => this.ladrilho(n, grupos[n],
      `${Clio.formatarNumero(grupos[n].length)} fotos · ${this.faixaAnos(grupos[n])}`, 'jogo')).join('')}</div>` : '';
    const sugestoes = this.sugJogos || [];
    if (sugestoes.length) {
      html += `<h3 class="col-sub">Para confirmar
          <span class="info" title="# Sugestões de jogo\nÁlbuns do Google feitos de prints e prints parecidos com os de um jogo já conhecido. Edite o nome se precisar.">ⓘ</span></h3>
        <datalist id="lista-jogos">${nomes.map((n) => `<option value="${Clio.esc(n)}">`).join('')}</datalist>
        ${sugestoes.map((s, n) => `
        <div class="col-evento jogo-sugestao" data-n="${n}">
          <div class="col-evento-topo">
            <input class="aniv-nome jogo-nome" list="lista-jogos" value="${Clio.esc(s.jogo)}">
            <small>${Clio.formatarNumero(s.fotos)} ${s.fonte === 'album' ? 'fotos do álbum' : 'prints parecidos'}</small>
            <span class="espaco"></span>
            <button class="bt" data-jogo="nao">Não é jogo</button>
            <button class="bt principal" data-jogo="sim">Confirmar</button>
          </div>
          <div class="col-evento-fotos">${s.amostra.map((id) => `<img src="/api/miniatura/${id}" loading="lazy" alt="">`).join('')}</div>
        </div>`).join('')}`;
    }
    return html || '<p class="col-vazio">Nenhum print de jogo ainda.</p>';
  },

  /* Na página de um jogo da Steam (prints em Steam\<Jogo>), o nome dele. */
  jogoDaSteam() {
    const [colecao, jogo] = this.caminho;
    if (colecao !== this.JOGOS || !jogo) return null;
    return (this.porJogo()[jogo] || []).some((i) => /[\\/]Steam[\\/]/.test(i.caminho || '')) ? jogo : null;
  },

  /* Na página de um jogo de Virtual Realms (Sem jogo também), a foto
     ampliada tem o Jogo… (pedido do usuário, 2026-12-05). */
  acoesDoJogo() {
    const [colecao, jogo] = this.caminho;
    if (colecao !== this.JOGOS || !jogo || Clio.demo) return null;
    return {
      jogos: () => Clio.revisao.opcoesJogo(),
      jogo: (item, nome) => {
        Clio.revisao.salvarJogo([item.id], nome);
        this.desenhar();
        return (nome || this.SEM_JOGO) === jogo;
      },
    };
  },

  /* Na página de um jogo que NÃO veio da Steam (ex.: B&S do Google), o nome. */
  jogoParaEnviar() {
    const [colecao, jogo] = this.caminho;
    return colecao === this.JOGOS && jogo && jogo !== this.SEM_JOGO && !this.jogoDaSteam() ? jogo : null;
  },

  async tornarPrivado(jogo) {
    const ids = new Set((this.porJogo()[jogo] || []).map((i) => i.id));
    try {
      const { movidos } = await Clio.api(`/api/jogos/${encodeURIComponent(jogo)}/privado`, { method: 'POST' });
      Clio.itens = Clio.itens.filter((i) => !ids.has(i.id));   // somem na hora; a análise confirma depois
      this.ir([this.JOGOS]);
      Clio.aviso(`${movidos} prints de ${jogo} na pasta privada`, 'ok');
    } catch (erro) {
      Clio.aviso(erro.message, 'erro');
    }
  },

  ligarJogos(modal) {
    modal.querySelectorAll('.jogo-sugestao').forEach((bloco) => {
      const sugestao = this.sugJogos[Number(bloco.dataset.n)];
      bloco.querySelectorAll('[data-jogo]').forEach((b) => b.addEventListener('click', async () => {
        const jogo = b.dataset.jogo === 'sim' ? bloco.querySelector('.jogo-nome').value.trim() : null;
        if (b.dataset.jogo === 'sim' && !jogo) { Clio.aviso('Diga o nome do jogo'); return; }
        bloco.classList.add('decidido');
        try {
          await Clio.api('/api/jogos/decidir', { method: 'POST', body: { ids: sugestao.ids, jogo } });
          const ids = new Set(sugestao.ids);
          for (const item of Clio.itens) if (ids.has(item.id)) item.jogo = jogo;   // tela na hora
          this.sugJogos = this.sugJogos.filter((s) => s !== sugestao);
          this.desenhar();
          this.carregarJogos();   // confirmar um jogo pode gerar sugestões de parecidos
        } catch (erro) {
          bloco.classList.remove('decidido');
          Clio.aviso(erro.message, 'erro');
        }
      }));
    });
  },

  ladrilhoAniversarios() {
    if (!this.aniv) return `<div class="col-ladrilho aniv carregando"><div class="col-capa"><div class="falso"></div></div>
      <div class="col-texto"><strong>${this.ANIV}</strong><small>Procurando...</small></div></div>`;
    const eventos = this.eventosVisiveis();
    if (!eventos.length) return '';
    const confirmados = eventos.filter((e) => e.status === 'confirmado').length;
    const pendentes = eventos.length - confirmados;
    const capa = eventos.find((e) => e.amostra.length);
    return `<div class="col-ladrilho aniv" data-chave="${this.ANIV}">
      <div class="col-capa">${capa ? `<img src="/api/miniatura/${capa.amostra[0]}" loading="lazy" alt="">` : '<div class="falso"></div>'}</div>
      <div class="col-texto"><strong>${this.ANIV}</strong><small>${Clio.formatarNumero(confirmados)} confirmados${pendentes ? ` · ${Clio.formatarNumero(pendentes)} para confirmar` : ''}</small></div></div>`;
  },

  corpoAniversarios() {
    const [, ano, pessoa] = this.caminho;
    const eventos = this.eventosVisiveis();
    if (!this.aniv) return '<p class="col-vazio">Procurando aniversários...</p>';
    if (!ano) {
      const porAno = {};
      for (const e of eventos) (porAno[e.ano] ||= []).push(e);
      return `<div class="col-grade">${Object.keys(porAno).sort().reverse().map((a) => {
        const lista = porAno[a];
        const conf = lista.filter((e) => e.status === 'confirmado').length;
        const capa = lista.find((e) => e.amostra.length);
        return `<div class="col-ladrilho ano" data-chave="${a}">
          <div class="col-capa">${capa ? `<img src="/api/miniatura/${capa.amostra[0]}" loading="lazy" alt="">` : '<div class="falso"></div>'}</div>
          <div class="col-texto"><strong>${a}</strong><small>${Clio.formatarNumero(conf)} confirmados${lista.length - conf ? ` · ${Clio.formatarNumero(lista.length - conf)} para confirmar` : ''}</small></div></div>`;
      }).join('')}</div>`;
    }
    const doAno = eventos.filter((e) => String(e.ano) === String(ano));
    if (pessoa) {
      const itens = doAno.filter((e) => e.status === 'confirmado' && e.pessoa === pessoa).flatMap((e) => this.fotosDoEvento(e));
      this.listaAtual = itens;
      return `<div class="grade">${itens.map((i, n) => `
        <div class="miniatura" data-n="${n}" title="${Clio.esc(i.nome)}">${i.miniatura ? `<img src="/api/miniatura/${i.id}" loading="lazy" alt="">` : '<div class="falso"></div>'}</div>`).join('')}</div>`;
    }
    const confirmados = doAno.filter((e) => e.status === 'confirmado');
    const pendentes = doAno.filter((e) => e.status !== 'confirmado');
    let html = confirmados.length ? `<div class="col-grade">${confirmados.map((e) => {
      const fotos = this.fotosDoEvento(e);
      return `<div class="col-ladrilho pessoa" data-chave="${Clio.esc(e.pessoa)}">
        <div class="col-capa">${this.capa(fotos)}</div>
        <div class="col-texto"><strong title="${Clio.esc(e.pessoa)}">${Clio.esc(e.pessoa)}</strong><small>${this.dataCurta(e.dias[0])} · ${Clio.formatarNumero(fotos.length)} fotos</small></div></div>`;
    }).join('')}</div>` : '';
    if (pendentes.length) {
      const nomes = [...new Set(Clio.itens.flatMap((i) => i.pessoas || []))].sort();
      html += `<h3 class="col-sub">Para confirmar
          <span class="info" title="# Aniversários\nDias com bolo nas fotos ou perto de um aniversário já confirmado. O nome sugerido vem das pessoas marcadas no dia.">ⓘ</span></h3>
        <datalist id="lista-aniversariantes">${nomes.map((n) => `<option value="${Clio.esc(n)}">`).join('')}</datalist>
        ${pendentes.map((e) => `
        <div class="col-evento aniv-evento" data-chave="${e.chave}">
          <div class="col-evento-topo">
            <strong>${e.dias.length > 1 ? `${this.dataCurta(e.dias[0])} a ${this.dataCurta(e.dias[e.dias.length - 1])}` : this.dataCurta(e.dias[0])}</strong>
            <small>${Clio.formatarNumero(e.fotos)} fotos${e.motivo === 'bolo' ? ` · ${e.bolo} com bolo` : e.motivo === 'agenda' ? ' · pela agenda' : ' · perto da data de um aniversário'}</small>
            <span class="espaco"></span>
            <input class="aniv-nome" list="lista-aniversariantes" value="${e.sugestao || ''}" placeholder="Aniversariante">
            <button class="bt" data-status="nao_e">Não é</button>
            <button class="bt principal" data-status="confirmado">Confirmar</button>
          </div>
          ${(e.agenda || []).length ? `<div class="aniv-agenda">Agenda: ${e.agenda.map((n) => `<button class="aniv-chip" data-nome="${Clio.esc(n)}">${Clio.esc(n)}</button>`).join('')}</div>` : ''}
          <div class="col-evento-fotos">${e.amostra.map((id) => `<img src="/api/miniatura/${id}" loading="lazy" alt="">`).join('')}</div>
        </div>`).join('')}`;
    }
    return html || '<p class="col-vazio">Nenhum aniversário neste ano.</p>';
  },

  ligarConfirmacoes(modal) {
    modal.querySelectorAll('.aniv-evento').forEach((bloco) => {
      const evento = this.aniv.eventos.find((e) => e.chave === bloco.dataset.chave);
      bloco.querySelectorAll('.aniv-chip').forEach((chip) => chip.addEventListener('click', () => {
        bloco.querySelector('.aniv-nome').value = chip.dataset.nome;
      }));
      bloco.querySelectorAll('[data-status]').forEach((b) => b.addEventListener('click', async () => {
        const status = b.dataset.status;
        const pessoa = bloco.querySelector('.aniv-nome').value.trim();
        if (status === 'confirmado' && !pessoa) { Clio.aviso('Diga de quem é o aniversário'); return; }
        bloco.classList.add('decidido');
        try {
          await Clio.api(`/api/aniversarios/${evento.chave}`, { method: 'POST', body: { dias: evento.dias, pessoa, status } });
          // Confirmar ensina a data da pessoa: os outros anos são recalculados.
          this.aniv = await Clio.api('/api/aniversarios');
          this.desenhar();
        } catch (erro) {
          bloco.classList.remove('decidido');
          Clio.aviso(erro.message, 'erro');
        }
      }));
    });
  },

  ladrilho(chave, itens, legenda, tipo) {
    return `<div class="col-ladrilho ${tipo}" data-chave="${chave}">
      <div class="col-capa">${this.capa(itens)}</div>
      <div class="col-texto"><strong title="${Clio.esc(chave)}">${Clio.esc(chave)}</strong><small>${legenda}</small></div></div>`;
  },

  /* Eventos de outros anos em que a turma da coleção aparece junta. */
  async sugestoes(colecao) {
    const alvo = Clio.$('col-sugestoes');
    let eventos = [];
    try { eventos = (await Clio.api(`/api/colecoes/${encodeURIComponent(colecao)}/sugestoes`)).eventos; } catch { return; }
    if (!alvo || !eventos.length) return;
    const data = (d) => new Date(`${d}T12:00:00`).toLocaleDateString('pt-BR', { day: 'numeric', month: 'short', year: 'numeric' });
    alvo.innerHTML = `
      <h3 class="col-sub">Talvez seja ${colecao}
        <span class="info" title="# Mesma turma\nDias de outros anos com 3 ou mais pessoas de ${colecao} juntas. Confirme para o dia inteiro entrar na coleção.">ⓘ</span></h3>
      ${eventos.map((e, n) => `
        <div class="col-evento" data-n="${n}">
          <div class="col-evento-topo">
            <strong>${e.dias.length > 1 ? `${data(e.dias[0])} a ${data(e.dias[e.dias.length - 1])}` : data(e.dias[0])}</strong>
            <small>${Clio.formatarNumero(e.fotos)} fotos · ${e.turma.length} da turma <span class="info" title="# Turma\n${e.turma.join(', ')}">ⓘ</span></small>
            <span class="espaco"></span>
            <button class="bt" data-incluir="0">Não é</button>
            <button class="bt principal" data-incluir="1">É ${colecao}</button>
          </div>
          <div class="col-evento-fotos">${e.amostra.map((id) => `<img src="/api/miniatura/${id}" loading="lazy" alt="">`).join('')}</div>
        </div>`).join('')}`;
    alvo.querySelectorAll('.col-evento').forEach((bloco) => {
      const evento = eventos[Number(bloco.dataset.n)];
      bloco.querySelectorAll('[data-incluir]').forEach((b) => b.addEventListener('click', async () => {
        const incluir = b.dataset.incluir === '1';
        bloco.classList.add('decidido');
        try {
          await Clio.api(`/api/colecoes/${encodeURIComponent(colecao)}/dias`, { method: 'POST', body: { dias: evento.dias, incluir } });
          if (incluir) { await Clio.app.recarregarItens(); this.desenhar(); } else bloco.remove();
        } catch (erro) {
          bloco.classList.remove('decidido');
          Clio.aviso(erro.message, 'erro');
        }
      }));
    });
  },

  // --- foto ampliada ------------------------------------------------------
  /* `acoes` (da tela de categoria): {opcoes, conferir, mover, excluir}, cada
     uma com a foto da vez; mostra a barra de ações e liga Del e Enter. */
  ampliar(lista, indice, acoes = undefined) {
    if (acoes === undefined) acoes = this.ampliada ? this.ampliada.acoes : null;
    this.ampliada = { lista, indice, acoes };
    let camada = Clio.$('ampliada');
    if (!camada) {
      camada = document.createElement('div');
      camada.id = 'ampliada';
      camada.className = 'ampliada';
      camada.innerHTML = `<img alt=""><div class="ampliada-legenda"></div><button class="bt ampliada-pasta">📂 Mostrar na pasta</button><button class="fechar">×</button>
        <div class="ampliada-acoes" hidden>
          <span class="ampliada-aviso"></span>
          <button class="bt perigo" data-acao="excluir" title="Excluir\nAtalho: Delete.">Excluir</button>
          <select data-acao="mover" title="Mover\nSó muda a categoria na CLIO. O arquivo fica onde está."></select>
          <select data-acao="jogo" title="Pôr num jogo" hidden></select>
          <input class="ampliada-novo" maxlength="60" placeholder="Nome do jogo" autocomplete="off" hidden>
          <button class="bt principal" data-acao="conferir" title="Conferir\nConfirma a categoria da foto. Atalho: Enter.">Conferir</button>
        </div>`;
      camada.querySelector('.ampliada-pasta').addEventListener('click', () => {
        if (this.ampliada) Clio.mostrarNaPasta(this.ampliada.lista[this.ampliada.indice].id);
      });
      camada.addEventListener('click', (e) => { if (e.target === camada || e.target.classList.contains('fechar')) this.fecharAmpliada(); });
      camada.querySelector('[data-acao="excluir"]').addEventListener('click', () => this.agir('excluir'));
      camada.querySelector('[data-acao="conferir"]').addEventListener('click', () => this.agir('conferir'));
      camada.querySelector('[data-acao="mover"]').addEventListener('change', (e) => this.agir('mover', e.target.value));
      const novo = camada.querySelector('.ampliada-novo');
      camada.querySelector('[data-acao="jogo"]').addEventListener('change', (e) => {
        const valor = e.target.value;
        if (!valor || valor === '__jogo') return;
        novo.hidden = valor !== '__novo';
        if (valor === '__novo') novo.focus();
        else this.agir('jogo', valor === '__sem' ? null : valor);
      });
      novo.addEventListener('keydown', (e) => {
        e.stopPropagation();   // Del e Enter aqui são do campo, não da foto
        if (e.key === 'Enter' && novo.value.trim()) this.agir('jogo', novo.value.trim());
        if (e.key === 'Escape') { novo.hidden = true; camada.querySelector('[data-acao="jogo"]').value = '__jogo'; }
      });
      document.body.appendChild(camada);
    }
    const barra = camada.querySelector('.ampliada-acoes');
    barra.hidden = !acoes;
    if (acoes) {
      const mover = barra.querySelector('[data-acao="mover"]');
      mover.hidden = !acoes.mover;
      if (acoes.mover) mover.innerHTML = `<option value="__mover" selected disabled>Mover para…</option>${acoes.opcoes}`;
      barra.querySelector('[data-acao="conferir"]').hidden = !acoes.conferir;
      barra.querySelector('[data-acao="excluir"]').hidden = !acoes.excluir;
      barra.querySelector('.ampliada-aviso').textContent = '';
      const jogo = barra.querySelector('[data-acao="jogo"]');
      jogo.hidden = !acoes.jogos;
      if (acoes.jogos) jogo.innerHTML = acoes.jogos();
      const novo = barra.querySelector('.ampliada-novo');
      novo.hidden = true;
      novo.value = '';
    }
    const item = lista[indice];
    camada.querySelector('img').src = item.tipo === 'foto' ? `/api/previa/${item.id}` : `/api/miniatura/${item.id}`;
    const quando = item.data_foto ? new Date(item.data_foto * 1000).toLocaleString('pt-BR', { dateStyle: 'medium', timeStyle: 'short' }) : '';
    camada.querySelector('.ampliada-legenda').textContent =
      [`${Clio.formatarNumero(indice + 1)} de ${Clio.formatarNumero(lista.length)}`, quando, (item.pessoas || []).join(', ')].filter(Boolean).join(' · ');
    camada.hidden = false;
    const proxima = lista[indice + 1];
    if (proxima && proxima.tipo === 'foto') new Image().src = `/api/previa/${proxima.id}`;
  },

  /* Ação na foto da vez: excluir e mover tiram a foto da lista e mostram a
     seguinte; conferir só passa para a seguinte. */
  agir(acao, destino) {
    if (!this.ampliada || !this.ampliada.acoes) return;
    const { lista, indice, acoes } = this.ampliada;
    const item = lista[indice];
    const aviso = Clio.$('ampliada').querySelector('.ampliada-aviso');
    if (acao === 'excluir') {
      if (!acoes.excluir) return;
      const pendente = this.ampliada.confirmar === item.id;
      const mensagem = acoes.excluir(item, pendente);
      if (mensagem) { this.ampliada.confirmar = item.id; aviso.textContent = mensagem; return; }
    } else if (acao === 'mover') {
      if (!acoes.mover) return;
      acoes.mover(item, destino);
    }
    if ((acao === 'jogo' && !acoes.jogo) || (acao === 'conferir' && !acoes.conferir)) return;
    let fica = false;
    if (acao === 'jogo') fica = acoes.jogo(item, destino);
    else if (acao === 'conferir') { acoes.conferir(item); fica = true; }
    if (fica) {
      if (indice < lista.length - 1) this.ampliar(lista, indice + 1);
      else this.fecharAmpliada();
      return;
    }
    const resto = lista.filter((_, n) => n !== indice);
    if (!resto.length) { this.fecharAmpliada(); return; }
    this.ampliar(resto, Math.min(indice, resto.length - 1));
  },

  fecharAmpliada() {
    this.ampliada = null;
    const camada = Clio.$('ampliada');
    if (camada) camada.hidden = true;
  },

  teclado(e) {
    if (!this.ampliada) return false;
    const { lista, indice } = this.ampliada;
    if (['SELECT', 'INPUT'].includes(e.target.tagName)) return false;
    if (e.key === 'Escape') this.fecharAmpliada();
    else if (e.key === 'Delete' && this.ampliada.acoes) this.agir('excluir');
    else if (e.key === 'Enter' && this.ampliada.acoes) this.agir('conferir');
    else if (e.key === 'ArrowRight' && indice < lista.length - 1) this.ampliar(lista, indice + 1);
    else if (e.key === 'ArrowLeft' && indice > 0) this.ampliar(lista, indice - 1);
    else return false;
    e.preventDefault();
    return true;
  },
};
