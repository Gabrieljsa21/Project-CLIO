/* Navegador de coleções: Coleções → Coleção → Ano → fotos, com o filtro de
   pessoa valendo em todos os níveis. Coleção de evento que se repete (RDPA)
   mostra os eventos sugeridos pela turma para confirmar. Clicar numa foto
   abre a visualização ampliada (← → navegam, Esc fecha). */
Clio.colecoes = {
  caminho: [],        // [] | [coleção] | [coleção, ano]
  info: {},
  ampliada: null,     // {lista, indice} enquanto a foto ampliada está aberta

  ano: (item) => (item.data_foto ? new Date(item.data_foto * 1000).getFullYear() : null),

  /* {coleção: [itens]} a partir dos itens visíveis (filtro de pessoa aplicado). */
  agrupar() {
    const grupos = {};
    for (const item of Clio.visiveis()) for (const c of item.colecoes || []) (grupos[c] ||= []).push(item);
    return grupos;
  },

  async abrir() {
    if (Clio.demo || !Clio.itens.length) { Clio.aviso('Escolha a biblioteca primeiro'); return; }
    try { this.info = (await Clio.api('/api/colecoes')).colecoes; } catch { this.info = {}; }
    this.caminho = [];
    this.desenhar();
  },

  ir(caminho) { this.caminho = caminho; this.desenhar(); },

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
    if (this.caminho[0]) partes.push(`<a data-nivel="1">${this.caminho[0]}</a>`);
    if (this.caminho[1]) partes.push(`<span>${this.caminho[1]}</span>`);
    const pessoa = Clio.filtro.pessoa ? `<span class="col-pessoa">· ${Clio.filtro.pessoa}</span>` : '';
    return partes.join('<i>›</i>') + pessoa;
  },

  async desenhar() {
    const grupos = this.agrupar();
    let corpo = '';
    const [colecao, ano] = this.caminho;
    if (!colecao) {
      const nomes = Object.keys(grupos).sort((a, b) => grupos[b].length - grupos[a].length);
      corpo = nomes.length ? `<div class="col-grade">${nomes.map((n) => this.ladrilho(n, grupos[n],
        `${Clio.formatarNumero(grupos[n].length)} fotos · ${this.faixaAnos(grupos[n])}`, 'colecao')).join('')}</div>`
        : '<p class="col-vazio">Nenhuma coleção com fotos desta pessoa.</p>';
    } else if (!ano) {
      const itens = grupos[colecao] || [];
      const porAno = {};
      for (const item of itens) (porAno[this.ano(item) || 'Sem data'] ||= []).push(item);
      const anos = Object.keys(porAno).sort().reverse();
      corpo = `<div class="col-grade">${anos.map((a) => this.ladrilho(a, porAno[a],
        `${Clio.formatarNumero(porAno[a].length)} fotos`, 'ano')).join('')}</div>`;
      if ((this.info[colecao] || {}).recorrente) corpo += '<div id="col-sugestoes"></div>';
    } else {
      const itens = (grupos[colecao] || []).filter((i) => String(this.ano(i) || 'Sem data') === String(ano));
      this.listaAtual = itens;
      corpo = `<div class="grade">${itens.map((i, n) => `
        <div class="miniatura" data-n="${n}" title="${i.nome}">${i.miniatura ? `<img src="/api/miniatura/${i.id}" loading="lazy" alt="">` : `<div class="falso"></div>`}</div>`).join('')}</div>`;
    }
    const lugar = colecao && (this.info[colecao] || {}).pelo_lugar
      ? `<span class="info" title="Esta coleção também reúne as fotos tiradas no mesmo lugar (${this.info[colecao].pelo_lugar} além do álbum).">ⓘ</span>` : '';
    const modal = Clio.modal.abrir(`
      <div class="modal-topo">
        <h2 class="col-migalhas">${this.migalhas()} ${lugar}</h2>
        <button class="fechar" data-fechar title="Fechar (Esc)">×</button>
      </div>
      <div class="modal-corpo">${corpo}</div>`, 'grande');
    modal.querySelectorAll('[data-nivel]').forEach((a) => a.addEventListener('click', () =>
      this.ir(this.caminho.slice(0, Number(a.dataset.nivel)))));
    modal.querySelectorAll('.col-ladrilho').forEach((l) => l.addEventListener('click', () =>
      this.ir([...this.caminho, l.dataset.chave])));
    modal.querySelectorAll('.grade .miniatura').forEach((m) => m.addEventListener('click', () =>
      this.ampliar(this.listaAtual, Number(m.dataset.n))));
    if (colecao && !ano && (this.info[colecao] || {}).recorrente) this.sugestoes(colecao);
  },

  ladrilho(chave, itens, legenda, tipo) {
    return `<div class="col-ladrilho ${tipo}" data-chave="${chave}">
      <div class="col-capa">${this.capa(itens)}</div>
      <div class="col-texto"><strong>${chave}</strong><small>${legenda}</small></div></div>`;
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
        <span class="info" title="Dias de outros anos em que 3 ou mais pessoas que aparecem nas fotos de ${colecao} estão juntas. Confirme para o dia inteiro entrar na coleção.">ⓘ</span></h3>
      ${eventos.map((e, n) => `
        <div class="col-evento" data-n="${n}">
          <div class="col-evento-topo">
            <strong>${e.dias.length > 1 ? `${data(e.dias[0])} a ${data(e.dias[e.dias.length - 1])}` : data(e.dias[0])}</strong>
            <small>${e.fotos} fotos · ${e.turma.length} da turma <span class="info" title="${e.turma.join(', ')}">ⓘ</span></small>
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
  ampliar(lista, indice) {
    this.ampliada = { lista, indice };
    let camada = Clio.$('ampliada');
    if (!camada) {
      camada = document.createElement('div');
      camada.id = 'ampliada';
      camada.className = 'ampliada';
      camada.innerHTML = '<img alt=""><div class="ampliada-legenda"></div><button class="fechar">×</button>';
      camada.addEventListener('click', (e) => { if (e.target === camada || e.target.classList.contains('fechar')) this.fecharAmpliada(); });
      document.body.appendChild(camada);
    }
    const item = lista[indice];
    camada.querySelector('img').src = item.tipo === 'foto' ? `/api/previa/${item.id}` : `/api/miniatura/${item.id}`;
    const quando = item.data_foto ? new Date(item.data_foto * 1000).toLocaleString('pt-BR', { dateStyle: 'medium', timeStyle: 'short' }) : '';
    camada.querySelector('.ampliada-legenda').textContent =
      [`${indice + 1} de ${lista.length}`, quando, (item.pessoas || []).join(', ')].filter(Boolean).join(' · ');
    camada.hidden = false;
    const proxima = lista[indice + 1];
    if (proxima && proxima.tipo === 'foto') new Image().src = `/api/previa/${proxima.id}`;
  },

  fecharAmpliada() {
    this.ampliada = null;
    const camada = Clio.$('ampliada');
    if (camada) camada.hidden = true;
  },

  teclado(e) {
    if (!this.ampliada) return false;
    const { lista, indice } = this.ampliada;
    if (e.key === 'Escape') this.fecharAmpliada();
    else if (e.key === 'ArrowRight' && indice < lista.length - 1) this.ampliar(lista, indice + 1);
    else if (e.key === 'ArrowLeft' && indice > 0) this.ampliar(lista, indice - 1);
    else return false;
    e.preventDefault();
    return true;
  },
};
