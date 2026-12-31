/* Utilidades compartilhadas e estado global da interface. */
window.Clio = {
  catalogo: null,      // {grupos, categorias}
  itens: [],           // arquivos analisados (ou da Demo)
  demo: false,
  raiz: null,
  separado: false,
  filtro: { pessoa: null },   // filtro por pessoa (marcações do Google)
};

/* Postel: compara nomes sem acento e sem diferença de maiúsculas. */
Clio.normalizar = (texto) => (texto || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();

/* Itens que a tela mostra (com o filtro de pessoa aplicado). */
Clio.visiveis = function () {
  const pessoa = Clio.filtro.pessoa;
  return pessoa ? Clio.itens.filter((i) => (i.pessoas || []).includes(pessoa)) : Clio.itens;
};

Clio.$ = (id) => document.getElementById(id);

/* Texto que vem de fora (nome de arquivo, álbum, jogo, pessoa) antes de entrar no HTML. */
Clio.esc = (texto) => String(texto ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/* Abre o Explorer com o arquivo selecionado; não mexe no arquivo. */
Clio.mostrarNaPasta = async function (id) {
  try { await Clio.api(`/api/mostrar/${id}`, { method: 'POST' }); } catch (erro) { Clio.aviso(erro.message, 'erro'); }
};

Clio.api = async function (caminho, opcoes = {}) {
  const resposta = await fetch(caminho, {
    headers: { 'Content-Type': 'application/json' },
    ...opcoes,
    body: opcoes.body ? JSON.stringify(opcoes.body) : undefined,
  });
  const dados = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw new Error(dados.detail || `Erro ${resposta.status}`);
  return dados;
};

/* Tudo que a tela mostra de erro ou aviso vai também para o log da CLIO
   (pedido do usuário: "pode pôr logs em tudo para você acompanhar"). */
Clio.log = function (texto, nivel = 'info') {
  try {
    fetch('/api/log', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ nivel, texto: String(texto) }) }).catch(() => {});
  } catch { /* sem servidor: nada a fazer */ }
};
window.addEventListener('error', (e) => Clio.log(`JS: ${e.message} (${(e.filename || '').split('/').pop()}:${e.lineno})`, 'erro'));
window.addEventListener('unhandledrejection', (e) => Clio.log(`JS (promessa): ${e.reason && (e.reason.stack || e.reason.message || e.reason)}`, 'erro'));

Clio.aviso = function (texto, tipo = '', acao = null) {
  Clio.log(`aviso${tipo ? ` (${tipo})` : ''}: ${texto}`, tipo === 'erro' ? 'erro' : 'info');
  const el = Clio.$('aviso');
  el.textContent = texto;
  el.className = `aviso ${tipo}`;
  if (acao) {
    const botao = document.createElement('button');
    botao.className = 'aviso-acao';
    botao.textContent = acao.rotulo;
    botao.addEventListener('click', () => { el.hidden = true; acao.executar(); });
    el.appendChild(botao);
  }
  el.hidden = false;
  clearTimeout(Clio._avisoTimer);
  Clio._avisoTimer = setTimeout(() => { el.hidden = true; }, tipo === 'erro' || acao ? 6000 : 3500);
};

Clio.formatarBytes = function (bytes) {
  if (bytes >= 1e9) return `${Clio.formatarNumero(bytes / 1e9, 1)} GB`;
  if (bytes >= 1e7) return `${Math.round(bytes / 1e6)} MB`;
  if (bytes >= 1e6) return `${Clio.formatarNumero(bytes / 1e6, 1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1e3))} KB`;
};

/* Todo número de tela passa por aqui: ponto a cada 3 casas e vírgula no decimal. */
Clio.formatarNumero = (n, casas = 0) =>
  n.toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });

Clio.urlMiniatura = (item) => item.dataUrl || (item.miniatura ? `/api/miniatura/${item.id}` : null);

/* Elemento de imagem (ou bloco com o tipo, se não houver miniatura). */
Clio.imagem = function (item) {
  const url = Clio.urlMiniatura(item);
  if (url) {
    const img = document.createElement('img');
    img.src = url;
    img.loading = 'lazy';
    img.decoding = 'async';
    img.alt = '';
    return img;
  }
  const falso = document.createElement('div');
  falso.className = 'falso';
  return falso;
};

Clio.categoria = (id) => Clio.catalogo.categorias.find((c) => c.id === id);
Clio.grupoDe = (categoriaId) => Clio.catalogo.grupos.find((g) => g.id === Clio.categoria(categoriaId).grupo);

Clio.esperar = (ms) => new Promise((r) => setTimeout(r, ms));
