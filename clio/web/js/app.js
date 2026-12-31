/* Fluxo da tela: escolher pasta > analisar > separar (animação) > revisar > organizar. */
Clio.app = {
  async iniciar() {
    Clio.catalogo = await Clio.api('/api/catalogo');
    Clio.cards.montar();
    Clio.$('bt-pasta').addEventListener('click', () => this.escolherPasta());
    Clio.$('bt-demo').addEventListener('click', () => this.abrirDemo());
    Clio.$('bt-separar').addEventListener('click', () => this.separar());
    Clio.$('bt-replay').addEventListener('click', () => this.replay());
    Clio.$('bt-organizar').addEventListener('click', () => this.organizar());
    Clio.$('bt-desfazer').addEventListener('click', () => this.desfazer());
    Clio.$('bt-takeout').addEventListener('click', () => Clio.api('/api/abrir-takeout', { method: 'POST' }));
    Clio.$('bt-colecoes').addEventListener('click', () => Clio.colecoes.abrir());
    Clio.$('bt-neste-dia').addEventListener('click', () => Clio.colecoes.abrir([Clio.colecoes.NESTE]));
    Clio.$('bt-google').addEventListener('click', () => Clio.googleFotos.abrir());
    Clio.$('filtro-pessoa').addEventListener('change', (e) => this.escolherPessoa(e.target.value));
    Clio.$('filtro-pessoa').addEventListener('input', (e) => this.escolherPessoa(e.target.value));
    Clio.$('limpar-pessoa').addEventListener('click', () => this.escolherPessoa(''));
    Clio.$('modal-fundo').addEventListener('click', (e) => {
      if (e.target.id !== 'modal-fundo') return;
      if (Clio.comparar.ativo) Clio.comparar.fechar(); else Clio.modal.fechar();
    });
    document.addEventListener('keydown', (e) => this.teclado(e));

    // Retoma a última análise (servidor já aberto ou pasta lembrada).
    const estado = await Clio.api('/api/estado');
    const prefs = await Clio.api('/api/preferencias');
    Clio.$('info-downloads').title = `# Pasta de downloads\nA CLIO procura os ZIPs do Takeout (takeout-*.zip) em ${prefs.pasta_takeout} e importa sozinha.`;
    this.mostrarIa(estado.analise.ia);
    Clio.googleFotos.atualizarBotao();   // não espera: a lista do Google lê o HD
    const fase = estado.analise.fase;
    const rodando = this.FASES_ANALISE.includes(fase);
    if (estado.analise.raiz && (fase === 'pronta' || rodando)) await this.carregarResultado();
    if (Clio.itens.length && (fase === 'pronta' || rodando)) {
      // Abre com a última distribuição; a conferência do disco roda por trás
      // e só mexe na tela se algo mudou (2026-12-06: antes a tela inteira
      // recarregava a cada abertura, minutos lendo uma pasta que não mudou).
      const daBiblioteca = prefs.biblioteca && this.mesmaPasta(prefs.biblioteca, Clio.raiz);
      if (rodando || daBiblioteca) this.conferirEmSegundoPlano(rodando);
    } else if (rodando) this.acompanharAnalise();
    else if (fase !== 'pronta') {
      // Tesler: com a biblioteca já escolhida, abre direto nela (importa ZIPs
      // novos do Takeout e analisa só o que mudou); sem ela, o guia de início.
      if (prefs.biblioteca) {
        try {
          await Clio.api('/api/vigiar', { method: 'POST' });
          this.acompanharAnalise();
        } catch (erro) {
          this.mostrarInicio(true);
        }
      } else {
        this.mostrarInicio(true);
      }
    }
    this.atualizarDesfazer(estado.organizar.lote_desfazivel);
  },

  FASES_ANALISE: ['importando', 'lendo', 'analisando', 'classificando'],

  mesmaPasta(a, b) {
    const limpar = (p) => (p || '').replace(/\//g, '\\').replace(/\\+$/, '').toLowerCase();
    return limpar(a) === limpar(b);
  },

  /* Confere o disco sem tirar a distribuição da tela; recarrega os itens
     só se a análise disser que algo mudou. */
  async conferirEmSegundoPlano(jaRodando) {
    if (!jaRodando) {
      try {
        await Clio.api('/api/vigiar', { method: 'POST' });
      } catch {
        return;
      }
    }
    const aviso = Clio.$('conferindo');
    const textos = { importando: 'Importando', lendo: 'Lendo a pasta', analisando: 'Analisando fotos novas', classificando: 'Separando categorias' };
    aviso.hidden = false;
    let analise;
    for (;;) {
      await Clio.esperar(1000);
      ({ analise } = await Clio.api('/api/estado'));
      this.mostrarIa(analise.ia);
      if (!this.FASES_ANALISE.includes(analise.fase)) break;
      const andamento = analise.total ? ` (${Clio.formatarNumero(analise.feito)} de ${Clio.formatarNumero(analise.total)})` : '';
      aviso.title = `${textos[analise.fase] || 'Conferindo'}${andamento}\nA tela atualiza sozinha se algo mudou.`;
    }
    aviso.hidden = true;
    if (analise.fase === 'erro') { Clio.aviso(analise.detalhe, 'erro'); return; }
    if (analise.resumo && analise.resumo.mudou) {
      while (Clio.pilha.separando) await Clio.esperar(300);   // não corta a animação
      await this.recarregarItens();
    }
    this.avisarResumo(analise.resumo);
  },

  avisarResumo(r) {
    if (!r || !(r.novos || r.importados)) return;
    const partes = [];
    if (r.importados) partes.push(`${Clio.formatarNumero(r.importados)} importadas do Takeout`);
    if (r.novos) partes.push(`${Clio.formatarNumero(r.novos)} novas`);
    Clio.aviso(partes.join(' · '), 'ok');
  },

  mostrarInicio(sim) {
    Clio.$('inicio').hidden = !sim;
    Clio.$('dica').hidden = sim;
  },

  lembrar(caminho) {
    try {
      if (caminho) localStorage.setItem('clio:ultima-pasta', caminho);
      return localStorage.getItem('clio:ultima-pasta');
    } catch { return null; }
  },

  nomeDaPasta: (caminho) => caminho.split(/[\\/]/).filter(Boolean).pop() || caminho,

  teclado(e) {
    if (Clio.colecoes.teclado(e)) return;
    if (Clio.comparar.teclado(e)) return;
    if (e.target.tagName !== 'SELECT' && Clio.revisao.tecla(e)) return;
    if (e.key === 'Escape' && Clio.modal.aberto()) {
      if (Clio.comparar.ativo) Clio.comparar.fechar(); else Clio.modal.fechar();
      return;
    }
    if (Clio.modal.aberto() || e.target.tagName === 'SELECT') return;
    if (e.target.tagName === 'INPUT') return;
    if (e.code === 'Space' && !Clio.$('bt-separar').disabled) { e.preventDefault(); this.separar(); }
    if (e.key.toLowerCase() === 'r' && !Clio.$('bt-replay').disabled) this.replay();
  },

  /* Uma única ação principal (dourada) por estado da tela. */
  destacar(id) {
    for (const b of document.querySelectorAll('.barra .bt')) b.classList.toggle('principal', b.id === id);
  },

  // --- pasta e análise --------------------------------------------------
  async escolherPasta() {
    const botao = Clio.$('bt-pasta');
    botao.disabled = true;
    botao.textContent = 'Escolhendo...';
    try {
      const { caminho } = await Clio.api('/api/escolher-pasta', { method: 'POST' });
      if (!caminho) return;
      await Clio.api('/api/analisar', { method: 'POST', body: { caminho } });
      this.lembrar(caminho);
      Clio.demo = false;
      Clio.$('nome-pasta').textContent = this.nomeDaPasta(caminho);
      this.acompanharAnalise();
    } catch (erro) {
      Clio.aviso(erro.message, 'erro');
    } finally {
      botao.disabled = false;
      botao.textContent = 'Escolher pasta';
    }
  },

  async acompanharAnalise(manterSeparado = false) {
    Clio.pilha.limpar();
    Clio.cards.zerar();
    this.travar(true);
    const textos = { importando: 'Importando Takeout', lendo: 'Lendo a pasta', analisando: 'Analisando', classificando: 'Separando categorias' };
    this.mostrarInicio(false);
    for (;;) {
      const { analise } = await Clio.api('/api/estado');
      this.mostrarIa(analise.ia);
      if (analise.raiz) Clio.$('nome-pasta').textContent = this.nomeDaPasta(analise.raiz);
      if (analise.fase === 'pronta') break;
      if (analise.fase === 'erro') { this.andamento(null); this.travar(false); Clio.aviso(analise.detalhe, 'erro'); return; }
      let detalhe = analise.detalhe;
      if (['baixando', 'carregando'].includes(analise.ia.estado)) {
        detalhe = analise.ia.estado === 'baixando' ? `Baixando a IA (só na primeira vez) ${analise.ia.detalhe}` : 'Carregando a IA';
      }
      this.andamento(textos[analise.fase] || 'Preparando', analise.total ? analise.feito / analise.total : null,
        analise.total ? `${Clio.formatarNumero(analise.feito)} de ${Clio.formatarNumero(analise.total)} · ${detalhe}` : detalhe);
      await Clio.esperar(400);
    }
    this.andamento(null);
    await this.carregarResultado();
    if (manterSeparado && Clio.visiveis().length) this.mostrarSeparado();
    const { analise: final } = await Clio.api('/api/estado');
    this.avisarResumo(final.resumo);
  },

  /* Lista de pessoas (as mais fotografadas primeiro) no campo do topo. */
  atualizarPessoas() {
    const contagem = {};
    for (const item of Clio.itens) for (const nome of item.pessoas || []) contagem[nome] = (contagem[nome] || 0) + 1;
    const nomes = Object.keys(contagem).sort((a, b) => contagem[b] - contagem[a] || a.localeCompare(b));
    Clio.$('lista-pessoas').innerHTML = nomes.map((n) => `<option value="${Clio.esc(n)}">${Clio.formatarNumero(contagem[n])} fotos</option>`).join('');
    Clio.$('filtro-pessoa').disabled = !nomes.length;
    Clio.$('filtro-pessoa').placeholder = nomes.length ? 'Pessoa' : 'Sem pessoas';
    this._nomesPessoas = nomes;
  },

  escolherPessoa(texto) {
    const alvo = Clio.normalizar(texto);
    const nomes = this._nomesPessoas || [];
    const nome = alvo ? (nomes.find((n) => Clio.normalizar(n) === alvo)
      || (nomes.filter((n) => Clio.normalizar(n).includes(alvo)).length === 1
        ? nomes.find((n) => Clio.normalizar(n).includes(alvo)) : null)) : null;
    if (alvo && !nome) return;   // ainda digitando
    if (nome === Clio.filtro.pessoa) return;
    Clio.filtro.pessoa = nome;
    Clio.$('filtro-pessoa').value = nome || '';
    Clio.$('limpar-pessoa').hidden = !nome;
    Clio.$('filtro-pessoa').classList.toggle('ativo', !!nome);
    this.prepararPilha();
    setTimeout(() => this.separar(), 500);   // o filtro já mostra as fotos da pessoa voando para os cards
  },

  async carregarResultado() {
    const { raiz, itens } = await Clio.api('/api/resultado');
    Clio.demo = false;
    Clio.raiz = raiz;
    Clio.itens = itens;
    this.atualizarPessoas();
    if (raiz) Clio.$('nome-pasta').textContent = this.nomeDaPasta(raiz);
    this.prepararPilha();
  },

  mostrarIa(ia) {
    const el = Clio.$('n-ia');
    const textos = { desligada: 'desligada', baixando: 'baixando', carregando: 'carregando', pronta: `pronta · ${ia.dispositivo}`, erro: 'indisponível' };
    el.textContent = textos[ia.estado] || ia.estado;
    el.className = ia.estado === 'pronta' ? 'pronta' : ia.estado === 'erro' ? 'erro' : '';
    el.parentElement.title = ia.estado === 'erro' ? `Sem IA\n${ia.detalhe}. As regras (duplicatas, prints, vídeos) continuam valendo.` : '';
  },

  andamento(texto, fracao = null, detalhe = '') {
    const caixa = Clio.$('andamento');
    if (texto === null) { caixa.hidden = true; return; }
    caixa.hidden = false;
    // Porcentagem ao lado do título, para toda barra com total conhecido.
    Clio.$('andamento-texto').textContent = texto;
    Clio.$('andamento-pct').textContent = fracao === null ? '' : `${Math.floor(fracao * 100)}%`;
    const barra = Clio.$('andamento-barra');
    barra.classList.toggle('indeterminada', fracao === null);
    barra.style.width = fracao === null ? '' : `${Math.round(fracao * 100)}%`;
    Clio.$('andamento-detalhe').textContent = detalhe || '';
    Clio.$('dica').hidden = true;
  },

  travar(sim) {
    for (const id of ['bt-pasta', 'bt-demo', 'bt-separar', 'bt-replay', 'bt-organizar']) Clio.$(id).disabled = sim;
  },

  // --- demo -------------------------------------------------------------
  abrirDemo() {
    this.mostrarInicio(false);
    Clio.filtro.pessoa = null;
    Clio.demo = true;
    Clio.raiz = null;
    Clio.itens = Clio.gerarDemo();
    Clio.$('nome-pasta').textContent = 'Demo';
    this.prepararPilha();
  },

  // --- pilha e separação ------------------------------------------------
  numeros() {
    const itens = Clio.visiveis();
    const hoje = Clio.demo ? 0 : Clio.colecoes.nesteDia().length;   // o botão só aparece quando há fotos do dia
    Clio.$('bt-neste-dia').hidden = !hoje;
    Clio.$('bt-neste-dia').querySelector('.contador').textContent = Clio.formatarNumero(hoje);
    const conta = (f) => itens.filter(f).length;
    const liberavel = itens.filter((i) => ['duplicatas', 'quase_iguais', 'borradas'].includes(i.categoria))
      .reduce((s, i) => s + (i.tamanho || 0), 0);
    Clio.$('n-total').textContent = Clio.formatarNumero(itens.length);
    Clio.$('n-fotos').textContent = Clio.formatarNumero(conta((i) => i.tipo === 'foto'));
    Clio.$('n-videos').textContent = Clio.formatarNumero(conta((i) => i.tipo === 'video'));
    Clio.$('n-duplicatas').textContent = Clio.formatarNumero(conta((i) => i.categoria === 'duplicatas'));
    Clio.$('n-espaco').textContent = Clio.formatarBytes(liberavel);
  },

  prepararPilha() {
    this.travar(false);
    this.numeros();
    Clio.separado = false;
    Clio.cards.zerar();
    if (!Clio.visiveis().length) {
      Clio.pilha.limpar();
      Clio.$('dica').hidden = false;
      Clio.$('dica').textContent = 'Nenhum arquivo nesta pasta';
      Clio.$('bt-separar').disabled = Clio.$('bt-replay').disabled = Clio.$('bt-organizar').disabled = true;
      this.destacar('bt-pasta');
      return;
    }
    Clio.pilha.montar(Clio.visiveis());
    Clio.$('dica').hidden = false;
    Clio.$('dica').innerHTML = 'Aperte <kbd>Espaço</kbd> para separar';
    Clio.$('bt-replay').disabled = true;
    Clio.$('bt-organizar').disabled = true;
    Clio.$('bt-separar').disabled = false;
    this.destacar('bt-separar');
  },

  separar() {
    if (Clio.pilha.separando || Clio.separado) return;
    const totais = {};
    for (const item of Clio.visiveis()) totais[item.categoria] = (totais[item.categoria] || 0) + 1;
    const amostra = {};
    for (const p of Clio.pilha.polaroids) amostra[p.item.categoria] = (amostra[p.item.categoria] || 0) + 1;
    Clio.cards.preparar(totais, amostra);
    Clio.$('bt-separar').disabled = true;
    Clio.$('bt-replay').disabled = true;
    Clio.$('dica').hidden = true;
    Clio.pilha.separar({
      aoPousar: (item) => Clio.cards.pousar(item),
      aoTerminar: () => this.mostrarSeparado(),
    });
  },

  /* Cards já preenchidos, sem animação: fim da separação ou volta de uma
     ação (Excluir, Organizar, Desfazer) com a tela já separada
     (relato do usuário: "tive que fazer a separação toda de novo"). */
  mostrarSeparado() {
    Clio.pilha.limpar();
    Clio.separado = true;
    Clio.cards.preencher(Clio.visiveis());
    Clio.$('bt-separar').disabled = true;
    Clio.$('bt-replay').disabled = false;
    Clio.$('bt-organizar').disabled = Clio.demo;
    Clio.$('bt-organizar').title = Clio.demo ? 'Organizar\nA Demo não mexe em arquivos.' : '';
    Clio.$('dica').hidden = false;
    Clio.$('dica').innerHTML = 'Clique num card para revisar · <kbd>R</kbd> repete';
    this.destacar(Clio.demo ? 'bt-pasta' : 'bt-organizar');
  },

  replay() {
    if (Clio.pilha.separando) return;
    this.prepararPilha();
    setTimeout(() => this.separar(), 900);
  },

  /* Recarrega os itens sem animação (depois da revisão ou de uma correção). */
  async recarregarItens() {
    if (Clio.demo) return;
    Clio.itens = (await Clio.api('/api/resultado')).itens;
    this.numeros();
    this.atualizarPessoas();
    if (Clio.separado) Clio.cards.preencher(Clio.visiveis());
    else Clio.pilha.montar(Clio.visiveis());
  },

  async corrigirCategoria(ids, categoria) {
    if (Clio.demo) {
      for (const item of Clio.itens) if (ids.includes(item.id)) item.categoria = categoria;
    } else {
      const versao = this.versaoCorrecao = (this.versaoCorrecao || 0) + 1;
      await Clio.api('/api/categoria', { method: 'POST', body: { ids, categoria } });
      do await Clio.esperar(400); while ((await Clio.api('/api/estado')).analise.reclassificando);
      if (versao !== this.versaoCorrecao) return;   // uma correção mais nova vai buscar o resultado
      const itens = (await Clio.api('/api/resultado')).itens;
      if (versao !== this.versaoCorrecao) return;
      Clio.itens = itens;
    }
    this.numeros();
    Clio.cards.preencher(Clio.visiveis());
  },

  // --- organizar e desfazer ---------------------------------------------
  async organizar() {
    const modo = await Clio.confirmarOrganizar(Clio.itens.length);
    if (!modo) return;
    try {
      await Clio.api('/api/organizar', { method: 'POST', body: { modo } });
      await this.acompanharOrganizar(modo === 'copiar' ? 'Copiando' : 'Movendo');
    } catch (erro) {
      Clio.aviso(erro.message, 'erro');
    }
  },

  async desfazer() {
    const d = (await Clio.api('/api/estado')).organizar.desfazer;
    if (!d) return;
    const n = Clio.formatarNumero(d.arquivos);
    const [dia, hora] = d.quando.split(' ');
    const quando = `${dia.split('-').reverse().slice(0, 2).join('/')} às ${hora.slice(0, 5)}`;
    const texto = {
      excluir: `Volta para as pastas de origem as ${n} fotos excluídas em ${quando}.`,
      organizar: d.modo === 'copiar'
        ? `Apaga as ${n} cópias feitas pelo Organizar em ${quando}. Os originais ficam.`
        : `Volta para as pastas de origem os ${n} arquivos organizados em ${quando}.`,
      separar: `Volta para a biblioteca a Lixeira e a Pasta trancada do Google (${n} arquivos).`,
    }[d.tipo];
    if (!await Clio.confirmar({ titulo: 'Desfazer?', texto, botao: 'Desfazer' })) return;
    try {
      await Clio.api('/api/desfazer', { method: 'POST', body: { lote: d.lote } });
      await this.acompanharOrganizar('Desfazendo');
    } catch (erro) {
      Clio.aviso(erro.message, 'erro');
    }
  },

  async acompanharOrganizar(texto) {
    const estavaSeparado = Clio.separado;
    this.travar(true);
    Clio.$('bt-desfazer').disabled = true;
    let org;
    for (;;) {
      org = (await Clio.api('/api/estado')).organizar;
      if (!['organizando', 'desfazendo'].includes(org.fase) && org.feito >= org.total) break;
      this.andamento(texto, org.total ? org.feito / org.total : null,
        `${Clio.formatarNumero(org.feito)} de ${Clio.formatarNumero(org.total)}`);
      await Clio.esperar(300);
    }
    this.andamento(null);
    this.travar(false);
    Clio.$('bt-desfazer').disabled = false;
    this.atualizarDesfazer(org.lote_desfazivel);
    Clio.aviso(texto === 'Desfazendo' ? 'Desfeito' : `Pronto${org.detalhe ? ` (${org.detalhe})` : ''}`, org.detalhe ? 'erro' : 'ok');
    // Reanalisa para a tela refletir o disco (rápido: só arquivos novos).
    if (Clio.raiz) {
      await Clio.api('/api/analisar', { method: 'POST', body: { caminho: Clio.raiz } });
      await this.acompanharAnalise(estavaSeparado);
    }
  },

  /* Excluir de dentro de uma categoria: as fotos somem da tela na hora e o
     servidor move os arquivos e reclassifica sozinho, sem a reanálise da
     biblioteca que o Organizar e o Desfazer precisam (pedido do usuário,
     2026-12-01). Espera só o lote fechar, para o Desfazer valer para ele. */
  async excluidas(ids) {
    const fora = new Set(ids);
    Clio.itens = Clio.itens.filter((i) => !fora.has(i.id));
    this.numeros();
    Clio.cards.preencher(Clio.visiveis());
    let org;
    do {
      await Clio.esperar(300);
      org = (await Clio.api('/api/estado')).organizar;
    } while (['organizando', 'desfazendo'].includes(org.fase) || org.feito < org.total);
    this.atualizarDesfazer(org.lote_desfazivel);
    if (org.detalhe) Clio.aviso(org.detalhe, 'erro');
  },

  atualizarDesfazer(lote) {
    Clio.$('bt-desfazer').hidden = lote === null || lote === undefined;
  },
};

Clio.app.iniciar().catch((erro) => Clio.aviso(`Não conectou à Clio: ${erro.message}`, 'erro'));
