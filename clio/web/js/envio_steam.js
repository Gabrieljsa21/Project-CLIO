/* "Enviar para a Steam": põe os prints de um jogo na pasta de prints de um jogo
   da Steam e registra cada um; o envio para a nuvem é feito na própria Steam.
   A Steam precisa estar fechada (ela regrava o registro ao sair). */
Clio.envioSteam = {
  jogo: null,
  itens: [],
  escolhido: null,
  _busca: null,

  abrir(jogo, itens) {
    this.jogo = jogo;
    this.itens = itens.filter((i) => i.tipo === 'foto');
    this.escolhido = null;
    const modal = Clio.modal.abrir(`
      <div class="modal-topo">
        <h2>Enviar para a Steam
          <span class="info" title="A Clio copia os prints para a pasta de prints do jogo escolhido na Steam e registra cada um, com backup do registro. Depois, na Steam: Biblioteca → o jogo → Prints → selecione → Enviar. A Steam precisa estar fechada durante a cópia.">ⓘ</span></h2>
        <button class="fechar" data-fechar>×</button>
      </div>
      <div class="modal-corpo envio-steam">
        <p class="envio-resumo">${Clio.formatarNumero(this.itens.length)} prints de <b>${jogo}</b></p>
        <input id="envio-busca" class="aniv-nome envio-busca" value="${jogo.replace(/"/g, '&quot;')}"
               placeholder="Jogo, link da loja ou appid" title="Aceita o nome, o link da loja (store.steampowered.com/app/...) ou o appid">
        <div id="envio-resultados" class="envio-resultados"></div>
        <div id="envio-estado" class="envio-estado"></div>
      </div>
      <div class="modal-rodape">
        <button class="bt" data-fechar>Cancelar</button>
        <button class="bt principal" id="envio-confirmar" disabled>Enviar</button>
      </div>`, 'pequeno');
    const campo = Clio.$('envio-busca');
    campo.addEventListener('input', () => {
      clearTimeout(this._busca);
      this._busca = setTimeout(() => this.buscar(campo.value), 350);
    });
    campo.addEventListener('keydown', (e) => e.stopPropagation());
    Clio.$('envio-confirmar').addEventListener('click', () => this.enviar());
    this.buscar(jogo);
    return modal;
  },

  async buscar(termo) {
    const alvo = Clio.$('envio-resultados');
    if (!alvo) return;
    if (!termo.trim()) { alvo.innerHTML = ''; return; }
    alvo.innerHTML = '<small>Procurando na loja...</small>';
    let jogos = [];
    try { jogos = (await Clio.api(`/api/steam/buscar?termo=${encodeURIComponent(termo)}`)).jogos; } catch { /* sem internet */ }
    if (!Clio.$('envio-resultados')) return;
    alvo.innerHTML = jogos.length ? jogos.map((j, n) => `
      <label class="envio-opcao"><input type="radio" name="envio-jogo" value="${n}"> ${j.nome} <small>${j.appid}</small></label>`).join('')
      : '<small>Nada encontrado. Cole o link da loja do jogo.</small>';
    alvo.querySelectorAll('input[name="envio-jogo"]').forEach((r) => r.addEventListener('change', () => {
      this.escolhido = jogos[Number(r.value)];
      Clio.$('envio-confirmar').disabled = false;
    }));
    if (jogos.length === 1) { alvo.querySelector('input').checked = true; this.escolhido = jogos[0]; Clio.$('envio-confirmar').disabled = false; }
  },

  async enviar() {
    const botao = Clio.$('envio-confirmar');
    const estado = Clio.$('envio-estado');
    botao.disabled = true;
    const { aberta } = await Clio.api('/api/steam/estado');
    if (aberta) {
      estado.innerHTML = `A Steam está aberta e precisa fechar durante a cópia.
        <button class="bt" id="envio-fechar">Fechar a Steam</button>`;
      Clio.$('envio-fechar').addEventListener('click', async (e) => {
        e.target.disabled = true;
        e.target.textContent = 'Fechando...';
        const { fechada } = await Clio.api('/api/steam/fechar', { method: 'POST' });
        if (fechada) this.enviar();
        else { estado.textContent = 'A Steam não fechou. Feche pelo menu dela e tente de novo.'; botao.disabled = false; }
      });
      return;
    }
    estado.textContent = `Copiando ${Clio.formatarNumero(this.itens.length)} prints...`;
    try {
      const r = await Clio.api('/api/steam/enviar', { method: 'POST', body: { ids: this.itens.map((i) => i.id), appid: this.escolhido.appid } });
      Clio.modal.abrir(`
        <div class="modal-topo"><h2>Prints na Steam</h2><button class="fechar" data-fechar>×</button></div>
        <div class="modal-corpo comp-fim">
          <div class="comp-fim-numero">${Clio.formatarNumero(r.enviados)}</div>
          <div>prints em ${this.escolhido.nome}${r.pulados ? ` · ${r.pulados} já estavam lá` : ''}</div>
          <ol class="envio-passos">
            <li>Abra a Steam</li>
            <li>Biblioteca → ${this.escolhido.nome} → Prints</li>
            <li>Selecione todos e clique em Enviar</li>
          </ol>
        </div>
        <div class="modal-rodape"><button class="bt principal" data-fechar>Ok</button></div>`, 'pequeno');
    } catch (erro) {
      estado.textContent = erro.message;
      botao.disabled = false;
    }
  },
};
