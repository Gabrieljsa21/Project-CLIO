/* Modais: revisão de uma categoria (corrigir a IA) e confirmação de Organizar. */
Clio.modal = {
  abrir(html, classe = '') {
    const modal = Clio.$('modal');
    modal.className = `modal ${classe}`;
    modal.innerHTML = html;
    Clio.$('modal-fundo').hidden = false;
    modal.querySelectorAll('[data-fechar]').forEach((b) => b.addEventListener('click', () => this.fechar()));
    return modal;
  },
  fechar() { Clio.$('modal-fundo').hidden = true; Clio.$('modal').innerHTML = ''; },
  aberto() { return !Clio.$('modal-fundo').hidden; },
};

/* Revisão de uma categoria: conferir em lote (pedido do usuário, 2026-11-27:
   "entrar numa categoria, selecionar várias imagens, p de fato confirmar de
   qual categorias elas pertencem"), mudar e excluir. Conferir grava a
   categoria como manual: a IA não mexe mais nela, e ela sai de "A conferir". */
Clio.revisao = {
  abrir(categoriaId) {
    // Duplicatas e quase iguais: revisão grupo a grupo (ficar com o melhor).
    if (['duplicatas', 'quase_iguais'].includes(categoriaId) && !Clio.demo) {
      Clio.comparar.abrir(categoriaId);
      return;
    }
    this.categoriaId = categoriaId;
    this.marcados = new Set();
    this.ultimo = null;
    this.jogo = null;
    this.sugestoesJogo = null;
    this.steamOk = false;
    this.filtro = this.itens().some((i) => !this.conferida(i)) ? 'conferir' : 'todas';
    this.desenhar();
  },

  itens() { return Clio.visiveis().filter((i) => i.categoria === this.categoriaId); },
  conferida(item) { return item.categoria_manual === this.categoriaId; },
  /* Em Prints, uma lista de jogos ao lado (pedido do usuário, 2026-12-01:
     "N ta acessivel ter de rodar toda categoria p ver as outras"): clicar
     num jogo mostra só os prints dele, como as pastas de um app de fotos.
     "Todos" no topo, o jogo com mais prints primeiro e "Outros prints" (sem
     jogo) no fim. */
  OUTROS: 'Outros prints',
  porJogo() { return this.categoriaId === 'prints'; },
  secao(item) { return item.jogo || this.OUTROS; },

  doFiltro() { return this.itens().filter((i) => this.filtro === 'todas' || !this.conferida(i)); },

  /* [[jogo, quantos]] do filtro atual, na ordem da lista. */
  jogos() {
    const total = {};
    for (const item of this.doFiltro()) total[this.secao(item)] = (total[this.secao(item)] || 0) + 1;
    const peso = (s) => (s === this.OUTROS ? -1 : total[s]);
    return Object.keys(total).sort((a, b) => peso(b) - peso(a) || a.localeCompare(b)).map((j) => [j, total[j]]);
  },

  mostradas() {
    const lista = this.doFiltro();
    if (!this.porJogo()) return lista;
    if (this.jogo) return lista.filter((i) => this.secao(i) === this.jogo).sort((a, b) => (a.data_foto || 0) - (b.data_foto || 0));
    const ordem = Object.fromEntries(this.jogos().map(([j], n) => [j, n]));
    return lista.sort((a, b) => ordem[this.secao(a)] - ordem[this.secao(b)] || (a.data_foto || 0) - (b.data_foto || 0));
  },

  opcoesDestino() {
    return Clio.catalogo.categorias
      .filter((c) => c.id !== this.categoriaId && !['duplicatas', 'quase_iguais'].includes(c.id))
      .map((c) => `<option value="${c.id}">${Clio.grupoDe(c.id).nome} · ${c.nome}</option>`).join('');
  },

  /* Ações na foto ampliada (pedido do usuário, 2026-12-01: "qnd tiver
     passando por ela na forma visualização única, deletar ou fazer qq ação,
     principalmente deletar apertando del"). `Clio.colecoes.ampliar` desenha a
     barra e chama estas funções com a foto da vez. */
  acoesAmpliada() {
    return {
      opcoes: `${this.opcoesDestino()}${Clio.demo ? '' : '<option value="">Devolver para a IA</option>'}`,
      conferir: (item) => this.mudar(this.categoriaId, [item.id]),
      mover: (item, destino) => this.mudar(destino || null, [item.id]),
      excluir: Clio.demo ? null : (item, confirmado) => this.excluirUma(item, confirmado),
      // Em Prints: põe no jogo e diz se a foto continua no jogo aberto na lista.
      jogos: this.porJogo() && !Clio.demo ? () => this.opcoesJogo() : null,
      jogo: (item, nome) => {
        this.definirJogo([item.id], nome);
        return !this.jogo || this.secao(item) === this.jogo;
      },
    };
  },

  /* Jogo à mão (pedido do usuário, 2026-12-02: "Como eu envio imagens para
     dentro de uma pasta de jogo?"): os jogos que já existem, "Sem jogo" e
     "+ Novo jogo". */
  opcoesJogo() {
    const esc = (s) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
    const nomes = [...new Set(Clio.itens.map((i) => i.jogo).filter(Boolean))].sort((a, b) => a.localeCompare(b));
    return `<option value="__jogo" selected disabled>Jogo…</option>${nomes.map((j) => `<option value="${esc(j)}">${esc(j)}</option>`).join('')}`
      + '<option value="__sem">Sem jogo</option><option value="__novo">+ Novo jogo</option>';
  },

  /* Muda o jogo na tela na hora e grava em seguida. */
  salvarJogo(ids, jogo) {
    const alvo = new Set(ids);
    for (const item of Clio.itens) if (alvo.has(item.id)) item.jogo = jogo;
    Clio.aviso(jogo ? `${Clio.formatarNumero(ids.length)} em ${jogo}` : `${Clio.formatarNumero(ids.length)} sem jogo`, 'ok');
    return Clio.api('/api/jogos/decidir', { method: 'POST', body: { ids, jogo } })
      .catch((erro) => Clio.aviso(erro.message, 'erro'));
  },

  definirJogo(ids, jogo) {
    if (!ids.length) return;
    for (const id of ids) this.marcados.delete(id);
    this.ultimo = null;
    this.salvarJogo(ids, jogo);
    this.desenhar();
  },

  /* Arrastar para a lista de jogos (pedido do usuário, 2026-12-05): leva as
     marcadas, ou só a arrastada se ela não estiver marcada. */
  arrastar(e, item) {
    const ids = this.marcados.has(item.id) ? [...this.marcados] : [item.id];
    e.dataTransfer.setData('text/plain', ids.join(','));
    e.dataTransfer.effectAllowed = 'move';
  },

  soltarEmJogo(e, botao) {
    e.preventDefault();
    botao.classList.remove('alvo');
    const ids = (e.dataTransfer.getData('text/plain') || '').split(',').map(Number).filter(Boolean);
    const jogo = botao.dataset.jogo;
    if (ids.length) this.definirJogo(ids, jogo === this.OUTROS ? null : jogo);
  },

  /* Em Outros prints, os jogos que a CLIO acha que eles são (prints
     parecidos com os de um jogo ou de um álbum de jogo). */
  async mostrarSugestoesJogo(grade) {
    if (!this.sugestoesJogo) {
      try { this.sugestoesJogo = (await Clio.api('/api/jogos/sugestoes')).sugestoes; } catch { return; }
    }
    const semJogo = new Set(this.mostradas().map((i) => i.id));
    const linhas = this.sugestoesJogo.map((s) => ({ jogo: s.jogo, ids: s.ids.filter((id) => semJogo.has(id)) }))
      .filter((s) => s.ids.length);
    if (!linhas.length || this.jogo !== this.OUTROS || !grade.isConnected) return;
    const caixa = document.createElement('div');
    caixa.className = 'rev-sugestoes';
    linhas.forEach((s) => {
      const linha = document.createElement('div');
      linha.className = 'rev-sugestao';
      linha.innerHTML = `<span>Parece <strong></strong> <small>${Clio.formatarNumero(s.ids.length)}</small></span>
        <button class="rev-link" data-ver>Selecionar</button><button class="bt pequeno" data-aceitar>Aceitar</button>`;
      linha.querySelector('strong').textContent = s.jogo;
      linha.querySelector('[data-ver]').addEventListener('click', () => {
        this.marcados = new Set(s.ids);
        this.pintarMarcadas(this.mostradas());
        this.atualizar();
      });
      linha.querySelector('[data-aceitar]').addEventListener('click', () => this.definirJogo(s.ids, s.jogo));
      caixa.appendChild(linha);
    });
    grade.before(caixa);
  },

  /* Tela cheia da categoria (pedido do usuário, 2026-12-01: "quero poder
     aumentar janela"), lembrada neste PC. */
  cheia(valor) {
    try {
      if (valor === undefined) return localStorage.getItem('clio.revisao.cheia') === '1';
      localStorage.setItem('clio.revisao.cheia', valor ? '1' : '0');
    } catch { /* sem armazenamento: só nesta vez */ this._cheia = valor ?? this._cheia; }
    return Boolean(this._cheia);
  },

  ampliar(lista, n) { Clio.colecoes.ampliar(lista, n, this.acoesAmpliada()); },

  /* Del na foto ampliada: sem diálogo (o Desfazer volta). Print da Steam sai
     também da Steam Cloud, o que o Desfazer não volta: o primeiro da tela
     pede um segundo Del. Devolve a mensagem a mostrar ou null (excluída). */
  excluirUma(item, confirmado) {
    if (/[\\/]Steam[\\/]/.test(item.caminho || '') && !this.steamOk && !confirmado) {
      return 'Este print sai também da Steam Cloud, e isso o Desfazer não volta. Del de novo confirma.';
    }
    if (/[\\/]Steam[\\/]/.test(item.caminho || '')) this.steamOk = true;
    Clio.itens = Clio.itens.filter((i) => i.id !== item.id);   // some na hora
    this.marcados.delete(item.id);
    this.fila = (this.fila || Promise.resolve()).then(async () => {   // um lote por vez no servidor
      const resposta = await Clio.api('/api/excluir', { method: 'POST', body: { ids: [item.id] } });
      await Clio.app.excluidas(resposta.ids);
    }).catch((erro) => Clio.aviso(erro.message, 'erro'));
    this.desenhar();
    Clio.aviso('Excluída', 'ok');
    return null;
  },

  listaJogos() {
    const jogos = this.jogos();
    const todos = jogos.reduce((s, [, n]) => s + n, 0);
    const botao = (valor, nome, n) => `<button class="rev-jogo ${(this.jogo || '') === valor ? 'ativo' : ''}" data-jogo="${valor.replace(/"/g, '&quot;')}">
        <span title="${nome.replace(/"/g, '&quot;')}">${nome}</span><small>${Clio.formatarNumero(n)}</small></button>`;
    return `<aside class="rev-jogos">${botao('', 'Todos', todos)}${jogos.map(([j, n]) => botao(j, j, n)).join('')}</aside>`;
  },

  desenhar() {
    const cat = Clio.categoria(this.categoriaId);
    const todas = this.itens();
    if (!todas.length) { Clio.modal.fechar(); return; }
    const conferidas = todas.filter((i) => this.conferida(i)).length;
    const opcoes = this.opcoesDestino();
    if (this.porJogo() && this.jogo && !this.jogos().some(([j]) => j === this.jogo)) this.jogo = null;   // jogo esvaziou
    const antigo = Clio.$('modal');
    const mesma = antigo.dataset.categoria === this.categoriaId;
    const rolagem = mesma ? (antigo.querySelector('.rev-principal') || antigo.querySelector('.modal-corpo') || {}).scrollTop || 0 : 0;
    const rolagemLista = mesma ? (antigo.querySelector('.rev-jogos') || {}).scrollTop || 0 : 0;
    const modal = Clio.modal.abrir(`
      <div class="modal-topo">
        <h2>${cat.nome} <span class="contador" style="--cor:${Clio.grupoDe(this.categoriaId).cor}">${Clio.formatarNumero(todas.length)}</span>
          <span class="info" title="# Revisão\nSelecione fotos e confira, mude a categoria ou exclua. A IA não muda mais a foto conferida.\n- Shift: marca um intervalo\n- Ctrl+A: marca todas\n- Enter: confere\n- Delete: exclui">ⓘ</span></h2>
        <div class="rev-filtro">
          <button class="chip ${this.filtro === 'conferir' ? 'ativo' : ''}" data-filtro="conferir">A conferir <small>${Clio.formatarNumero(todas.length - conferidas)}</small></button>
          <button class="chip ${this.filtro === 'todas' ? 'ativo' : ''}" data-filtro="todas">Todas <small>${Clio.formatarNumero(todas.length)}</small></button>
        </div>
        <button class="fechar rev-cheia" id="rev-cheia" title="${this.cheia() ? 'Sair da tela cheia' : 'Tela cheia'}">${this.cheia() ? '⤡' : '⤢'}</button>
        <button class="fechar" data-fechar title="Fechar\nAtalho: Esc.">×</button>
      </div>
      ${this.porJogo()
        ? `<div class="modal-corpo rev-dividido">${this.listaJogos()}<div class="rev-principal"><div class="grade"></div></div></div>`
        : '<div class="modal-corpo"><div class="grade"></div></div>'}
      <div class="modal-rodape">
        <span class="espaco" id="rev-selecao"></span>
        <button class="rev-link" id="rev-todas" title="Selecionar tudo\nAtalho: Ctrl+A.">Selecionar tudo</button>
        <span class="rev-acoes" id="rev-acoes" hidden>
          ${Clio.demo ? '' : '<button class="bt perigo" id="rev-excluir">Excluir</button>'}
          <select id="rev-destino" title="Mover\nSó muda a categoria na CLIO. O arquivo fica onde está.">
            <option value="__mover" selected disabled>Mover para…</option>${opcoes}${Clio.demo ? '' : '<option value="">Devolver para a IA</option><option value="__nova">+ Nova categoria</option>'}</select>
          <span class="rev-nova" id="rev-nova" hidden>
            <input id="rev-nova-nome" maxlength="40" placeholder="Nome da categoria" autocomplete="off">
            <select id="rev-nova-grupo">${Clio.catalogo.grupos.filter((g) => ['pessoas', 'momentos', 'lugares', 'utilitarios'].includes(g.id))
              .map((g) => `<option value="${g.id}" ${g.id === Clio.categoria(this.categoriaId).grupo ? 'selected' : ''}>${g.nome}</option>`).join('')}</select>
            <span class="info" title="# Categoria sua\nA IA não põe fotos nela. Elas entram pelo Mover para e já ficam conferidas.">ⓘ</span>
            <button class="bt" id="rev-criar">Criar</button>
          </span>
          ${this.porJogo() && !Clio.demo ? `<select id="rev-jogo" title="Pôr num jogo">${this.opcoesJogo()}</select>
          <span class="rev-nova" id="rev-novo-jogo" hidden>
            <input id="rev-novo-jogo-nome" maxlength="60" placeholder="Nome do jogo" autocomplete="off">
            <button class="bt" id="rev-criar-jogo">Criar</button>
          </span>` : ''}
          <button class="bt principal" id="rev-confirmar" title="Conferir\nConfirma a categoria; as fotos saem de A conferir. Atalho: Enter.">Conferir</button>
        </span>
      </div>`, `grande${this.cheia() ? ' cheia' : ''}`);
    Clio.$('rev-cheia').addEventListener('click', () => { this.cheia(!this.cheia()); this.desenhar(); });
    modal.dataset.categoria = this.categoriaId;
    if (!Clio.demo) modal.querySelectorAll('[data-jogo]').forEach((b) => {
      if (!b.dataset.jogo) return;   // "Todos" não é um jogo
      b.addEventListener('dragover', (e) => { e.preventDefault(); b.classList.add('alvo'); });
      b.addEventListener('dragleave', () => b.classList.remove('alvo'));
      b.addEventListener('drop', (e) => this.soltarEmJogo(e, b));
    });
    modal.querySelectorAll('[data-jogo]').forEach((b) => b.addEventListener('click', () => {
      this.jogo = b.dataset.jogo || null;
      this.marcados.clear();
      this.ultimo = null;
      this.desenhar();
      const principal = Clio.$('modal').querySelector('.rev-principal');
      if (principal) principal.scrollTop = 0;   // outro jogo começa do topo
    }));
    modal.querySelectorAll('[data-filtro]').forEach((b) => b.addEventListener('click', () => {
      this.filtro = b.dataset.filtro;
      this.marcados.clear();
      this.ultimo = null;
      this.desenhar();
    }));
    modal.querySelectorAll('[data-fechar]').forEach((b) => b.addEventListener('click', () => { modal.dataset.categoria = ''; }));
    const grade = modal.querySelector('.grade');
    const mostradas = this.mostradas();
    if (!mostradas.length) grade.outerHTML = `<div class="rev-vazio">Tudo conferido em ${cat.nome}.</div>`;
    else mostradas.forEach((item, n) => grade.appendChild(this.miniatura(item, n, mostradas)));
    if (this.porJogo() && this.jogo === this.OUTROS && !Clio.demo && mostradas.length) this.mostrarSugestoesJogo(grade);
    (modal.querySelector('.rev-principal') || modal.querySelector('.modal-corpo')).scrollTop = rolagem;
    if (modal.querySelector('.rev-jogos')) modal.querySelector('.rev-jogos').scrollTop = rolagemLista;
    Clio.$('rev-todas').addEventListener('click', () => this.todas());
    Clio.$('rev-confirmar').addEventListener('click', () => this.mudar(this.categoriaId));
    Clio.$('rev-criar').addEventListener('click', () => this.criarEMover());
    // Escolher o destino já move (como o "Mover para" de apps de fotos);
    // "+ Nova categoria" abre o nome ao lado.
    Clio.$('rev-destino').addEventListener('change', () => {
      const destino = Clio.$('rev-destino').value;
      const nova = destino === '__nova';
      Clio.$('rev-nova').hidden = !nova;
      if (nova) Clio.$('rev-nova-nome').focus();
      else this.mudar(destino || null);
    });
    Clio.$('rev-nova-nome').addEventListener('keydown', (e) => {
      e.stopPropagation();   // digitar o nome não aciona os atalhos da tela
      if (e.key === 'Enter' && this.marcados.size) this.criarEMover();
    });
    if (!Clio.demo) Clio.$('rev-excluir').addEventListener('click', () => this.excluir());
    if (Clio.$('rev-jogo')) {
      const novoJogo = () => {
        const nome = Clio.$('rev-novo-jogo-nome').value.trim();
        if (!nome) { Clio.aviso('Diga o nome do jogo', 'erro'); Clio.$('rev-novo-jogo-nome').focus(); return; }
        this.definirJogo([...this.marcados], nome);
      };
      Clio.$('rev-jogo').addEventListener('change', () => {
        const valor = Clio.$('rev-jogo').value;
        Clio.$('rev-novo-jogo').hidden = valor !== '__novo';
        if (valor === '__novo') Clio.$('rev-novo-jogo-nome').focus();
        else this.definirJogo([...this.marcados], valor === '__sem' ? null : valor);
      });
      Clio.$('rev-criar-jogo').addEventListener('click', novoJogo);
      Clio.$('rev-novo-jogo-nome').addEventListener('keydown', (e) => {
        e.stopPropagation();   // digitar o nome não aciona os atalhos da tela
        if (e.key === 'Enter' && this.marcados.size) novoJogo();
      });
    }
    this.atualizar();
  },

  miniatura(item, n, mostradas) {
    const el = document.createElement('div');
    el.className = `miniatura ${this.marcados.has(item.id) ? 'marcada' : ''}`;
    el.title = item.caminho || item.nome;
    if (Clio.urlMiniatura(item)) el.appendChild(Clio.imagem(item));
    else { el.classList.add('sem-imagem'); el.textContent = item.nome; }
    const legenda = document.createElement('div');
    legenda.className = 'legenda';
    legenda.textContent = item.nome;
    el.appendChild(legenda);
    if (this.filtro === 'todas' && !this.conferida(item)) {   // marca só o que falta (o resto não polui)
      const selo = document.createElement('span');
      selo.className = 'selo';
      selo.title = 'A conferir';
      el.appendChild(selo);
    }
    if (!Clio.demo) {
      const pasta = document.createElement('button');
      pasta.className = 'mini-pasta';
      pasta.title = 'Mostrar na pasta';
      pasta.textContent = '📂';
      pasta.addEventListener('click', (e) => { e.stopPropagation(); Clio.mostrarNaPasta(item.id); });
      el.appendChild(pasta);
    }
    const ver = document.createElement('button');
    ver.className = 'mini-ver';
    ver.title = 'Ver grande\nTambém com duplo clique ou Espaço.';
    ver.textContent = '⤢';
    ver.addEventListener('click', (e) => { e.stopPropagation(); this.ampliar(mostradas, n); });
    el.appendChild(ver);
    el.addEventListener('dblclick', () => this.ampliar(mostradas, n));
    if (this.porJogo() && !Clio.demo) {
      el.draggable = true;
      el.addEventListener('dragstart', (e) => this.arrastar(e, item));
    }
    el.addEventListener('click', (e) => {
      if (e.shiftKey && this.ultimo !== null) {   // Shift: marca o intervalo desde o último clique
        const [de, ate] = [Math.min(this.ultimo, n), Math.max(this.ultimo, n)];
        for (let k = de; k <= ate; k++) this.marcados.add(mostradas[k].id);
        this.pintarMarcadas(mostradas);
      } else {
        if (this.marcados.has(item.id)) this.marcados.delete(item.id); else this.marcados.add(item.id);
        el.classList.toggle('marcada', this.marcados.has(item.id));
      }
      this.ultimo = n;
      this.atualizar();
    });
    return el;
  },

  pintarMarcadas(mostradas) {
    Clio.$('modal').querySelectorAll('.grade .miniatura').forEach((m, k) => m.classList.toggle('marcada', this.marcados.has(mostradas[k].id)));
  },

  /* Selecionar tudo; com algo marcado, limpa. */
  todas() {
    const mostradas = this.mostradas();
    this.marcados = this.marcados.size ? new Set() : new Set(mostradas.map((i) => i.id));
    this.pintarMarcadas(mostradas);
    this.atualizar();
  },

  atualizar() {
    const n = this.marcados.size;
    const todas = this.porJogo() && this.jogo ? this.itens().filter((i) => this.secao(i) === this.jogo) : this.itens();
    const faltam = todas.filter((i) => !this.conferida(i)).length;
    Clio.$('rev-selecao').textContent = n ? `${Clio.formatarNumero(n)} selecionada(s)`
      : (faltam ? `Faltam ${Clio.formatarNumero(faltam)} de ${Clio.formatarNumero(todas.length)}` : 'Tudo conferido');
    // Ações só com seleção (Hick): sem nada marcado, o rodapé é só o andamento.
    Clio.$('rev-acoes').hidden = n === 0;
    if (n === 0) Clio.$('rev-nova').hidden = true;
    if (n === 0 && Clio.$('rev-novo-jogo')) Clio.$('rev-novo-jogo').hidden = true;
    const mostradas = this.mostradas();
    Clio.$('rev-todas').hidden = !mostradas.length;
    Clio.$('rev-todas').textContent = n ? 'Limpar' : 'Selecionar tudo';
  },

  /* Teclado da tela (chamado pelo app): Ctrl+A marca todas, Enter confirma. */
  tecla(e) {
    if (!Clio.modal.aberto() || Clio.$('modal').dataset.categoria !== this.categoriaId || !Clio.$('rev-confirmar')) return false;
    if (e.key.toLowerCase() === 'a' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); this.todas(); return true; }
    if (e.key === 'Enter' && this.marcados.size) { e.preventDefault(); this.mudar(this.categoriaId); return true; }
    if (e.code === 'Space') {   // Espaço: vê grande a última foto clicada (ou a primeira)
      e.preventDefault();
      const mostradas = this.mostradas();
      if (mostradas.length) this.ampliar(mostradas, Math.min(this.ultimo ?? 0, mostradas.length - 1));
      return true;
    }
    if (e.key === 'Delete' && this.marcados.size && !Clio.demo) { e.preventDefault(); this.excluir(); return true; }
    return false;
  },

  /* Conferir (destino = a própria categoria) ou mudar. Doherty: a tela muda
     na hora; o servidor reclassifica em seguida. */
  async mudar(destino, ids = [...this.marcados]) {
    if (!ids.length) return;
    const alvo = new Set(ids);
    for (const item of Clio.itens) {
      if (!alvo.has(item.id)) continue;
      item.categoria_manual = destino;
      if (destino) item.categoria = destino;
    }
    for (const id of ids) this.marcados.delete(id);
    this.ultimo = null;
    this.desenhar();
    Clio.aviso(destino === this.categoriaId ? `${Clio.formatarNumero(ids.length)} conferida(s)` : `Categoria de ${Clio.formatarNumero(ids.length)} alterada`, 'ok');
    try {
      await Clio.app.corrigirCategoria(ids, destino);
      if (Clio.modal.aberto() && Clio.$('modal').dataset.categoria === this.categoriaId) this.desenhar();
    } catch (erro) {
      Clio.aviso(erro.message, 'erro');
    }
  },

  /* "+ Nova categoria": cria e move as marcadas para ela (pedido do
     usuário, 2026-11-28). */
  async criarEMover() {
    const nome = Clio.$('rev-nova-nome').value.trim();
    if (!nome) { Clio.aviso('Dê um nome à categoria', 'erro'); Clio.$('rev-nova-nome').focus(); return; }
    try {
      const nova = await Clio.api('/api/categorias', { method: 'POST', body: { nome, grupo: Clio.$('rev-nova-grupo').value } });
      Clio.catalogo = await Clio.api('/api/catalogo');
      Clio.cards.montar();
      Clio.aviso(`Categoria ${nova.nome} criada`, 'ok');
      this.mudar(nova.id);
    } catch (erro) {
      Clio.aviso(erro.message, 'erro');
    }
  },

  async excluir() {
    const ids = [...this.marcados];
    const steam = Clio.itens.filter((i) => this.marcados.has(i.id) && /\\Steam\\/.test(i.caminho || '')).length;
    const ok = await Clio.confirmar({
      titulo: `Excluir ${Clio.formatarNumero(ids.length)} foto(s)?`,
      texto: `Elas e as cópias delas nas pastas de álbum vão para Fotos\\Clio\\Descartadas. O Desfazer volta este lote.${steam ? ` ${Clio.formatarNumero(steam)} prints da Steam saem também da Steam Cloud, se a HESTIA estiver ligada; isso o Desfazer não volta.` : ''}`,
      botao: 'Excluir',
    });
    if (!ok) { this.desenhar(); return; }
    try {
      const resposta = await Clio.api('/api/excluir', { method: 'POST', body: { ids } });
      this.marcados.clear();
      this.ultimo = null;
      const espera = Clio.app.excluidas(resposta.ids);   // a tela muda na hora
      this.desenhar();
      Clio.aviso(`${Clio.formatarNumero(ids.length)} excluída(s)`, 'ok');
      await espera;
      Clio.googleFotos.atualizarBotao();
    } catch (erro) {
      Clio.aviso(erro.message, 'erro');
    }
  },
};

