/* Nuvem da Steam: compara as capturas da Steam Cloud (pela HESTIA) com o HD,
   baixa as que só estão lá e apaga da nuvem, com confirmação, as que já têm
   cópia no HD. A HESTIA desligada esconde o botão (a CLIO segue sem a nuvem). */
Clio.nuvemSteam = {
  _timer: null,
  estado: null,
  escolhidos: null,

  async mostrarBotao(botao) {
    if (!botao) return;
    try {
      const { disponivel } = await Clio.api('/api/nuvem');
      botao.hidden = !disponivel;
    } catch { botao.hidden = true; }
    botao.addEventListener('click', () => this.abrir());
  },

  async abrir() {
    Clio.modal.abrir(`
      <div class="modal-topo">
        <h2>Nuvem da Steam
          <span class="info" title="# Nuvem da Steam\nCompara as capturas da Steam Cloud com as do HD.\n- Baixar: traz as que só estão na nuvem\n- Limpar: apaga da nuvem as que já têm cópia conferida no HD">ⓘ</span></h2>
        <button class="fechar" data-fechar title="Fechar\nAtalho: Esc.">×</button>
      </div>
      <div class="modal-corpo nuvem" id="nuvem-corpo"></div>
      <div class="modal-rodape" id="nuvem-rodape"></div>`, 'medio');
    try { await Clio.api('/api/nuvem/comparar', { method: 'POST' }); } catch { /* sem biblioteca: atualizar mostra */ }
    this.atualizar(true);
  },

  async atualizar(lerSeVazio = false) {
    clearTimeout(this._timer);
    if (!Clio.$('nuvem-corpo')) return;   // fechou
    let estado;
    try { estado = await Clio.api('/api/nuvem'); } catch (erro) { this.erro(erro.message); return; }
    this.estado = estado;
    if (estado.fase !== 'parada') { this.andamento(estado); this._timer = setTimeout(() => this.atualizar(), 800); return; }
    if (!estado.resumo && lerSeVazio && !estado.erro) { this.ler(); return; }
    if (estado.ultimo && this._acao === estado.ultimo.acao) {
      const u = estado.ultimo;
      const feito = u.acao === 'baixar' ? 'baixadas' : 'apagadas da nuvem';
      Clio.aviso(`${Clio.formatarNumero(u.feitas)} ${feito}${u.falhas.length ? ` · ${u.falhas.length} falharam` : ''}`,
        u.falhas.length ? 'erro' : '');
      this._acao = null;
    }
    if (estado.erro) { this.erro(estado.erro); return; }
    if (!estado.resumo) { this.erro('Nada lido ainda.'); return; }
    this.resumo(estado);
  },

  async iniciar(caminho, corpo) {
    try {
      const estado = await Clio.api(caminho, { method: 'POST', body: corpo });
      this.andamento(estado);   // Doherty: andamento na hora
    } catch (erro) {
      this._acao = null;
      if (this.estado && this.estado.resumo) { Clio.aviso(erro.message, 'erro'); this.resumo(this.estado); } else this.erro(erro.message);
      return;
    }
    this._timer = setTimeout(() => this.atualizar(), 500);
  },

  ler() { this._acao = 'ler'; this.iniciar('/api/nuvem/ler'); },
  baixar() { this._acao = 'baixar'; this.iniciar('/api/nuvem/baixar'); },
  apagar(appids, soDescartadas) { this._acao = 'apagar'; this.iniciar('/api/nuvem/apagar', { appids, so_descartadas: soDescartadas }); },

  andamento(e) {
    const textos = { lendo: 'Lendo a nuvem', baixando: 'Baixando', apagando: 'Apagando da nuvem' };
    const unidade = e.fase === 'lendo' ? 'página' : 'captura';
    const pct = e.total ? Math.round((e.feito / e.total) * 100) : 0;
    Clio.$('nuvem-corpo').innerHTML = `
      <div class="nuvem-andamento">
        <div class="andamento-topo"><span class="andamento-texto">${textos[e.fase] || 'Aguarde'}</span>
          <span class="andamento-pct">${e.total ? `${pct}%` : ''}</span></div>
        <div class="andamento-trilho"><div class="andamento-barra ${e.total ? '' : 'indeterminada'}" style="width:${e.total ? pct : 35}%"></div></div>
        <div class="andamento-detalhe">${e.total ? `${unidade} ${Clio.formatarNumero(e.feito)} de ${Clio.formatarNumero(e.total)}` : ''}</div>
      </div>`;
    Clio.$('nuvem-rodape').innerHTML = '<button class="bt" data-fechar>Fechar</button>';
    Clio.$('nuvem-rodape').querySelector('[data-fechar]').addEventListener('click', () => Clio.modal.fechar());
  },

  erro(texto) {
    Clio.$('nuvem-corpo').innerHTML = `<p class="nuvem-erro">${texto}</p>`;
    Clio.$('nuvem-rodape').innerHTML = `<button class="bt" data-fechar>Fechar</button><button class="bt principal" id="nuvem-tentar">Tentar de novo</button>`;
    Clio.$('nuvem-rodape').querySelector('[data-fechar]').addEventListener('click', () => Clio.modal.fechar());
    Clio.$('nuvem-tentar').addEventListener('click', () => this.ler());
  },

  noHd: (j) => j.hd + j.descartada,

  resumo(e) {
    const r = e.resumo;
    const n = Clio.formatarNumero;
    const hora = e.lido_em ? new Date(e.lido_em).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : '';
    Clio.$('nuvem-corpo').innerHTML = `
      <div class="nuvem-numeros">
        <div><b>${n(r.total)}</b><span>na nuvem</span></div>
        <div><b>${n(r.hd + r.descartada)}</b><span>com cópia no HD</span></div>
        <div class="destaque"><b>${n(r.nuvem)}</b><span>só na nuvem</span></div>
      </div>
      <table class="nuvem-tabela">
        <thead><tr><th>Jogo</th><th>Na nuvem</th><th>No HD</th><th>Só na nuvem</th></tr></thead>
        <tbody>${r.jogos.map((j) => `<tr><td>${Clio.esc(j.jogo)}</td><td>${n(j.total)}</td><td>${n(this.noHd(j))}</td>
          <td class="${j.nuvem ? 'falta' : ''}">${n(j.nuvem)}</td></tr>`).join('')}</tbody>
      </table>
      <div class="nuvem-rodinha">
        <small>Lido em ${hora}</small> <button class="bt pequeno" id="nuvem-reler">Ler de novo</button>
        ${r.ignorada ? `<small>${n(r.ignorada)} ignoradas <span class="info" title="# Ignoradas\nJá foram copiadas antes e você excluiu. Não são baixadas de novo nem apagadas da nuvem.">ⓘ</span></small>` : ''}
        ${r.descartada ? `<small>${n(r.descartada)} excluídas <span class="info" title="# Excluídas\nA cópia no HD está em Clio\\Descartadas. Não são baixadas de novo, mas podem ser apagadas da nuvem.">ⓘ</span></small>` : ''}
      </div>`;
    const apagaveis = r.hd + r.descartada;
    Clio.$('nuvem-rodape').innerHTML = `
      <button class="bt perigo" id="nuvem-limpar" ${apagaveis ? '' : 'disabled'}>Limpar a nuvem</button>
      <span class="espaco"></span>
      <button class="bt" data-fechar>Fechar</button>
      <button class="bt principal" id="nuvem-baixar" ${r.nuvem ? '' : 'disabled'}>${r.nuvem ? `Baixar ${n(r.nuvem)}` : 'Tudo no HD'}</button>`;
    Clio.$('nuvem-rodape').querySelector('[data-fechar]').addEventListener('click', () => Clio.modal.fechar());
    Clio.$('nuvem-reler').addEventListener('click', () => this.ler());
    Clio.$('nuvem-baixar').addEventListener('click', () => this.baixar());
    Clio.$('nuvem-limpar').addEventListener('click', () => this.confirmar());
  },

  /* Confirmação: o que apagar (só as descartadas na CLIO, o padrão quando há,
     ou tudo que tem cópia no HD) e um jogo por linha, todos marcados; o total
     e o botão mudam na hora. */
  confirmar(soDescartadas = this.estado.resumo.descartada > 0) {
    const n = Clio.formatarNumero;
    const r = this.estado.resumo;
    const conta = (j) => (soDescartadas ? j.descartada : this.noHd(j));
    const jogos = r.jogos.filter((j) => conta(j));
    this.escolhidos = new Set(jogos.map((j) => j.appid));
    Clio.$('nuvem-corpo').innerHTML = `
      <div class="nuvem-modo">
        <label class="envio-opcao"><input type="radio" name="nuvem-modo" value="desc" ${soDescartadas ? 'checked' : ''} ${r.descartada ? '' : 'disabled'}>
          Só as excluídas <span class="info" title="# Só as excluídas\nAs repetidas que você excluiu na revisão da CLIO. As melhores continuam na Steam.">ⓘ</span>
          <small>${n(r.descartada)}</small></label>
        <label class="envio-opcao"><input type="radio" name="nuvem-modo" value="todas" ${soDescartadas ? '' : 'checked'}>
          Todas com cópia no HD <small>${n(r.hd + r.descartada)}</small></label>
      </div>
      <p class="nuvem-aviso">${soDescartadas ? 'Apaga da Steam Cloud as capturas excluídas na CLIO.' : 'Apaga da Steam Cloud todas as capturas que já têm cópia no HD.'} As cópias no HD ficam. Não dá para desfazer.</p>
      <div class="nuvem-jogos">${jogos.map((j) => `
        <label class="envio-opcao"><input type="checkbox" value="${j.appid}" checked> ${Clio.esc(j.jogo)}
          ${j.publicas ? `<span class="nuvem-publica" title="Públicas\nVisíveis no seu perfil da Steam.">${n(j.publicas)} públicas</span>` : ''}
          <small>${n(conta(j))}</small></label>`).join('')}</div>`;
    Clio.$('nuvem-corpo').querySelectorAll('input[name="nuvem-modo"]').forEach((opcao) => opcao.addEventListener('change', () =>
      this.confirmar(opcao.value === 'desc')));
    Clio.$('nuvem-rodape').innerHTML = `
      <button class="bt" id="nuvem-voltar">Voltar</button>
      <span class="espaco"></span>
      <button class="bt perigo" id="nuvem-apagar"></button>`;
    const total = () => jogos.filter((j) => this.escolhidos.has(j.appid)).reduce((s, j) => s + conta(j), 0);
    const pintar = () => {
      const t = total();
      const botao = Clio.$('nuvem-apagar');
      botao.textContent = t ? `Apagar ${n(t)} da nuvem` : 'Nada marcado';
      botao.disabled = !t;
    };
    Clio.$('nuvem-corpo').querySelectorAll('.nuvem-jogos input[type="checkbox"]').forEach((c) => c.addEventListener('change', () => {
      if (c.checked) this.escolhidos.add(c.value); else this.escolhidos.delete(c.value);
      pintar();
    }));
    Clio.$('nuvem-voltar').addEventListener('click', () => this.resumo(this.estado));
    Clio.$('nuvem-apagar').addEventListener('click', () => this.apagar([...this.escolhidos], soDescartadas));
    pintar();
  },
};
