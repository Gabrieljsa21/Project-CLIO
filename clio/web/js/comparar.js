/* Revisão de duplicatas e quase iguais: um grupo por vez, ficar com o melhor.
   Duplicatas abrem numa lista (cópias idênticas: aceitar as sugestões em lote);
   quase iguais abrem direto na comparação lado a lado. Teclado: 1-9 marca ou
   desmarca, Enter confirma, ← volta, → pula, Esc sai. */
Clio.comparar = {
  tipo: null,
  grupos: [],
  indice: 0,
  manter: new Set(),
  ativo: false,

  nomes: { duplicatas: 'Duplicatas', quase_iguais: 'Quase iguais' },

  async abrir(tipo) {
    this.tipo = tipo;
    try {
      this.grupos = (await Clio.api(`/api/revisao/${tipo}`)).grupos;
    } catch (erro) {
      Clio.aviso(erro.message, 'erro');
      return;
    }
    if (!this.grupos.length) {
      // Sem grupo, mas com exclusão pendente (cópias de fotos já excluídas): vai direto ao Excluir.
      const { descartar } = await Clio.api('/api/revisao-resumo');
      if (descartar) { this.ativo = true; this.final(); } else Clio.aviso('Nada para revisar aqui', 'ok');
      return;
    }
    this.ativo = true;
    if (tipo === 'duplicatas') this.lista();
    else this.irPara(this.proximoPendente(0));
  },

  async fechar() {
    this.ativo = false;
    Clio.modal.fechar();
    try {
      await Clio.api('/api/revisao-concluir', { method: 'POST' });
      await Clio.app.recarregarItens();
    } catch (erro) { /* análise em andamento: a próxima atualiza */ }
  },

  proximoPendente(desde) {
    const i = this.grupos.findIndex((g, n) => n >= desde && !g.manter);
    return i === -1 ? this.grupos.length : i;
  },

  decididos() { return this.grupos.filter((g) => g.manter).length; },

  /* Foto girada: muda a URL para o navegador não usar a imagem antiga do cache. */
  versao: {},
  v(id) { return this.versao[id] ? `?v=${this.versao[id]}` : ''; },

  /* Fotos mantidas e excluídas nos grupos já decididos (pedido do usuário,
     2026-11-16: "ir contando quantas tão ficando em manter e quantas em
     excluir, no total"). */
  totais() {
    let manter = 0, excluir = 0;
    for (const g of this.grupos) {
      if (!g.manter) continue;
      manter += g.manter.length;
      excluir += g.itens.length - g.manter.length;
    }
    return { manter, excluir };
  },

  // --- lista (duplicatas) -------------------------------------------------
  /* Quem fica num grupo da lista: a decisão já tomada; senão a cópia da
     origem escolhida em "Manter" (pedido do usuário, 2026-11-14: "podia
     permitir escolher qual base manter"); senão a sugestão. */
  manterNaLista(g) {
    if (g.manter) return new Set(g.manter);
    const daOrigem = this.origem ? g.itens.filter((i) => i.origem === this.origem).map((i) => i.id).sort((a, b) => a - b) : [];
    return new Set(daOrigem.length ? [daOrigem[0]] : g.sugeridas);
  },

  /* Origens presentes nos grupos pendentes, as mais comuns primeiro. */
  origensPendentes() {
    const conta = {};
    for (const g of this.grupos) {
      if (g.manter) continue;
      for (const o of new Set(g.itens.map((i) => i.origem))) conta[o] = (conta[o] || 0) + 1;
    }
    return Object.entries(conta).sort((a, b) => b[1] - a[1]);
  },

  /* Por que a cópia que fica foi escolhida, na ordem da regra do servidor
     (`resolver_copias`): maior resolução, origem, arquivo maior. `campo`
     destaca na ficha o dado que decidiu (pedido do usuário, 2026-11-26:
     "poderia conferir se a seleção está correta só de ver as infos"). */
  motivo(g, manter) {
    if (!manter.size) return { texto: 'Excluir todas', campo: null };
    if (manter.size > 1) return { texto: manter.size === g.itens.length ? 'Manter todas' : `Manter ${manter.size}`, campo: null };
    const fica = g.itens.find((i) => manter.has(i.id));
    const outras = g.itens.filter((i) => !manter.has(i.id));
    if (!g.manter && this.origem && fica.origem === this.origem) return { texto: `Manter ${this.origem}`, campo: 'origem' };
    const area = (i) => (i.largura || 0) * (i.altura || 0);
    if (outras.every((o) => area(fica) > area(o))) return { texto: 'Maior resolução', campo: 'resolucao' };
    if (outras.some((o) => area(o) > area(fica))) return { texto: 'Menor resolução', campo: null };   // escolha sua contra a regra
    if (outras.every((o) => o.origem !== fica.origem)) return { texto: `Origem ${fica.origem}`, campo: 'origem' };
    return { texto: 'Arquivo maior', campo: 'tamanho' };
  },

  lista() {
    const origens = this.origensPendentes();
    if (this.origem && !origens.some(([o]) => o === this.origem)) this.origem = null;
    const seletor = origens.length > 1 ? `
      <div class="comp-origens" title="Manter\nQual cópia fica em cada grupo.">
        <span>Manter</span>
        <button class="chip ${this.origem ? '' : 'ativo'}" data-origem="">Sugestão</button>
        ${origens.map(([o, n]) => `<button class="chip ${this.origem === o ? 'ativo' : ''}" data-origem="${o.replace(/"/g, '&quot;')}">${o} <small>${Clio.formatarNumero(n)}</small></button>`).join('')}
        <span class="info" title="# Manter\nEscolha de onde fica a cópia em todos os grupos pendentes. Grupo sem cópia dessa origem segue a sugestão. Nada muda até Aceitar.">ⓘ</span>
      </div>` : '';
    const linhas = this.grupos.map((g, n) => {
      const manter = this.manterNaLista(g);
      const { texto, campo } = this.motivo(g, manter);
      const fichas = g.itens.map((i) => {
        const fica = manter.has(i.id);
        const destaque = (c) => (fica && campo === c ? ' class="decisivo"' : '');
        const data = i.data_foto ? new Date(i.data_foto * 1000).toLocaleDateString('pt-BR') : '';
        return `
        <div class="dup-ficha ${fica ? 'manter' : 'descartar'}">
          ${i.miniatura ? `<img src="/api/miniatura/${i.id}${this.v(i.id)}" loading="lazy" alt="">` : '<div class="falso"></div>'}
          <div class="dup-info">
            <span class="dup-selo">${fica ? 'Manter' : 'Excluir'}</span>
            <span${destaque('resolucao')}>${i.largura && i.altura ? `${i.largura}×${i.altura}` : 'Sem resolução'}</span>
            <span${destaque('tamanho')}>${i.tamanho ? Clio.formatarBytes(i.tamanho) : ''}${data ? ` · ${data}` : ''}</span>
            <span${destaque('origem')}>${i.origem}</span>
            <span class="dup-nome" title="${i.nome.replace(/"/g, '&quot;')}">${i.nome}</span>
          </div>
        </div>`;
      }).join('');
      return `<div class="comp-linha ${g.manter ? 'decidida' : ''}" data-n="${n}">${fichas}
        <div class="dup-motivo"><b>${texto}</b><span>${g.manter ? 'Decidido' : 'Sugestão'}</span></div></div>`;
    }).join('');
    const modal = Clio.modal.abrir(`
      <div class="modal-topo">
        <h2>Duplicatas <span class="contador" style="--cor:#e9a35f">${Clio.formatarNumero(this.grupos.length)}</span>
          <span class="info" title="# Duplicatas\nArquivos idênticos ou a mesma foto recomprimida. Clique numa linha para trocar a que fica. A sugestão segue esta ordem:\n- 1º: maior resolução\n- 2º: origem (Steam, depois Google Fotos)\n- 3º: arquivo maior">ⓘ</span></h2>
        <button class="fechar" data-fechar title="Fechar\nAtalho: Esc.">×</button>
      </div>
      <div class="modal-corpo"><div class="comp-lista">${linhas}</div></div>
      <div class="modal-rodape">
        ${seletor}
        <span class="espaco">${Clio.formatarNumero(this.decididos())} de ${Clio.formatarNumero(this.grupos.length)} decididos</span>
        <button class="bt" id="comp-um-a-um">Um a um</button>
        <button class="bt principal" id="comp-aceitar">${this.origem ? `Manter ${this.origem}` : 'Aceitar sugestões'}</button>
      </div>`, 'grande');
    modal.querySelectorAll('[data-origem]').forEach((b) => b.addEventListener('click', () => {
      const topo = Clio.$('modal').querySelector('.modal-corpo').scrollTop;
      this.origem = b.dataset.origem || null;   // Doherty: a lista muda na hora, nada é gravado ainda
      this.lista();
      Clio.$('modal').querySelector('.modal-corpo').scrollTop = topo;
    }));
    modal.querySelectorAll('[data-fechar]').forEach((b) => b.addEventListener('click', () => this.fechar()));
    modal.querySelectorAll('.comp-linha').forEach((l) => l.addEventListener('click', () => this.irPara(Number(l.dataset.n))));
    Clio.$('comp-um-a-um').addEventListener('click', () => this.irPara(this.proximoPendente(0)));
    Clio.$('comp-aceitar').addEventListener('click', async (e) => {
      e.currentTarget.disabled = true;
      e.currentTarget.textContent = 'Aceitando...';
      await Clio.api(`/api/revisao/${this.tipo}/aceitar-sugestoes`, { method: 'POST', body: { origem: this.origem } });
      this.grupos = (await Clio.api(`/api/revisao/${this.tipo}`)).grupos;
      this.final();
    });
  },

  // --- comparação: foto grande + fileira do grupo ---------------------------
  /* Pedido do usuário (2026-11-14): "mostrar a imagem selecionada em tamanho
     maior". Como o seletor de rajadas do Google Fotos: a foto em foco grande
     no alto, o grupo numa fileira embaixo. */
  irPara(n) {
    if (n >= this.grupos.length) { this.final(); return; }
    this.indice = Math.max(0, n);
    const grupo = this.grupos[this.indice];
    this.manter = new Set(grupo.manter || grupo.sugeridas);
    this.mexeu = !!grupo.manter;   // decidido antes: a sugestão por olhos não muda nada
    this.foco = Math.max(0, grupo.itens.findIndex((i) => this.manter.has(i.id)));
    const cartoes = grupo.itens.map((item, k) => `
      <div class="comp-cartao" data-id="${item.id}" data-k="${k}">
        <div class="comp-foto"><img src="/api/miniatura/${item.id}${this.v(item.id)}" alt="" loading="lazy"></div>
        <span class="comp-num">${k + 1}</span>
        <span class="comp-sugerida" title="Sugestão da CLIO" hidden>★</span>
        <span class="comp-olho" title="Olho fechado\nAlguém saiu de olho fechado." hidden></span>
        <button class="comp-selo" title="Manter ou excluir\nAtalho: ${k + 1}."></button>
      </div>`).join('');
    const pct = Math.floor((this.decididos() / this.grupos.length) * 100);
    const totais = this.totais();
    const modal = Clio.modal.abrir(`
      <div class="modal-topo">
        <h2>${this.nomes[this.tipo]} · Grupo ${Clio.formatarNumero(this.indice + 1)} de ${Clio.formatarNumero(this.grupos.length)}
          <span class="info" title="# Quase iguais\nA ★ é a sugestão: olhos abertos, boa luz e nitidez, nessa ordem. O mouse na foto abre a lupa.\n- Clique ou Espaço: manter ou excluir\n- ← →: andar pelo grupo\n- 1 a 9: marcar direto\n- Enter: confirmar\n- Delete: excluir o grupo inteiro\n- M: manter o grupo inteiro\n- R ou Shift+R: girar para a direita ou esquerda\n- F: ampliar\n- Backspace: voltar um grupo\n- PageDown: pular o grupo\n- Esc: sair e guardar">ⓘ</span></h2>
        <span class="comp-totais" title="Totais\nSoma dos grupos já decididos.">Manter <b>${Clio.formatarNumero(totais.manter)}</b> · Excluir <b>${Clio.formatarNumero(totais.excluir)}</b></span>
        <span class="andamento-pct">${pct}%</span>
        <button class="fechar comp-ampliar" id="comp-ampliar"></button>
        <button class="fechar" data-fechar title="Sair\nGuarda o que você decidiu. Atalho: Esc.">×</button>
      </div>
      <div class="modal-corpo comp-palco">
        <div class="comp-foco" id="comp-foco" title="Manter ou excluir\nClique na foto. Atalho: Espaço.">
          <img id="comp-foco-img" alt="">
          <div class="comp-lupa" id="comp-lupa" hidden></div>
          <span class="comp-selo grande" id="comp-foco-selo"></span>
          <div class="comp-girar">
            <button class="bt" id="comp-girar-esq" title="Girar para a esquerda\nAtalho: Shift+R.">↺</button>
            <button class="bt" id="comp-girar-dir" title="Girar para a direita\nAtalho: R.">↻</button>
            <button class="bt" id="comp-pasta" title="Mostrar na pasta">📂</button>
          </div>
          <div class="comp-foco-info"><span id="comp-foco-meta"></span><span class="comp-olho-texto" id="comp-foco-olho"></span></div>
        </div>
        <div class="comp-fita">${cartoes}</div>
      </div>
      <div class="modal-rodape">
        <button class="bt perigo" id="comp-todas" title="Excluir todas\nExclui o grupo inteiro e vai para o próximo. Atalho: Delete.">Excluir todas</button>
        <button class="bt" id="comp-manter-todas" title="Manter todas\nMantém o grupo inteiro e vai para o próximo. Atalho: M.">Manter todas</button>
        <button class="bt principal" id="comp-confirmar" title="Confirmar\nGuarda a escolha e vai para o próximo grupo. Atalho: Enter.">Confirmar</button>
        <span class="espaco" id="comp-conta"></span>
        <button class="bt" id="comp-voltar" ${this.indice === 0 ? 'disabled' : ''} title="Voltar\nVolta ao grupo anterior. Atalho: Backspace.">Voltar</button>
        <button class="bt" id="comp-pular" title="Pular\nVai ao próximo grupo sem decidir. Atalho: PageDown.">Pular</button>
        <button class="bt" id="comp-parar" title="Finalizar\nPara aqui e abre o resumo, para excluir as marcadas até agora. O resto continua depois.">Finalizar</button>
      </div>`, 'grande');
    modal.querySelectorAll('[data-fechar]').forEach((b) => b.addEventListener('click', () => this.fechar()));
    this.pintarAmpliado();
    Clio.$('comp-ampliar').addEventListener('click', () => this.alternarAmpliado());
    modal.querySelectorAll('.comp-cartao').forEach((c) => {
      c.addEventListener('click', () => this.focar(Number(c.dataset.k)));
      c.querySelector('.comp-selo').addEventListener('click', (e) => { e.stopPropagation(); this.alternar(Number(c.dataset.id)); });
    });
    Clio.$('comp-foco').addEventListener('click', () => this.alternar(grupo.itens[this.foco].id));
    Clio.$('comp-foco').addEventListener('mousemove', (e) => this.moverLupa(e));
    Clio.$('comp-foco').addEventListener('mouseleave', () => { Clio.$('comp-lupa').hidden = true; });
    Clio.$('comp-voltar').addEventListener('click', () => this.irPara(this.indice - 1));
    Clio.$('comp-pular').addEventListener('click', () => this.irPara(this.indice + 1));
    Clio.$('comp-confirmar').addEventListener('click', () => this.confirmar());
    Clio.$('comp-todas').addEventListener('click', () => this.descartarTodas());
    Clio.$('comp-manter-todas').addEventListener('click', () => this.manterTodas());
    Clio.$('comp-girar-esq').addEventListener('click', (e) => { e.stopPropagation(); this.girar(false); });
    Clio.$('comp-girar-dir').addEventListener('click', (e) => { e.stopPropagation(); this.girar(true); });
    Clio.$('comp-pasta').addEventListener('click', (e) => {
      e.stopPropagation();
      Clio.mostrarNaPasta(this.grupos[this.indice].itens[this.foco].id);
    });
    Clio.$('comp-parar').addEventListener('click', () => this.final());   // pedido do usuário: "parar por hora e descartar as marcadas"
    this.focar(this.foco);
    this.carregarOlhos(this.indice);
    this.preCarregar(this.indice + 1);
  },

  focar(k) {
    const grupo = this.grupos[this.indice];
    this.foco = (k + grupo.itens.length) % grupo.itens.length;
    const item = grupo.itens[this.foco];
    Clio.$('comp-foco-img').src = `/api/previa/${item.id}${this.v(item.id)}`;
    // Lupa: o original (nítido) por cima da prévia, que aparece enquanto ele carrega.
    const v = this.v(item.id);
    Clio.$('comp-lupa').style.backgroundImage = `url(/api/original/${item.id}${v}), url(/api/previa/${item.id}${v})`;
    Clio.$('comp-lupa').hidden = true;
    Clio.$('comp-foco-meta').textContent = `${this.foco + 1} de ${grupo.itens.length} · ${this.descricao(item)}`;
    document.querySelectorAll('.comp-cartao').forEach((c) => c.classList.toggle('focado', Number(c.dataset.k) === this.foco));
    const cartao = document.querySelector(`.comp-cartao[data-k="${this.foco}"]`);
    if (cartao) cartao.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    this.pintar();
  },

  /* Lupa (pedido do usuário: "aquele efeito de lupa, ao passar o mouse a parte
     da imagem dá um zoom"; depois "zoom maior, e retangular"): um retângulo que segue o mouse sobre a foto grande
     e mostra aquele ponto ampliado ZOOM_LUPA vezes. */
  moverLupa(e) {
    const ZOOM_LUPA = 4;
    const lupa = Clio.$('comp-lupa');
    const foto = Clio.$('comp-foco-img').getBoundingClientRect();
    const palco = Clio.$('comp-foco').getBoundingClientRect();
    const x = e.clientX - foto.left;
    const y = e.clientY - foto.top;
    if (x < 0 || y < 0 || x > foto.width || y > foto.height) { lupa.hidden = true; return; }
    const larg = lupa.offsetWidth || 420;
    const alt = lupa.offsetHeight || 280;
    lupa.hidden = false;
    lupa.style.left = `${e.clientX - palco.left}px`;
    lupa.style.top = `${e.clientY - palco.top}px`;
    const largura = foto.width * ZOOM_LUPA;
    const altura = foto.height * ZOOM_LUPA;
    lupa.style.backgroundSize = `${largura}px ${altura}px, ${largura}px ${altura}px`;
    const pos = `${larg / 2 - x * ZOOM_LUPA}px ${alt / 2 - y * ZOOM_LUPA}px`;
    lupa.style.backgroundPosition = `${pos}, ${pos}`;
  },

  /* Olhos fechados do grupo (e do próximo, em segundo plano). Grupo ainda não
     mexido: a sugestão passa a preferir todo mundo de olho aberto. */
  async carregarOlhos(indice) {
    const grupo = this.grupos[indice];
    if (!grupo || grupo.olhosCarregados) return;
    try {
      const { olhos } = await Clio.api(`/api/olhos?ids=${grupo.itens.map((i) => i.id).join(',')}`);
      for (const item of grupo.itens) item.olhos = olhos[item.id] || null;
      grupo.olhosCarregados = true;
      const comRosto = grupo.itens.filter((i) => i.olhos && i.olhos.rostos);
      if (comRosto.length && !grupo.manter) {
        const nota = (i) => [i.olhos && i.olhos.rostos ? i.olhos.fechados : 99, i.mal_exposta ? 1 : 0, -(i.nitidez || 0)];
        const melhor = [...grupo.itens].sort((a, b) => {
          const [x, y] = [nota(a), nota(b)];
          return x[0] - y[0] || x[1] - y[1] || x[2] - y[2];
        })[0];
        grupo.sugeridas = [melhor.id];
        if (indice === this.indice && !this.mexeu) {
          this.manter = new Set([melhor.id]);
          this.focar(grupo.itens.indexOf(melhor));
        }
      }
    } catch { /* sem detector: segue só com a nitidez */ }
    if (indice === this.indice) {
      this.pintar();
      this.carregarOlhos(indice + 1);   // adianta o próximo grupo
    }
  },

  descricao(item) {
    const partes = [];
    if (item.largura && item.altura) partes.push(`${item.largura}×${item.altura}`);
    if (item.tamanho) partes.push(Clio.formatarBytes(item.tamanho));
    if (item.nitidez) partes.push(`nitidez ${Math.round(item.nitidez)}`);
    if (item.data_foto) partes.push(new Date(item.data_foto * 1000).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'medium' }));
    partes.push(item.origem);
    return partes.join(' · ');
  },

  alternar(id) {
    this.mexeu = true;
    if (this.manter.has(id)) {
      this.manter.delete(id);   // pode ficar sem nenhuma: o grupo inteiro vai para Descartadas
    } else {
      this.manter.add(id);
    }
    this.pintar();
  },

  pintar() {
    const grupo = this.grupos[this.indice];
    document.querySelectorAll('.comp-cartao').forEach((c) => {
      const item = grupo.itens[Number(c.dataset.k)];
      const mantida = this.manter.has(item.id);
      c.classList.toggle('manter', mantida);
      c.classList.toggle('descartar', !mantida);
      c.querySelector('.comp-selo').textContent = mantida ? 'Manter' : 'Excluir';
      c.querySelector('.comp-sugerida').hidden = !grupo.sugeridas.includes(item.id);
      const olho = c.querySelector('.comp-olho');
      olho.hidden = !(item.olhos && item.olhos.fechados);
      olho.textContent = item.olhos && item.olhos.fechados > 1 ? `◡ ${item.olhos.fechados}` : '◡';
    });
    const focado = grupo.itens[this.foco];
    if (focado) {
      const mantida = this.manter.has(focado.id);
      const selo = Clio.$('comp-foco-selo');
      selo.textContent = mantida ? 'Manter' : 'Excluir';
      selo.classList.toggle('manter', mantida);
      Clio.$('comp-foco').classList.toggle('descartar', !mantida);
      const o = focado.olhos;
      const avisos = [];
      if (o && o.fechados) avisos.push(o.fechados > 1 ? `${o.fechados} pessoas de olho fechado` : 'Olho fechado');
      if (focado.mal_exposta) avisos.push('Escura ou estourada');
      Clio.$('comp-foco-olho').textContent = avisos.join(' · ');
    }
    const descartar = grupo.itens.length - this.manter.size;
    Clio.$('comp-conta').textContent = this.manter.size
      ? `Mantém ${this.manter.size} · exclui ${descartar}` : `Exclui todas as ${descartar}`;
  },

  preCarregar(n) {
    const grupo = this.grupos[n];
    if (grupo) for (const item of grupo.itens) new Image().src = `/api/previa/${item.id}`;
    const atual = this.grupos[this.indice];   // as outras fotos grandes do grupo atual
    if (atual) for (const item of atual.itens) new Image().src = `/api/previa/${item.id}`;
  },

  confirmar() {
    // Doherty: avança na hora e salva em segundo plano; se falhar, desfaz a marca.
    const grupo = this.grupos[this.indice];
    const anterior = grupo.manter;
    const manter = [...this.manter];
    grupo.manter = manter;
    Clio.api(`/api/revisao/${this.tipo}/decidir`, { method: 'POST', body: { chave: grupo.chave, manter } })
      .catch((erro) => { grupo.manter = anterior; Clio.aviso(`Não salvou: ${erro.message}`, 'erro'); });
    const seguinte = this.proximoPendente(this.indice + 1);
    this.irPara(seguinte < this.grupos.length ? seguinte : this.proximoPendente(0));
  },

  /* O grupo inteiro vai para Descartadas (dá para voltar com ← ou desfazer depois). */
  descartarTodas() {
    this.manter.clear();
    this.pintar();
    this.confirmar();
  },

  /* Gira a foto em foco 90° no próprio arquivo (pedido do usuário,
     2026-11-16: "coloca uma opção para girar fotos 90 graus"). */
  async girar(horario) {
    const grupo = this.grupos[this.indice];
    const item = grupo.itens[this.foco];
    const img = Clio.$('comp-foco-img');
    img.style.transition = 'transform .2s';
    img.style.transform = `rotate(${horario ? 90 : -90}deg)`;   // retorno na hora; o arquivo gira no servidor
    try {
      await Clio.api(`/api/girar/${item.id}`, { method: 'POST', body: { horario } });
      this.versao[item.id] = Date.now();
      [item.largura, item.altura] = [item.altura, item.largura];
      const cartao = document.querySelector(`.comp-cartao[data-id="${item.id}"] img`);
      if (cartao) cartao.src = `/api/miniatura/${item.id}${this.v(item.id)}`;
      if (this.grupos[this.indice] === grupo && grupo.itens[this.foco] === item) {
        img.addEventListener('load', () => { img.style.transition = ''; img.style.transform = ''; }, { once: true });
        this.focar(this.foco);
      }
    } catch (erro) {
      img.style.transform = '';
      Clio.aviso(`Não girou: ${erro.message}`, 'erro');
    }
  },

  /* O grupo inteiro fica (pedido do usuário, 2026-11-16: "deveria ter um
     manter todas ao lado do descartar todas"). */
  manterTodas() {
    this.manter = new Set(this.grupos[this.indice].itens.map((i) => i.id));
    this.pintar();
    this.confirmar();
  },

  /* Ampliar: a comparação ocupa a janela inteira (pedido do usuário: "deixa
     ser possível maximizar a janela também p ver ainda melhor"). Fica
     lembrado entre os grupos e as aberturas; F alterna, como em players. */
  ampliado() {
    try { return localStorage.getItem('clio.comparar.ampliado') === '1'; } catch { return false; }
  },

  alternarAmpliado() {
    try { localStorage.setItem('clio.comparar.ampliado', this.ampliado() ? '0' : '1'); } catch { /* sem armazenamento */ }
    this.pintarAmpliado();
  },

  pintarAmpliado() {
    const sim = this.ampliado();
    Clio.$('modal').classList.toggle('cheia', sim);
    const botao = Clio.$('comp-ampliar');
    if (!botao) return;
    botao.textContent = sim ? '⤡' : '⤢';
    botao.title = sim ? 'Reduzir\nAtalho: F.' : 'Ampliar\nAtalho: F.';
  },

  teclado(e) {
    if (!this.ativo || !Clio.modal.aberto() || !document.querySelector('.comp-fita')) return false;
    if (e.key === 'Enter') this.confirmar();
    else if (e.key === 'Delete') this.descartarTodas();
    else if (e.key === 'm' || e.key === 'M') this.manterTodas();
    else if (e.key === 'r' || e.key === 'R') this.girar(!e.shiftKey);
    else if (e.key === 'ArrowLeft') this.focar(this.foco - 1);
    else if (e.key === 'ArrowRight') this.focar(this.foco + 1);
    else if (e.key === ' ' || e.code === 'Space') this.alternar(this.grupos[this.indice].itens[this.foco].id);
    else if (e.key === 'Backspace') { if (this.indice > 0) this.irPara(this.indice - 1); }
    else if (e.key === 'PageDown') this.irPara(this.indice + 1);
    else if (e.key === 'f' || e.key === 'F') this.alternarAmpliado();
    else if (/^[1-9]$/.test(e.key)) {
      const item = this.grupos[this.indice].itens[Number(e.key) - 1];
      if (item) this.alternar(item.id);
    } else return false;
    e.preventDefault();
    return true;
  },

  // --- fim (pico e fim: o resultado da revisão) ---------------------------
  async final() {
    const r = await Clio.api('/api/revisao-resumo');
    const faltam = (r.duplicatas.grupos - r.duplicatas.decididos) + (r.quase_iguais.grupos - r.quase_iguais.decididos);
    const modal = Clio.modal.abrir(`
      <div class="modal-topo">
        <h2>${faltam ? 'Revisão em andamento' : 'Revisão concluída'}</h2>
        <button class="fechar" data-fechar>×</button>
      </div>
      <div class="modal-corpo comp-fim">
        <div class="comp-fim-numero">${Clio.formatarNumero(r.descartar)}</div>
        <div>para excluir · ${Clio.formatarBytes(r.bytes)} liberados</div>
        <div class="comp-fim-detalhe">
          Duplicatas ${Clio.formatarNumero(r.duplicatas.decididos)}/${Clio.formatarNumero(r.duplicatas.grupos)} · Quase iguais ${Clio.formatarNumero(r.quase_iguais.decididos)}/${Clio.formatarNumero(r.quase_iguais.grupos)}
          ${r.sobras ? `· ${Clio.formatarNumero(r.sobras)} cópias de álbum
            <span class="info" title="# Cópias de álbum\nCópias, nas pastas de álbum do Takeout, de fotos que você já excluiu. Saem junto para não voltarem à revisão.">ⓘ</span>` : ''}
          <span class="info" title="# Excluídas\nVão para Fotos\\Clio\\Descartadas, e o Desfazer volta o último lote. O espaço só é liberado quando você apagar essa pasta.">ⓘ</span>
        </div>
      </div>
      <div class="modal-rodape">
        ${faltam ? `<button class="bt" id="comp-continuar">Continuar (${faltam})</button>` : ''}
        <button class="bt" data-fechar>Depois</button>
        <button class="bt principal" id="comp-aplicar" ${r.descartar ? '' : 'disabled'}>Excluir</button>
      </div>`, 'pequeno');
    modal.querySelectorAll('[data-fechar]').forEach((b) => b.addEventListener('click', () => this.fechar()));
    const continuar = Clio.$('comp-continuar');
    if (continuar) continuar.addEventListener('click', async () => {
      const tipo = r.quase_iguais.decididos < r.quase_iguais.grupos ? 'quase_iguais' : 'duplicatas';
      await this.abrir(tipo);
    });
    Clio.$('comp-aplicar').addEventListener('click', async () => {
      // Prints da Steam saem também da Steam Cloud, pela HESTIA (pedido do usuário, 2026-11-16).
      let nuvem = false;
      let steam = '';
      if (r.steam) {
        nuvem = await Clio.api('/api/nuvem').then((e) => e.disponivel, () => false);
        steam = nuvem
          ? ` ${Clio.formatarNumero(r.steam)} prints da Steam saem também da Steam Cloud; isso o Desfazer não volta.`
          : ` A HESTIA está desligada: ${Clio.formatarNumero(r.steam)} prints continuam na Steam Cloud.`;
      }
      const ok = await Clio.confirmar({
        titulo: `Excluir ${Clio.formatarNumero(r.descartar)} fotos?`,
        texto: `Elas saem da biblioteca e vão para Fotos\\Clio\\Descartadas (${Clio.formatarBytes(r.bytes)}). O Desfazer volta este lote.${steam}`,
        botao: 'Excluir',
      });
      if (!ok) { await this.final(); return; }
      this.ativo = false;
      try {
        await Clio.api('/api/revisao-aplicar', { method: 'POST' });
        await Clio.app.acompanharOrganizar('Excluindo');
        Clio.googleFotos.atualizarBotao();   // as do Google agora podem sair de lá
        if (nuvem) Clio.aviso('Apagando os prints da Steam Cloud', 'ok');
      } catch (erro) {
        Clio.aviso(erro.message, 'erro');
      }
    });
  },
};
