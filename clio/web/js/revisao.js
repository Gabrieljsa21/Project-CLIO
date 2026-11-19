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

Clio.revisao = {
  abrir(categoriaId) {
    // Duplicatas e quase iguais: revisão grupo a grupo (ficar com o melhor).
    if (['duplicatas', 'quase_iguais'].includes(categoriaId) && !Clio.demo) {
      Clio.comparar.abrir(categoriaId);
      return;
    }
    const cat = Clio.categoria(categoriaId);
    const itens = Clio.visiveis().filter((i) => i.categoria === categoriaId);
    if (!itens.length) return;
    const opcoes = Clio.catalogo.categorias
      .filter((c) => c.id !== categoriaId)
      .map((c) => `<option value="${c.id}">${Clio.grupoDe(c.id).nome} · ${c.nome}</option>`).join('');
    const modal = Clio.modal.abrir(`
      <div class="modal-topo">
        <h2>${cat.nome} <span class="contador" style="--cor:${Clio.grupoDe(categoriaId).cor}">${Clio.formatarNumero(itens.length)}</span>
          <span class="info" title="Clique nas fotos que estão no lugar errado e escolha a categoria certa. A correção vale nas próximas análises.">ⓘ</span></h2>
        <button class="fechar" data-fechar title="Fechar (Esc)">×</button>
      </div>
      <div class="modal-corpo"><div class="grade"></div></div>
      <div class="modal-rodape">
        <span class="espaco" id="rev-selecao">Nenhuma selecionada</span>
        <select id="rev-destino">${opcoes}${Clio.demo ? '' : '<option value="">Devolver para a IA</option>'}</select>
        <button class="bt principal" id="rev-mover" disabled title="Só muda a categoria na CLIO; o arquivo fica onde está">Mudar categoria</button>
      </div>`);
    const grade = modal.querySelector('.grade');
    const marcados = new Set();
    const atualizar = () => {
      Clio.$('rev-selecao').textContent = marcados.size ? `${marcados.size} selecionada(s)` : 'Nenhuma selecionada';
      Clio.$('rev-mover').disabled = marcados.size === 0;
    };
    for (const item of itens) {
      const el = document.createElement('div');
      el.className = 'miniatura';
      el.title = item.caminho || item.nome;
      if (Clio.urlMiniatura(item)) el.appendChild(Clio.imagem(item));
      else { el.classList.add('sem-imagem'); el.textContent = item.nome; }
      const legenda = document.createElement('div');
      legenda.className = 'legenda';
      legenda.textContent = item.nome;
      el.appendChild(legenda);
      if (item.categoria_manual) {
        const selo = document.createElement('span');
        selo.className = 'selo';
        selo.textContent = 'Manual';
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
      el.addEventListener('click', () => {
        if (marcados.has(item.id)) marcados.delete(item.id); else marcados.add(item.id);
        el.classList.toggle('marcada');
        atualizar();
      });
      grade.appendChild(el);
    }
    Clio.$('rev-mover').addEventListener('click', async () => {
      const destino = Clio.$('rev-destino').value || null;
      try {
        await Clio.app.corrigirCategoria([...marcados], destino);
        Clio.modal.fechar();
        Clio.aviso(`Categoria de ${marcados.size} alterada`, 'ok');
      } catch (erro) {
        Clio.aviso(erro.message, 'erro');
      }
    });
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
          <span class="info" title="Os arquivos vão para a pasta Clio, dentro da pasta escolhida, separados por grupo e categoria. Nada é apagado nem sobrescrito, e o Desfazer volta tudo.">ⓘ</span></h2>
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
