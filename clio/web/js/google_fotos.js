/* Limpar o Google Fotos: as descartadas que vieram do Google, agrupadas pela
   cópia que continua na biblioteca. O usuário marca e confirma; a extensão
   "CLIO no Google Fotos" (pasta extensao/) manda para a lixeira do Google
   quando o photos.google.com abre. A lixeira do Google guarda por 60 dias. */
Clio.googleFotos = {
  dados: null,
  marcadas: new Set(),
  _timer: null,

  async atualizarBotao() {
    const botao = Clio.$('bt-google');
    if (!botao) return;
    try {
      const d = await Clio.api('/api/google');
      const faltam = d.itens.filter((i) => i.situacao !== 'na_lixeira').length;
      botao.hidden = !faltam;
      botao.querySelector('.contador').textContent = Clio.formatarNumero(faltam);
    } catch { botao.hidden = true; }
  },

  async abrir() {
    Clio.modal.abrir(`
      <div class="modal-topo">
        <h2>Limpar o Google Fotos
          <span class="info" title="Fotos que você descartou na CLIO e que vieram do Google. As marcadas vão para a lixeira do Google Fotos (ficam lá 60 dias) pela extensão CLIO no Google Fotos, quando o site abrir. A CLIO nunca esvazia a lixeira.">ⓘ</span></h2>
        <button class="fechar" data-fechar title="Fechar (Esc)">×</button>
      </div>
      <div class="modal-corpo goo" id="goo-corpo"><small>Lendo as descartadas...</small></div>
      <div class="modal-rodape" id="goo-rodape"></div>`, 'grande');
    await this.carregar(true);
  },

  async carregar(marcarTudo = false) {
    clearTimeout(this._timer);
    try { this.dados = await Clio.api('/api/google'); } catch (erro) {
      if (Clio.$('goo-corpo')) Clio.$('goo-corpo').innerHTML = `<p class="nuvem-erro">${erro.message}</p>`;
      return;
    }
    if (!Clio.$('goo-corpo')) return;
    // Marcadas de início: só as que têm outra cópia na biblioteca. "Sem outra
    // cópia" (quase iguais descartadas) o usuário marca de propósito.
    if (marcarTudo) this.marcadas = new Set(this.dados.itens.filter((i) => (i.situacao === 'pendente' || i.situacao === 'falha')
      && i.fica !== 'Sem outra cópia').map((i) => i.media_key));
    this.desenhar();
    // Enquanto há fila liberada, acompanha o que a extensão faz (Doherty).
    if (this.dados.itens.some((i) => i.situacao === 'liberada')) this._timer = setTimeout(() => this.carregar(), 5000);
    this.atualizarBotao();
  },

  grupos() {
    const ordem = ['Steam', 'Celular', 'Google Fotos', 'Biblioteca', 'Sem outra cópia'];
    const porFica = {};
    for (const item of this.dados.itens) if (item.situacao !== 'na_lixeira') (porFica[item.fica] ||= []).push(item);
    return Object.keys(porFica).sort((a, b) => ordem.indexOf(a) - ordem.indexOf(b)).map((fica) => [fica, porFica[fica]]);
  },

  desenhar() {
    const n = Clio.formatarNumero;
    const d = this.dados;
    const c = d.contagem;
    const liberadas = c.liberada || 0;
    const ext = d.extensao_vista
      ? `<span class="goo-ext ok">Extensão conectada</span>`
      : `<span class="goo-ext">Extensão não vista <span class="info" title="Instale uma vez no Chrome: chrome://extensions → ative o Modo do desenvolvedor → Carregar sem compactação → escolha a pasta ${d.pasta_extensao.replace(/\\/g, '\\\\')}">ⓘ</span></span>`;
    const grupos = this.grupos();
    const corpo = grupos.length ? grupos.map(([fica, itens]) => {
      const todas = itens.every((i) => this.marcadas.has(i.media_key));
      const aviso = fica === 'Sem outra cópia'
        ? ' <span class="info" title="A única outra cópia é a do HD, em Clio\\Descartadas (quase iguais descartadas). Apagar do Google deixa só essa.">ⓘ</span>' : '';
      return `<section class="goo-grupo">
        <label class="goo-titulo"><input type="checkbox" data-grupo="${fica}" ${todas ? 'checked' : ''}>
          Fica em <b>${fica}</b>${aviso} <small>${n(itens.length)}</small></label>
        <div class="grade">${itens.map((i) => `
          <div class="miniatura goo-item ${this.marcadas.has(i.media_key) ? 'marcada' : ''} ${i.situacao}" data-chave="${i.media_key}"
               title="${i.titulo}${i.motivo ? ` · ${i.motivo}` : ''}">
            <img src="/api/google/miniatura?caminho=${encodeURIComponent(i.caminho)}" loading="lazy" alt="">
            ${i.situacao === 'liberada' ? '<span class="goo-selo">Na fila</span>' : i.situacao === 'falha' ? '<span class="goo-selo falha">Falhou</span>' : ''}
          </div>`).join('')}</div></section>`;
    }).join('') : `<p class="goo-vazio">Nada para apagar no Google. ${c.na_lixeira ? `${n(c.na_lixeira)} já estão na lixeira de lá.` : 'Descarte fotos na revisão e use Mover descartadas.'}</p>`;
    Clio.$('goo-corpo').innerHTML = corpo;
    const total = this.marcadas.size;
    Clio.$('goo-rodape').innerHTML = `
      ${ext}
      ${liberadas ? `<button class="bt" id="goo-cancelar" title="Tira da fila o que ainda não foi apagado">Cancelar fila (${n(liberadas)})</button>` : ''}
      <span class="espaco">${c.na_lixeira ? `${n(c.na_lixeira)} na lixeira do Google` : ''}</span>
      <button class="bt" data-fechar>Fechar</button>
      <button class="bt perigo" id="goo-apagar" ${total ? '' : 'disabled'}>${total ? `Apagar ${n(total)} no Google` : 'Nada marcado'}</button>`;
    Clio.$('goo-rodape').querySelector('[data-fechar]').addEventListener('click', () => { clearTimeout(this._timer); Clio.modal.fechar(); });
    if (liberadas) Clio.$('goo-cancelar').addEventListener('click', async () => { await Clio.api('/api/google/cancelar', { method: 'POST' }); this.carregar(); });
    Clio.$('goo-apagar').addEventListener('click', () => this.confirmar());
    Clio.$('goo-corpo').querySelectorAll('.goo-item').forEach((el) => el.addEventListener('click', () => {
      const chave = el.dataset.chave;
      if (this.marcadas.has(chave)) this.marcadas.delete(chave); else this.marcadas.add(chave);
      this.desenhar();
    }));
    Clio.$('goo-corpo').querySelectorAll('[data-grupo]').forEach((caixa) => caixa.addEventListener('change', () => {
      const itens = (this.grupos().find(([f]) => f === caixa.dataset.grupo) || [null, []])[1];
      for (const i of itens) if (caixa.checked) this.marcadas.add(i.media_key); else this.marcadas.delete(i.media_key);
      this.desenhar();
    }));
  },

  /* Confirmação com o resumo por grupo; o Google Fotos abre no navegador e a
     extensão mostra o botão de mover para a lixeira lá. */
  confirmar() {
    const n = Clio.formatarNumero;
    const porFica = this.grupos().map(([fica, itens]) => [fica, itens.filter((i) => this.marcadas.has(i.media_key)).length]).filter(([, q]) => q);
    const total = this.marcadas.size;
    Clio.$('goo-corpo').innerHTML = `
      <div class="goo-confirmar">
        <p class="nuvem-aviso">Manda ${n(total)} fotos para a lixeira do Google Fotos. Elas ficam lá por 60 dias e saem de todos os álbuns. As cópias no HD ficam.</p>
        <ul>${porFica.map(([fica, q]) => `<li>${n(q)} com cópia em <b>${fica}</b></li>`).join('')}</ul>
        <p class="goo-passo">O Google Fotos vai abrir no navegador. Lá, a extensão mostra o botão "Mover para a lixeira".</p>
      </div>`;
    Clio.$('goo-rodape').innerHTML = `
      <button class="bt" id="goo-voltar">Voltar</button>
      <span class="espaco"></span>
      <button class="bt perigo" id="goo-sim">Apagar ${n(total)} no Google</button>`;
    Clio.$('goo-voltar').addEventListener('click', () => this.desenhar());
    Clio.$('goo-sim').addEventListener('click', async (e) => {
      e.currentTarget.disabled = true;
      try {
        const r = await Clio.api('/api/google/liberar', { method: 'POST', body: { chaves: [...this.marcadas] } });
        Clio.aviso(`${n(r.liberadas)} na fila. Confirme no Google Fotos.`);
        this.marcadas.clear();
      } catch (erro) { Clio.aviso(erro.message, 'erro'); }
      this.carregar();
    });
  },
};
