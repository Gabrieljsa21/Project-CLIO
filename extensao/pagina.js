// Mundo da página: usa a API interna do Google Fotos com a sessão do usuário
// (a mesma do Google Photos Toolkit, xob0t, licença MIT). Para cada foto da
// fila: consulta pelo media key (`fDcn4b`), confere se o nome bate com o do
// Takeout e pega o dedup key; depois manda para a lixeira em lotes
// (`XwAOJf`) e confere (`VrseUb`, data da lixeira). Nunca esvazia a lixeira.
(() => {
  const ORIGEM = 'clio-google';
  const LOTE = 100;
  const PARALELAS = 4;

  const global = () => window.WIZ_global_data || {};

  async function rpc(rpcid, dados) {
    const g = global();
    if (!g.SNlM0e) throw new Error('Sessão do Google Fotos não encontrada (entre na conta e recarregue)');
    const corpo = `f.req=${encodeURIComponent(JSON.stringify([[[rpcid, JSON.stringify(dados), null, 'generic']]]))}` +
      `&at=${encodeURIComponent(g.SNlM0e)}&`;
    const params = new URLSearchParams({
      rpcids: rpcid, 'source-path': location.pathname, 'f.sid': g.FdrFJe, bl: g.cfb2h, pageId: 'none', rt: 'c',
    });
    let ultimo = null;
    for (let tentativa = 1; tentativa <= 3; tentativa++) {
      try {
        const resposta = await fetch(`https://photos.google.com${g.eptZe || '/'}data/batchexecute?${params}`, {
          method: 'POST', credentials: 'include', body: corpo,
          headers: { 'content-type': 'application/x-www-form-urlencoded;charset=UTF-8' },
        });
        if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
        const linha = (await resposta.text()).split('\n').find((l) => l.includes('wrb.fr'));
        if (!linha) throw new Error('resposta sem dados');
        const envelope = JSON.parse(linha);
        if (!envelope?.[0]?.[2]) throw new Error('item não encontrado');
        return JSON.parse(envelope[0][2]);
      } catch (erro) {
        ultimo = erro;
        if (String(erro.message).includes('não encontrado')) break;   // não adianta repetir
        await new Promise((ok) => setTimeout(ok, 1500 * tentativa));
      }
    }
    throw ultimo;
  }

  const semAcento = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

  async function consultar(item) {
    const dados = await rpc('fDcn4b', [item.media_key, 1, null, null, 1]);
    const info = dados?.[0] || [];
    const nome = info[2];
    const dedup = info[11];
    if (!dedup) return { ...item, ok: false, motivo: 'não está na sua biblioteca do Google' };
    if (nome && semAcento(nome) !== semAcento(item.titulo)) {
      return { ...item, ok: false, motivo: `nome diferente no Google (${nome})` };
    }
    return { ...item, dedup };
  }

  async function emParalelo(itens, fn, aoAvancar) {
    const saida = new Array(itens.length);
    let proximo = 0;
    let feitos = 0;
    async function trabalhador() {
      while (proximo < itens.length) {
        const n = proximo++;
        try { saida[n] = await fn(itens[n]); } catch (erro) { saida[n] = { ...itens[n], ok: false, motivo: String(erro.message || erro) }; }
        aoAvancar(++feitos);
      }
    }
    await Promise.all(Array.from({ length: Math.min(PARALELAS, itens.length) }, trabalhador));
    return saida;
  }

  const avisar = (mensagem) => window.postMessage({ origem: ORIGEM, ...mensagem }, location.origin);

  async function apagar(itens) {
    const total = itens.length;
    const conferidos = await emParalelo(itens, consultar, (n) =>
      avisar({ tipo: 'andamento', texto: `Conferindo ${n} de ${total}`, pct: Math.round((n / total) * 40) }));
    const prontos = conferidos.filter((i) => i.dedup);
    const resultados = conferidos.filter((i) => !i.dedup).map(({ media_key, motivo }) => ({ media_key, ok: false, motivo }));
    for (let i = 0; i < prontos.length; i += LOTE) {
      const lote = prontos.slice(i, i + LOTE);
      try {
        await rpc('XwAOJf', [null, 1, lote.map((p) => p.dedup), 3]);
      } catch (erro) {
        resultados.push(...lote.map((p) => ({ media_key: p.media_key, ok: false, motivo: `lixeira: ${erro.message}` })));
        continue;
      }
      // confere: o item na lixeira tem data de lixeira (225032867)
      const conferidas = await emParalelo(lote, async (p) => {
        const dados = await rpc('VrseUb', [p.media_key, null, null, null, null]);
        const extra = (dados?.[0] || []).find((x) => x && typeof x === 'object' && !Array.isArray(x) && x['225032867']);
        return { media_key: p.media_key, ok: !!extra, motivo: extra ? null : 'não apareceu na lixeira' };
      }, () => {});
      resultados.push(...conferidas.map((c) => ({ media_key: c.media_key, ok: !!c.ok, motivo: c.motivo })));
      const feitos = Math.min(i + LOTE, prontos.length);
      avisar({ tipo: 'andamento', texto: `Na lixeira: ${feitos} de ${prontos.length}`, pct: 40 + Math.round((feitos / prontos.length) * 60) });
    }
    avisar({ tipo: 'fim', resultados });
  }

  window.addEventListener('message', (evento) => {
    const dados = evento.data;
    if (evento.source !== window || !dados || dados.origem !== ORIGEM || dados.tipo !== 'apagar') return;
    apagar(dados.itens || []).catch((erro) => avisar({ tipo: 'erro', texto: String(erro.message || erro) }));
  });
})();
