// Mundo isolado: pede a fila à CLIO (pelo service worker), mostra o painel
// e repassa a ordem para pagina.js, que roda no mundo da página (onde estão
// o token e as chamadas internas do Google Fotos).
(() => {
  const ORIGEM = 'clio-google';
  let fila = [];
  let painel = null;

  const enviar = (mensagem) => new Promise((ok) => chrome.runtime.sendMessage(mensagem, ok));

  function criarPainel() {
    const hospedeiro = document.createElement('div');
    hospedeiro.style.cssText = 'position:fixed;right:20px;bottom:20px;z-index:2147483647';
    const sombra = hospedeiro.attachShadow({ mode: 'open' });
    sombra.innerHTML = `
      <style>
        .caixa { font: 14px/1.4 system-ui, sans-serif; color: #f1efe9; background: #1a1a1d; border: 1px solid #d4af6a;
                 border-radius: 12px; padding: 14px 16px; width: 300px; box-shadow: 0 8px 30px rgba(0,0,0,.45); }
        .topo { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
        b { color: #d4af6a; }
        .fechar { background: none; border: 0; color: #8f8d8a; font-size: 18px; cursor: pointer; }
        .texto { color: #d9d9dc; margin: 0 0 10px; }
        .trilho { height: 6px; background: #28282c; border-radius: 3px; overflow: hidden; margin: 8px 0; display: none; }
        .barra { height: 100%; width: 0; background: #d4af6a; transition: width .3s; }
        button.acao { width: 100%; padding: 8px; border-radius: 8px; border: 1px solid #4a2a30; background: #2a1a1e;
                      color: #e5737f; font: inherit; font-weight: 600; cursor: pointer; }
        button.acao:disabled { opacity: .5; cursor: default; }
      </style>
      <div class="caixa">
        <div class="topo"><b>CLIO</b><button class="fechar" title="Fechar">×</button></div>
        <p class="texto"></p>
        <div class="trilho"><div class="barra"></div></div>
        <button class="acao"></button>
      </div>`;
    sombra.querySelector('.fechar').addEventListener('click', () => hospedeiro.remove());
    sombra.querySelector('.acao').addEventListener('click', apagar);
    document.body.appendChild(hospedeiro);
    return sombra;
  }

  function mostrar(texto, botao, pct = null) {
    painel ||= criarPainel();
    painel.querySelector('.texto').textContent = texto;
    const acao = painel.querySelector('.acao');
    acao.textContent = botao || '';
    acao.style.display = botao ? '' : 'none';
    acao.disabled = false;
    painel.querySelector('.trilho').style.display = pct === null ? 'none' : 'block';
    if (pct !== null) painel.querySelector('.barra').style.width = `${pct}%`;
  }

  async function carregar() {
    const resposta = await enviar({ tipo: 'fila' });
    if (!resposta || !resposta.ok) return;   // CLIO fechada: nada aparece
    fila = resposta.dados.itens || [];
    if (fila.length) mostrar(`${fila.length} fotos descartadas na CLIO para a lixeira do Google Fotos.`, `Mover ${fila.length} para a lixeira`);
  }

  function apagar() {
    painel.querySelector('.acao').disabled = true;
    mostrar('Conferindo cada foto no Google...', null, 0);
    window.postMessage({ origem: ORIGEM, tipo: 'apagar', itens: fila }, location.origin);
  }

  window.addEventListener('message', async (evento) => {
    const dados = evento.data;
    if (evento.source !== window || !dados || dados.origem !== ORIGEM || dados.tipo === 'apagar') return;
    if (dados.tipo === 'andamento') {
      mostrar(dados.texto, null, dados.pct);
    } else if (dados.tipo === 'fim') {
      const resposta = await enviar({ tipo: 'resultado', resultados: dados.resultados });
      const ok = dados.resultados.filter((r) => r.ok).length;
      const falhas = dados.resultados.length - ok;
      mostrar(`${ok} na lixeira do Google${falhas ? ` · ${falhas} não foram (veja na CLIO)` : ''}.` +
        (resposta && resposta.ok ? '' : ' A CLIO não recebeu o resultado.'), null, 100);
      fila = [];
    } else if (dados.tipo === 'erro') {
      mostrar(dados.texto, `Tentar de novo`);
    }
  });

  carregar();
})();
