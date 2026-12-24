/* Cards de categoria: contador, mosaico de miniaturas e alvo do voo. */
Clio.cards = {
  porId: {},
  TAM: 26, ESPACO: 3, LINHAS: 2,

  montar() {
    const esquerda = Clio.$('coluna-esquerda');
    const direita = Clio.$('coluna-direita');
    esquerda.innerHTML = '';
    direita.innerHTML = '';
    this.porId = {};
    for (const grupo of Clio.catalogo.grupos) {
      const bloco = document.createElement('section');
      bloco.innerHTML = `<div class="grupo-titulo"><i style="background:${grupo.cor}"></i>${grupo.nome}</div><div class="grupo-cards"></div>`;
      const lista = bloco.querySelector('.grupo-cards');
      for (const cat of Clio.catalogo.categorias.filter((c) => c.grupo === grupo.id)) {
        const card = document.createElement('div');
        card.className = 'card vazio';
        card.style.setProperty('--cor', grupo.cor);
        card.innerHTML = `
          <div class="card-topo">
            <span class="card-nome">${cat.nome}<span class="info" title="# ${cat.nome}\n${cat.info}">ⓘ</span></span>
            <span class="contador">0</span>
          </div>
          <div class="mosaico"></div>`;
        card.addEventListener('click', () => Clio.revisao.abrir(cat.id));
        lista.appendChild(card);
        this.porId[cat.id] = {
          el: card, contador: card.querySelector('.contador'), mosaico: card.querySelector('.mosaico'),
          total: 0, pousados: 0, amostra: 0,
        };
      }
      (grupo.lado === 'direita' ? direita : esquerda).appendChild(bloco);
    }
  },

  colunas(card) {
    const largura = card.mosaico.clientWidth || 120;
    return Math.max(1, Math.floor((largura + this.ESPACO) / (this.TAM + this.ESPACO)));
  },

  limite(card) { return this.colunas(card) * this.LINHAS; },

  zerar() {
    for (const card of Object.values(this.porId)) {
      card.total = 0; card.pousados = 0; card.amostra = 0;
      card.contador.textContent = '0';
      card.mosaico.innerHTML = '';
      card.el.classList.add('vazio');
    }
  },

  /* Prepara a separação: total real e quantos itens da amostra vão voar. */
  preparar(totais, amostra) {
    this.zerar();
    for (const [id, card] of Object.entries(this.porId)) {
      card.total = totais[id] || 0;
      card.amostra = amostra[id] || 0;
    }
  },

  /* Ponto da tela onde a próxima miniatura deve pousar. */
  alvo(categoriaId) {
    const card = this.porId[categoriaId];
    const caixa = card.mosaico.getBoundingClientRect();
    const k = Math.min(card.mosaico.childElementCount, this.limite(card) - 1);
    const cols = this.colunas(card);
    const passo = this.TAM + this.ESPACO;
    return { x: caixa.left + (k % cols) * passo, y: caixa.top + Math.floor(k / cols) * passo, tam: this.TAM };
  },

  pousar(item) {
    const card = this.porId[item.categoria];
    card.pousados += 1;
    card.el.classList.remove('vazio');
    if (card.mosaico.childElementCount < this.limite(card)) card.mosaico.appendChild(Clio.imagem(item));
    const mostrado = card.amostra ? Math.round((card.pousados / card.amostra) * card.total) : card.total;
    card.contador.textContent = Clio.formatarNumero(Math.min(mostrado, card.total));
    card.el.classList.remove('pulso');
    void card.el.offsetWidth;
    card.el.classList.add('pulso');
  },

  /* Estado final sem animação (depois de uma correção ou ao reabrir). */
  preencher(itens) {
    this.zerar();
    const porCategoria = {};
    for (const item of itens) (porCategoria[item.categoria] ||= []).push(item);
    for (const [id, card] of Object.entries(this.porId)) {
      const lista = porCategoria[id] || [];
      card.total = lista.length;
      card.contador.textContent = Clio.formatarNumero(lista.length);
      card.el.classList.toggle('vazio', lista.length === 0);
      for (const item of lista.slice(0, this.limite(card))) card.mosaico.appendChild(Clio.imagem(item));
    }
  },
};
