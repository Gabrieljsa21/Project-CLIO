/* Limpar o Google Fotos: as descartadas que vieram do Google, agrupadas pela
   cópia que continua na biblioteca. O usuário marca e confirma; a CLIO
   manda para a lixeira do Google pelo Chrome próprio dela (perfil separado,
   em segundo plano). Entrar na conta é uma vez só. A lixeira do Google
   guarda por 60 dias e a CLIO nunca a esvazia. */
Clio.googleFotos = {
  dados: null,
  tarefa: null,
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
          <span class="info" title="Fotos que você excluiu na CLIO e que vieram do Google. As marcadas vão para a lixeira do Google Fotos (ficam lá 60 dias). A CLIO usa um Chrome só dela, em segundo plano; você entra na conta uma vez. Ela nunca esvazia a lixeira.">ⓘ</span></h2>
        <button class="fechar" data-fechar title="Fechar (Esc)">×</button>
      </div>
      <div class="modal-corpo goo" id="goo-corpo"><small>Lendo as excluídas...</small></div>
      <div class="modal-rodape" id="goo-rodape"></div>`, 'grande');
    await this.carregar(true);
    const t = this.tarefa;
    if (t && t.chrome && !t.conta && t.fase === 'parada') this.acao('/api/google/conta');   // Tesler: confere sozinha
  },

  aberto() { return !!Clio.$('goo-corpo'); },

  async carregar(marcarTudo = false) {
    try { this.dados = await Clio.api('/api/google'); } catch (erro) {
      if (this.aberto()) Clio.$('goo-corpo').innerHTML = `<p class="nuvem-erro">${erro.message}</p>`;
      return;
    }
    this.tarefa = this.dados.tarefa;
    if (!this.aberto()) return;
    // Marcadas de início: só as que têm outra cópia na biblioteca. "Sem outra
    // cópia" (quase iguais excluídas) o usuário marca de propósito.
    if (marcarTudo) this.marcadas = new Set(this.dados.itens.filter((i) => i.situacao !== 'na_lixeira'
      && i.fica !== 'Sem outra cópia').map((i) => i.media_key));
    if (this.tarefa.fase === 'apagando') this.andamento(); else this.desenhar();
    if (this.tarefa.fase !== 'parada') this.acompanhar();
    this.atualizarBotao();
  },

  async acao(caminho, corpo) {
    try {
      this.tarefa = await Clio.api(caminho, { method: 'POST', body: corpo });
    } catch (erro) { Clio.aviso(erro.message, 'erro'); return; }
    if (this.tarefa.fase === 'apagando') this.andamento(); else this.desenharRodape();
    this.acompanhar();
  },

  /* Acompanha a tarefa do Chrome (Doherty: andamento na tela o tempo todo). */
  acompanhar() {
    clearTimeout(this._timer);
    this._timer = setTimeout(async () => {
      if (!this.aberto()) return;
      let t;
      try { t = await Clio.api('/api/google/tarefa'); } catch { this.acompanhar(); return; }
      const antes = this.tarefa ? this.tarefa.fase : 'parada';
      this.tarefa = t;
      if (t.fase !== 'parada') {
        if (t.fase === 'apagando') this.andamento(); else this.desenharRodape();
        this.acompanhar();
        return;
      }
      if (t.erro) Clio.aviso(t.erro, 'erro');
      else if (antes === 'apagando' && t.ultimo) {
        Clio.aviso(`${Clio.formatarNumero(t.ultimo.feitas)} na lixeira do Google${t.ultimo.falhas ? ` · ${t.ultimo.falhas} falharam` : ''}`,
          t.ultimo.falhas ? 'erro' : '');
      }
      if (antes === 'apagando') { this.marcadas.clear(); await this.carregar(); } else this.desenharRodape();
    }, 1200);
  },

  grupos() {
    const ordem = ['Steam', 'Celular', 'Google Fotos', 'Biblioteca', 'Sem outra cópia'];
    const porFica = {};
    for (const item of this.dados.itens) if (item.situacao !== 'na_lixeira') (porFica[item.fica] ||= []).push(item);
    return Object.keys(porFica).sort((a, b) => ordem.indexOf(a) - ordem.indexOf(b)).map((fica) => [fica, porFica[fica]]);
  },

  desenhar() {
    const n = Clio.formatarNumero;
    const c = this.dados.contagem;
    const grupos = this.grupos();
    Clio.$('goo-corpo').innerHTML = grupos.length ? grupos.map(([fica, itens]) => {
      const todas = itens.every((i) => this.marcadas.has(i.media_key));
      const aviso = fica === 'Sem outra cópia'
        ? ' <span class="info" title="A única outra cópia é a do HD, em Clio\\Descartadas (quase iguais excluídas). Apagar do Google deixa só essa.">ⓘ</span>' : '';
      return `<section class="goo-grupo">
        <label class="goo-titulo"><input type="checkbox" data-grupo="${fica}" ${todas ? 'checked' : ''}>
          Fica em <b>${fica}</b>${aviso} <small>${n(itens.length)}</small></label>
        <div class="grade">${itens.map((i) => `
          <div class="miniatura goo-item ${this.marcadas.has(i.media_key) ? 'marcada' : ''}" data-chave="${i.media_key}"
               title="${i.titulo}${i.motivo ? ` · ${i.motivo}` : ''}">
            <img src="/api/google/miniatura?caminho=${encodeURIComponent(i.caminho)}" loading="lazy" alt="">
            ${i.situacao === 'falha' ? '<span class="goo-selo falha">Falhou</span>' : ''}
          </div>`).join('')}</div></section>`;
    }).join('') : `<p class="goo-vazio">Nada para apagar no Google. ${c.na_lixeira ? `${n(c.na_lixeira)} já estão na lixeira de lá.` : 'Exclua fotos na revisão.'}</p>`;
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
    this.desenharRodape();
  },

  /* Conta do Google à esquerda, ação principal à direita (Fitts: o perigo
     longe do Fechar, uma ação destacada só). */
  contaHtml() {
    const t = this.tarefa || {};
    if (!t.chrome) return '<span class="goo-ext">Chrome não encontrado</span>';
    if (t.fase === 'entrando') return '<span class="goo-ext">Entre na conta na janela do Chrome e feche a janela no fim</span>';
    // Sem conta conferida ainda, a conferência começa sozinha ao abrir: o
    // botão Entrar só aparece depois dela (antes, um clique nesse intervalo
    // era recusado sem aviso visível).
    if (t.fase === 'conferindo' || (!t.conta && t.fase === 'parada' && !t.erro)) return '<span class="goo-ext">Conferindo a conta do Google...</span>';
    if (t.conta && t.conta.logado) return `<span class="goo-ext ok" title="Chrome da CLIO">Google: ${t.conta.conta || 'conectado'}</span>`;
    return `<button class="bt" id="goo-entrar">Entrar no Google</button>
      <span class="info" title="Abre um Chrome só da CLIO. Entre na sua conta e feche a janela; o login fica guardado nesse Chrome e a CLIO passa a apagar sozinha, em segundo plano.">ⓘ</span>`;
  },

  desenharRodape() {
    if (!this.aberto() || !this.dados) return;
    const n = Clio.formatarNumero;
    const c = this.dados.contagem;
    const total = this.marcadas.size;
    const logado = !!(this.tarefa && this.tarefa.conta && this.tarefa.conta.logado);
    Clio.$('goo-rodape').innerHTML = `
      ${this.contaHtml()}
      <span class="espaco">${c.na_lixeira ? `${n(c.na_lixeira)} na lixeira do Google` : ''}</span>
      <button class="bt" data-fechar>Fechar</button>
      <button class="bt perigo" id="goo-apagar" ${total && logado ? '' : 'disabled'}
        title="${logado ? '' : 'Entre no Google primeiro'}">${total ? `Apagar ${n(total)} no Google` : 'Nada marcado'}</button>`;
    Clio.$('goo-rodape').querySelector('[data-fechar]').addEventListener('click', () => { clearTimeout(this._timer); Clio.modal.fechar(); });
    const entrar = Clio.$('goo-entrar');
    if (entrar) entrar.addEventListener('click', () => {
      entrar.disabled = true;
      entrar.textContent = 'Abrindo o Chrome...';   // Doherty: o Chrome pode levar uns segundos para aparecer
      this.acao('/api/google/entrar');
    });
    Clio.$('goo-apagar').addEventListener('click', () => this.confirmar());
  },

  confirmar() {
    const n = Clio.formatarNumero;
    const porFica = this.grupos().map(([fica, itens]) => [fica, itens.filter((i) => this.marcadas.has(i.media_key)).length]).filter(([, q]) => q);
    const total = this.marcadas.size;
    Clio.$('goo-corpo').innerHTML = `
      <div class="goo-confirmar">
        <p class="nuvem-aviso">Manda ${n(total)} fotos para a lixeira do Google Fotos. Elas ficam lá por 60 dias e saem de todos os álbuns. As cópias no HD ficam.</p>
        <ul>${porFica.map(([fica, q]) => `<li>${n(q)} com cópia em <b>${fica}</b></li>`).join('')}</ul>
        <p class="goo-passo">A CLIO confere o nome de cada foto no Google antes e, depois, se ela entrou na lixeira.</p>
      </div>`;
    Clio.$('goo-rodape').innerHTML = `
      <button class="bt" id="goo-voltar">Voltar</button>
      <span class="espaco"></span>
      <button class="bt perigo" id="goo-sim">Apagar ${n(total)} no Google</button>`;
    Clio.$('goo-voltar').addEventListener('click', () => this.desenhar());
    Clio.$('goo-sim').addEventListener('click', (e) => {
      e.currentTarget.disabled = true;
      this.acao('/api/google/apagar', { chaves: [...this.marcadas] });
    });
  },

  andamento() {
    const t = this.tarefa;
    const pct = t.total ? Math.round((t.feito / t.total) * 100) : 0;
    Clio.$('goo-corpo').innerHTML = `
      <div class="nuvem-andamento">
        <div class="andamento-topo"><span class="andamento-texto">Apagando no Google</span>
          <span class="andamento-pct">${t.total ? `${pct}%` : ''}</span></div>
        <div class="andamento-trilho"><div class="andamento-barra ${t.total ? '' : 'indeterminada'}" style="width:${t.total ? pct : 35}%"></div></div>
        <div class="andamento-detalhe">${t.total ? `${Clio.formatarNumero(t.feito)} de ${Clio.formatarNumero(t.total)}` : 'Abrindo o Google Fotos...'}</div>
      </div>`;
    Clio.$('goo-rodape').innerHTML = `${this.contaHtml()}<span class="espaco"></span><button class="bt" data-fechar>Fechar</button>`;
    Clio.$('goo-rodape').querySelector('[data-fechar]').addEventListener('click', () => { clearTimeout(this._timer); Clio.modal.fechar(); });
  },
};

/* Lado do Google (0.47.0): coleções e jogos viram álbuns no Google Fotos e
   as fotos que não estão lá podem ir junto. Conferir não muda nada no
   Google; só Sincronizar envia e põe nos álbuns, e nunca tira nada. */
Clio.googleLado = {
  tarefa: null,
  marcados: new Set(),
  enviar: { albuns: false, celular: true },   // GBs de prints só de propósito
  _timer: null,

  INFO: 'Cada coleção e cada jogo vira um álbum no Google Fotos (a coleção que veio de um álbum do Google usa o mesmo álbum). A CLIO acha as fotos de lá pelo arquivo, sem Takeout, e só acrescenta: nunca tira foto de álbum nem apaga nada.',
  INFO_ALBUNS: 'Fotos dos álbuns marcados que ainda não estão no Google (prints da Steam, fotos do celular). Ocupam espaço na sua conta.',
  INFO_CELULAR: 'Pessoas, momentos e lugares do celular e do WhatsApp que não estão no Google. Lá o Google marca os rostos, e o próximo Takeout traz as marcações para a CLIO.',

  aberto() { return !!Clio.$('gal-corpo'); },

  async abrir() {
    Clio.modal.abrir(`
      <div class="modal-topo">
        <h2>GOOGLE FOTOS <span class="info" title="${this.INFO}">ⓘ</span></h2>
        <button class="fechar" data-fechar title="Fechar (Esc)">×</button>
      </div>
      <div class="modal-corpo goo" id="gal-corpo"><small>Abrindo...</small></div>
      <div class="modal-rodape" id="gal-rodape"></div>`, 'grande');
    try { this.tarefa = await Clio.api('/api/google/tarefa'); } catch (erro) { Clio.aviso(erro.message, 'erro'); return; }
    if (this.tarefa.fase !== 'parada') { this.desenhar(); this.acompanhar(); return; }
    if (this.tarefa.plano) { this.marcarTudo(); this.desenhar(); return; }
    this.conferir();   // Tesler: confere sozinha ao abrir
  },

  marcarTudo() { this.marcados = new Set((this.tarefa.plano.albuns || []).map((a) => a.nome)); },

  async acao(caminho, corpo) {
    try { this.tarefa = await Clio.api(caminho, { method: 'POST', body: corpo }); } catch (erro) { Clio.aviso(erro.message, 'erro'); return; }
    this.desenhar();
    this.acompanhar();
  },

  conferir() { this.acao('/api/google/conferir'); },

  acompanhar() {
    clearTimeout(this._timer);
    this._timer = setTimeout(async () => {
      if (!this.aberto()) return;
      let t;
      try { t = await Clio.api('/api/google/tarefa'); } catch { this.acompanhar(); return; }
      const antes = this.tarefa ? this.tarefa.fase : 'parada';
      this.tarefa = t;
      if (t.fase !== 'parada') { this.desenhar(); this.acompanhar(); return; }
      if (t.erro && !/Entre no Google/.test(t.erro)) Clio.aviso(t.erro, 'erro');
      if (antes === 'planejando' && t.plano) this.marcarTudo();
      if ((antes === 'entrando' || antes === 'conferindo') && t.conta && t.conta.logado) { this.conferir(); return; }
      if (antes === 'sincronizando' && t.ultimo && !t.erro) {
        const u = t.ultimo;
        Clio.aviso(`${Clio.formatarNumero(u.postas)} fotos nos álbuns${u.enviadas ? ` · ${Clio.formatarNumero(u.enviadas)} enviadas` : ''}${u.falhas ? ` · ${u.falhas} não subiram` : ''}`, u.falhas ? 'erro' : '');
      }
      this.desenhar();
    }, 1200);
  },

  desenhar() {
    if (!this.aberto()) return;
    const t = this.tarefa || {};
    const n = Clio.formatarNumero;
    const rodape = Clio.$('gal-rodape');
    const fechar = '<button class="bt" data-fechar>Fechar</button>';
    if (t.fase === 'planejando' || t.fase === 'sincronizando' || t.fase === 'entrando') {
      const pct = t.total ? Math.round((t.feito / t.total) * 100) : 0;
      Clio.$('gal-corpo').innerHTML = `
        <div class="nuvem-andamento">
          <div class="andamento-topo"><span class="andamento-texto">${t.fase === 'entrando' ? 'Entre na conta na janela do Chrome' : (t.passo || 'Abrindo o Google Fotos')}</span>
            <span class="andamento-pct">${t.total ? `${pct}%` : ''}</span></div>
          <div class="andamento-trilho"><div class="andamento-barra ${t.total ? '' : 'indeterminada'}" style="width:${t.total ? pct : 35}%"></div></div>
          <div class="andamento-detalhe">${t.total ? `${n(t.feito)} de ${n(t.total)}` : ''}</div>
        </div>`;
      rodape.innerHTML = `<span class="espaco"></span>${fechar}`;
    } else if (!t.plano) {
      const semLogin = t.erro && /Entre no Google/.test(t.erro);
      Clio.$('gal-corpo').innerHTML = `<p class="goo-vazio">${t.erro ? (semLogin ? 'Entre no Google para conferir.' : `<span class="nuvem-erro">${t.erro}</span>`) : (t.ultimo && t.ultimo.acao === 'sincronizar' ? 'Sincronizado.' : 'Tudo em dia no Google Fotos.')}</p>`;
      rodape.innerHTML = `${semLogin ? '<button class="bt" id="gal-entrar">Entrar no Google</button>' : ''}<span class="espaco"></span>${fechar}
        <button class="bt principal" id="gal-conferir">Conferir de novo</button>`;
    } else {
      this.desenharPlano();
      return;
    }
    this.ligarRodape();
  },

  desenharPlano() {
    const n = Clio.formatarNumero;
    const p = this.tarefa.plano;
    const linhas = p.albuns.map((a, i) => `
      <label class="gal-album" title="${a.nome}"><input type="checkbox" data-i="${i}" ${this.marcados.has(a.nome) ? 'checked' : ''}>
        <span class="gal-nome">${a.nome}</span>${a.existe ? '' : '<span class="gal-novo">novo</span>'}
        <small>${a.adicionar ? `+${n(a.adicionar)}` : ''}${a.adicionar && a.sem_google ? ' · ' : ''}${a.sem_google ? `${n(a.sem_google)} fora do Google` : ''}</small></label>`).join('');
    const e = p.enviar;
    const opcao = (chave, rotulo, info) => e[chave].n ? `
      <label class="gal-album"><input type="checkbox" data-enviar="${chave}" ${this.enviar[chave] ? 'checked' : ''}>
        <span class="gal-nome">${rotulo}</span> <small>${n(e[chave].n)} · ${n(e[chave].mb)} MB</small> <span class="info" title="${info}">ⓘ</span></label>` : '';
    Clio.$('gal-corpo').innerHTML = `
      <p class="goo-passo">${n(p.no_google)} de ${n(p.total)} fotos já estão no Google.</p>
      ${p.albuns.length ? `<section class="goo-grupo"><div class="goo-titulo">ÁLBUNS <small>${n(p.albuns.length)}</small></div><div class="gal-lista">${linhas}</div></section>` : '<p class="goo-vazio">Os álbuns já estão em dia.</p>'}
      ${e.albuns.n || e.celular.n ? `<section class="goo-grupo"><div class="goo-titulo">ENVIAR</div>
        ${opcao('albuns', 'Para os álbuns', this.INFO_ALBUNS)}${opcao('celular', 'Celular e WhatsApp', this.INFO_CELULAR)}</section>` : ''}`;
    Clio.$('gal-corpo').querySelectorAll('[data-i]').forEach((c) => c.addEventListener('change', () => {
      const nome = p.albuns[Number(c.dataset.i)].nome;
      if (c.checked) this.marcados.add(nome); else this.marcados.delete(nome);
      this.desenharRodapePlano();
    }));
    Clio.$('gal-corpo').querySelectorAll('[data-enviar]').forEach((c) => c.addEventListener('change', () => {
      this.enviar[c.dataset.enviar] = c.checked;
      this.desenharRodapePlano();
    }));
    this.desenharRodapePlano();
  },

  desenharRodapePlano() {
    const p = this.tarefa.plano;
    const escolhidos = p.albuns.filter((a) => this.marcados.has(a.nome));
    const postas = escolhidos.reduce((s, a) => s + a.adicionar, 0);
    const envia = (this.enviar.albuns && escolhidos.length ? p.enviar.albuns.n : 0) + (this.enviar.celular ? p.enviar.celular.n : 0);
    Clio.$('gal-rodape').innerHTML = `<span class="espaco"></span>
      <button class="bt" data-fechar>Fechar</button>
      <button class="bt principal" id="gal-sincronizar" ${postas || envia ? '' : 'disabled'}>Sincronizar</button>`;
    this.ligarRodape();
    const bt = Clio.$('gal-sincronizar');
    bt.addEventListener('click', () => {
      bt.disabled = true;
      this.acao('/api/google/sincronizar', { albuns: escolhidos.map((a) => a.nome), enviar_albuns: this.enviar.albuns, enviar_celular: this.enviar.celular });
    });
  },

  ligarRodape() {
    const r = Clio.$('gal-rodape');
    r.querySelectorAll('[data-fechar]').forEach((b) => b.addEventListener('click', () => { clearTimeout(this._timer); Clio.modal.fechar(); }));
    if (Clio.$('gal-conferir')) Clio.$('gal-conferir').addEventListener('click', () => this.conferir());
    if (Clio.$('gal-entrar')) Clio.$('gal-entrar').addEventListener('click', (e) => {
      e.currentTarget.disabled = true;
      e.currentTarget.textContent = 'Abrindo o Chrome...';
      this.acao('/api/google/entrar');
    });
  },
};
