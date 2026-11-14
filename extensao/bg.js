// Fala com a CLIO (127.0.0.1:8795). Só o service worker tem a permissão de
// host para a porta local; a página do Google não fala com a CLIO direto.
const CLIO = 'http://127.0.0.1:8795';

async function pedir(caminho, opcoes = {}) {
  const resposta = await fetch(CLIO + caminho, {
    headers: { 'Content-Type': 'application/json' },
    ...opcoes,
  });
  if (!resposta.ok) throw new Error(`CLIO respondeu ${resposta.status}`);
  return resposta.json();
}

chrome.runtime.onMessage.addListener((mensagem, _remetente, responder) => {
  const tarefas = {
    fila: () => pedir('/api/google/fila'),
    resultado: () => pedir('/api/google/resultado', { method: 'POST', body: JSON.stringify({ resultados: mensagem.resultados }) }),
  };
  const tarefa = tarefas[mensagem.tipo];
  if (!tarefa) return false;
  tarefa().then((dados) => responder({ ok: true, dados }), (erro) => responder({ ok: false, erro: String(erro.message || erro) }));
  return true;   // resposta assíncrona
});