/* Confirmação de ação que mexe em arquivos: diz o que vai acontecer antes
   (pedido do usuário, 2026-11-16: "pede confirmação para ambos, avisando o
   que vai ser feito"). Resolve true no botão de ação. */
Clio.confirmar = function ({ titulo, texto, botao }) {
  return new Promise((resolver) => {
    const modal = Clio.modal.abrir(`
      <div class="modal-topo">
        <h2>${titulo}</h2>
        <button class="fechar" data-fechar>×</button>
      </div>
      <div class="modal-corpo"><p class="confirmar-texto">${texto}</p></div>
      <div class="modal-rodape">
        <button class="bt" data-fechar>Cancelar</button>
        <button class="bt perigo" id="confirmar-sim">${botao}</button>
      </div>`, 'pequeno');
    modal.querySelectorAll('[data-fechar]').forEach((b) => b.addEventListener('click', () => resolver(false)));
    Clio.$('confirmar-sim').addEventListener('click', () => { Clio.modal.fechar(); resolver(true); });
  });
};

Clio.confirmarOrganizar = function (total) {
  return new Promise((resolver) => {
    let modo = 'copiar';
    const modal = Clio.modal.abrir(`
      <div class="modal-topo">
        <h2>Organizar ${Clio.formatarNumero(total)} arquivos?
          <span class="info" title="# Organizar\nLeva os arquivos para a pasta Clio, separados por grupo e categoria. Nada é apagado nem sobrescrito, e o Desfazer volta tudo.">ⓘ</span></h2>
        <button class="fechar" data-fechar>×</button>
      </div>
      <div class="modal-corpo">
        <div class="escolha">
          <button class="opcao ativa" data-modo="copiar"><strong>Copiar</strong><small>Originais ficam onde estão</small></button>
          <button class="opcao" data-modo="mover"><strong>Mover</strong><small>Não ocupa espaço extra</small></button>
        </div>
      </div>
      <div class="modal-rodape">
        <button class="bt" data-fechar>Cancelar</button>
        <button class="bt principal" id="org-confirmar">Organizar</button>
      </div>`, 'pequeno');
    modal.querySelectorAll('.opcao').forEach((b) => b.addEventListener('click', () => {
      modal.querySelectorAll('.opcao').forEach((o) => o.classList.remove('ativa'));
      b.classList.add('ativa');
      modo = b.dataset.modo;
    }));
    modal.querySelectorAll('[data-fechar]').forEach((b) => b.addEventListener('click', () => resolver(null)));
    Clio.$('org-confirmar').addEventListener('click', () => { Clio.modal.fechar(); resolver(modo); });
  });
};
