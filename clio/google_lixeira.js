// Injetado pela CLIO (Runtime.evaluate) na página do Google Fotos, no Chrome
// próprio dela. Usa a API interna da página com a sessão do usuário (as
// mesmas chamadas do Google Photos Toolkit, xob0t, licença MIT):
// - fDcn4b: dados de um item pelo media key (nome do arquivo, dedup key);
// - XwAOJf [null, 1, dedupKeys, 3]: manda para a lixeira;
// - VrseUb: dados do item, com a data de lixeira (chave 225032867);
// - swbisb, Z5xsfc, snAcKc, OXvT9d, E1Cajb: busca por hash e álbuns (0.47.0).
// Nunca esvazia a lixeira nem tira foto de álbum.
window.__clio = (() => {
  const PARALELAS = 4;
  const global = () => window.WIZ_global_data || {};

  async function rpc(rpcid, dados) {
    const g = global();
    if (!g.SNlM0e) throw new Error('sem login no Google Fotos');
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
        if (String(erro.message).includes('não encontrado')) break;
        await new Promise((ok) => setTimeout(ok, 1500 * tentativa));
      }
    }
    throw ultimo;
  }

  async function emParalelo(itens, fn) {
    const saida = new Array(itens.length);
    let proximo = 0;
    async function trabalhador() {
      while (proximo < itens.length) {
        const n = proximo++;
        try { saida[n] = await fn(itens[n]); } catch (erro) { saida[n] = { media_key: itens[n].media_key, ok: false, motivo: String(erro.message || erro) }; }
      }
    }
    await Promise.all(Array.from({ length: Math.min(PARALELAS, itens.length) }, trabalhador));
    return saida;
  }

  const naoAchou = (erro) => String(erro && erro.message).includes('não encontrado');

  const semAcento = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

  return {
    conta() {
      const g = global();
      return { logado: !!g.SNlM0e, conta: g.oPEP7c || null, url: location.href };
    },

    // [{media_key, titulo}] -> [{media_key, dedup} | {media_key, ok: false, motivo}]
    conferir(itens) {
      return emParalelo(itens, async (item) => {
        let dados;
        try { dados = await rpc('fDcn4b', [item.media_key, 1, null, null, 1]); } catch (erro) {
          // Item que o Google não acha mais já saiu da biblioteca (lixeira ou apagado): nada a fazer.
          if (naoAchou(erro)) return { media_key: item.media_key, ok: true, fora: true, motivo: null };
          throw erro;
        }
        const info = dados?.[0] || [];
        const nome = info[2];
        const dedup = info[11];
        if (!dedup) return { media_key: item.media_key, ok: false, motivo: 'não está na sua biblioteca do Google' };
        if (nome && semAcento(nome) !== semAcento(item.titulo)) {
          return { media_key: item.media_key, ok: false, motivo: `nome diferente no Google (${nome})` };
        }
        return { media_key: item.media_key, dedup };
      });
    },

    // --- lado do Google (0.47.0) ------------------------------------------
    // swbisb: busca pelo SHA-1 do arquivo (base64 com "="), o mesmo hash que
    // o Google guarda do original enviado (conferido em 2026-12-06).
    // [sha1] -> [{sha1, media_key, dedup}] só das que estão no Google.
    async porHash(hashes) {
      const dados = await rpc('swbisb', [hashes, null, 3, 0]).catch((erro) => { if (naoAchou(erro)) return null; throw erro; });
      return (dados?.[0] || []).filter((x) => x?.[1]?.[0]).map((x) => ({ sha1: x[0], media_key: x[1][0], dedup: x[1][3] }));
    },

    // Z5xsfc: álbuns do usuário -> [{chave, titulo, n}].
    async albuns() {
      const saida = [];
      let pagina = null;
      do {
        const dados = await rpc('Z5xsfc', [pagina, null, null, null, 1, null, null, 100, [2], 5]);
        for (const a of dados?.[0] || []) {
          const x = a.at(-1)?.[72930366] || [];
          saida.push({ chave: a[0], titulo: x[1] || '', n: x[3] || 0, compartilhado: !!x[4] });
        }
        pagina = dados?.[1] || null;
      } while (pagina);
      return saida;
    },

    // snAcKc: dedup keys dos itens de um álbum.
    async itensDoAlbum(chave) {
      const saida = [];
      let pagina = null;
      do {
        const dados = await rpc('snAcKc', [chave, pagina, null, null]);
        for (const item of dados?.[1] || []) saida.push(item[3]);
        pagina = dados?.[2] || null;
      } while (pagina);
      return saida;
    },

    // OXvT9d: cria um álbum vazio e devolve a chave.
    async criarAlbum(nome) {
      const dados = await rpc('OXvT9d', [nome, null, 2]);
      if (!dados?.[0]?.[0]) throw new Error('o Google não criou o álbum');
      return dados[0][0];
    },

    // E1Cajb: põe itens da biblioteca num álbum (nunca tira).
    async adicionar(chaves, album) {
      await rpc('E1Cajb', [chaves, album]);
      return true;
    },

    // Centro do item "Importar fotos do seu computador", depois de abrir o
    // menu "Criar e adicionar fotos". O clique precisa ser de mouse de
    // verdade (CDP) para o Chrome abrir o seletor de arquivo.
    async pontoDoEnvio() {
      const visivel = (rotulo) => [...document.querySelectorAll('[aria-label]')]
        .find((e) => e.offsetParent && rotulo.test(e.getAttribute('aria-label')));
      const mais = visivel(/criar e adicionar|create and add/i);
      if (!mais) throw new Error('botão de envio não encontrado no Google Fotos');
      mais.click();
      for (let n = 0; n < 20; n++) {
        await new Promise((ok) => setTimeout(ok, 250));
        const item = visivel(/do seu computador|from your computer/i);
        if (item) { const r = item.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }
      }
      throw new Error('opção de importar do computador não apareceu');
    },

    async lixeira(dedups) {
      await rpc('XwAOJf', [null, 1, dedups, 3]);
      return true;
    },

    // [media_key] -> [{media_key, ok, motivo}]: ok = saiu da biblioteca. Na
    // prática o item na lixeira some da consulta ("não encontrado"); se ainda
    // aparecer, vale a data de lixeira (225032867).
    naLixeira(chaves) {
      return emParalelo(chaves.map((media_key) => ({ media_key })), async ({ media_key }) => {
        let dados;
        try { dados = await rpc('VrseUb', [media_key, null, null, null, null]); } catch (erro) {
          if (naoAchou(erro)) return { media_key, ok: true, motivo: null };
          throw erro;
        }
        const extra = (dados?.[0] || []).find((x) => x && typeof x === 'object' && !Array.isArray(x) && x['225032867']);
        return { media_key, ok: !!extra, motivo: extra ? null : 'não apareceu na lixeira' };
      });
    },
  };
})();
true;
