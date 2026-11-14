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
    if (!this.grupos.length) { Clio.aviso('Nada para revisar aqui', 'ok'); return; }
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

  // --- lista (duplicatas) -------------------------------------------------
  lista() {
    const linhas = this.grupos.map((g, n) => {
      const manter = new Set(g.manter || g.sugeridas);
      const miniaturas = g.itens.map((i) => `
        <div class="comp-mini ${manter.has(i.id) ? 'manter' : 'descartar'}">
          ${i.miniatura ? `<img src="/api/miniatura/${i.id}" loading="lazy" alt="">` : '<div class="falso"></div>'}
          <span>${i.origem}</span>
        </div>`).join('');
      return `<div class="comp-linha ${g.manter ? 'decidida' : ''}" data-n="${n}">${miniaturas}
        <span class="comp-estado">${g.manter ? 'Decidido' : 'Sugestão'}</span></div>`;
    }).join('');
    const modal = Clio.modal.abrir(`
      <div class="modal-topo">
        <h2>Duplicatas <span class="contador" style="--cor:#e9a35f">${Clio.formatarNumero(this.grupos.length)}</span>
          <span class="info" title="Arquivos idênticos, byte a byte. A sugestão mantém a cópia do Google Fotos, que traz data, GPS e pessoas no .json. Clique numa linha para escolher outra.">ⓘ</span></h2>
        <button class="fechar" data-fechar title="Fechar (Esc)">×</button>
      </div>
      <div class="modal-corpo"><div class="comp-lista">${linhas}</div></div>
      <div class="modal-rodape">
        <span class="espaco">${this.decididos()} de ${this.grupos.length} decididos</span>
        <button class="bt" id="comp-um-a-um">Um a um</button>
        <button class="bt principal" id="comp-aceitar">Aceitar sugestões</button>
      </div>`, 'grande');
    modal.querySelectorAll('[data-fechar]').forEach((b) => b.addEventListener('click', () => this.fechar()));
    modal.querySelectorAll('.comp-linha').forEach((l) => l.addEventListener('click', () => this.irPara(Number(l.dataset.n))));
    Clio.$('comp-um-a-um').addEventListener('click', () => this.irPara(this.proximoPendente(0)));
    Clio.$('comp-aceitar').addEventListener('click', async (e) => {
      e.currentTarget.disabled = true;
      e.currentTarget.textContent = 'Aceitando...';
      await Clio.api(`/api/revisao/${this.tipo}/aceitar-sugestoes`, { method: 'POST' });
      this.grupos = (await Clio.api(`/api/revisao/${this.tipo}`)).grupos;
      this.final();
    });
  },

  // --- comparação lado a lado ---------------------------------------------
  irPara(n) {
    if (n >= this.grupos.length) { this.final(); return; }
    this.indice = Math.max(0, n);
    const grupo = this.grupos[this.indice];
    this.manter = new Set(grupo.manter || grupo.sugeridas);
    const tamanho = grupo.itens.length <= 2 ? 'g2' : grupo.itens.length <= 4 ? 'g4' : 'gN';
    const cartoes = grupo.itens.map((item, k) => `
      <div class="comp-cartao" data-id="${item.id}">
        <div class="comp-foto"><img src="/api/previa/${item.id}" alt=""></div>
        <div class="comp-rodape">
          <span class="comp-num">${k + 1}</span>
          <span class="comp-meta">${this.descricao(item)}</span>
          ${grupo.sugeridas.includes(item.id) ? '<span class="comp-sugerida" title="Sugestão da Clio">★</span>' : ''}
        </div>
        <span class="comp-selo"></span>
      </div>`).join('');
    const pct = Math.floor((this.decididos() / this.grupos.length) * 100);
    const modal = Clio.modal.abrir(`
      <div class="modal-topo">
        <h2>${this.nomes[this.tipo]} · Grupo ${this.indice + 1} de ${this.grupos.length}
          <span class="info" title="Clique (ou 1 a 9) para manter ou descartar; dá para manter mais de uma ou nenhuma. Enter confirma, Delete descarta o grupo inteiro, ← volta, → pula, Esc sai e guarda o que já decidiu. A ★ é a sugestão da Clio (a mais nítida).">ⓘ</span></h2>
        <span class="andamento-pct">${pct}%</span>
        <button class="fechar" data-fechar title="Sair (Esc)">×</button>
      </div>
      <div class="modal-corpo"><div class="comp-grade ${tamanho}">${cartoes}</div></div>
      <div class="modal-rodape">
        <button class="bt perigo" id="comp-todas" title="Descarta o grupo inteiro e vai para o próximo (Delete)">Descartar todas</button>
        <span class="espaco" id="comp-conta"></span>
        <button class="bt" id="comp-voltar" ${this.indice === 0 ? 'disabled' : ''}>Voltar</button>
        <button class="bt" id="comp-pular">Pular</button>
        <button class="bt principal" id="comp-confirmar">Confirmar</button>
      </div>`, 'grande');
    modal.querySelectorAll('[data-fechar]').forEach((b) => b.addEventListener('click', () => this.fechar()));
    modal.querySelectorAll('.comp-cartao').forEach((c) => c.addEventListener('click', () => this.alternar(Number(c.dataset.id))));
    Clio.$('comp-voltar').addEventListener('click', () => this.irPara(this.indice - 1));
    Clio.$('comp-pular').addEventListener('click', () => this.irPara(this.indice + 1));
    Clio.$('comp-confirmar').addEventListener('click', () => this.confirmar());
    Clio.$('comp-todas').addEventListener('click', () => this.descartarTodas());
    this.pintar();
    this.preCarregar(this.indice + 1);
  },

  descricao(item) {
    const partes = [];
    if (item.largura && item.altura) partes.push(`${item.largura}×${item.altura}`);
    if (item.tamanho) partes.push(item.tamanho >= 1e6 ? `${(item.tamanho / 1e6).toFixed(1).replace('.', ',')} MB` : `${Math.round(item.tamanho / 1e3)} KB`);
    if (item.nitidez) partes.push(`nitidez ${Math.round(item.nitidez)}`);
    if (item.data_foto) partes.push(new Date(item.data_foto * 1000).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'medium' }));
    partes.push(item.origem);
    return partes.join(' · ');
  },

  alternar(id) {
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
      const mantida = this.manter.has(Number(c.dataset.id));
      c.classList.toggle('manter', mantida);
      c.classList.toggle('descartar', !mantida);
      c.querySelector('.comp-selo').textContent = mantida ? 'Manter' : 'Descartar';
    });
    const descartar = grupo.itens.length - this.manter.size;
    Clio.$('comp-conta').textContent = this.manter.size
      ? `Mantém ${this.manter.size} · descarta ${descartar}` : `Descarta todas as ${descartar}`;
  },

  preCarregar(n) {
    const grupo = this.grupos[n];
    if (grupo) for (const item of grupo.itens) new Image().src = `/api/previa/${item.id}`;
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

  teclado(e) {
    if (!this.ativo || !Clio.modal.aberto() || !document.querySelector('.comp-grade')) return false;
    if (e.key === 'Enter') this.confirmar();
    else if (e.key === 'Delete') this.descartarTodas();
    else if (e.key === 'ArrowLeft' || e.key === 'Backspace') { if (this.indice > 0) this.irPara(this.indice - 1); }
    else if (e.key === 'ArrowRight') this.irPara(this.indice + 1);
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
        <div>para descartar · ${Clio.formatarBytes(r.bytes)} liberados</div>
        <div class="comp-fim-detalhe">
          Duplicatas ${r.duplicatas.decididos}/${r.duplicatas.grupos} · Quase iguais ${r.quase_iguais.decididos}/${r.quase_iguais.grupos}
          <span class="info" title="As descartadas vão para Fotos\\Clio\\Descartadas, com as subpastas de origem. Nada é apagado e o Desfazer volta tudo. Quando tiver certeza, apague essa pasta para liberar o espaço.">ⓘ</span>
        </div>
      </div>
      <div class="modal-rodape">
        ${faltam ? `<button class="bt" id="comp-continuar">Continuar (${faltam})</button>` : ''}
        <button class="bt" data-fechar>Depois</button>
        <button class="bt principal" id="comp-aplicar" ${r.descartar ? '' : 'disabled'}>Mover descartadas</button>
      </div>`, 'pequeno');
    modal.querySelectorAll('[data-fechar]').forEach((b) => b.addEventListener('click', () => this.fechar()));
    const continuar = Clio.$('comp-continuar');
    if (continuar) continuar.addEventListener('click', async () => {
      const tipo = r.quase_iguais.decididos < r.quase_iguais.grupos ? 'quase_iguais' : 'duplicatas';
      await this.abrir(tipo);
    });
    Clio.$('comp-aplicar').addEventListener('click', async () => {
      this.ativo = false;
      Clio.modal.fechar();
      try {
        await Clio.api('/api/revisao-aplicar', { method: 'POST' });
        await Clio.app.acompanharOrganizar('Descartando');
      } catch (erro) {
        Clio.aviso(erro.message, 'erro');
      }
    });
  },
};
