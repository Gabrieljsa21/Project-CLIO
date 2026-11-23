/* Demo: biblioteca falsa desenhada em canvas. Não toca em nenhum arquivo. */
Clio.gerarDemo = function () {
  const desenhos = {
    selfies: [['#f2c6a0', '#8a5a44'], '🤳', 22], grupos: [['#f7d9a8', '#c97b5a'], '👨‍👩‍👧', 18],
    retratos: [['#e8d5c4', '#6b4c3b'], '🙂', 20], comida: [['#f4a259', '#bc4b51'], '🍝', 26],
    pets: [['#c9b79c', '#6f5e53'], '🐶', 20], festas: [['#3d2c8d', '#c84b9e'], '🎉', 14],
    dia_a_dia: [['#9aa5b1', '#52606d'], '☕', 40], paisagens: [['#8ecae6', '#219ebc'], '⛰️', 24],
    cidade: [['#adb5bd', '#495057'], '🏙️', 16], viagens: [['#ffd166', '#06d6a0'], '✈️', 14],
    prints: [['#f8f9fa', '#ced4da'], '📱', 30], documentos: [['#fefae0', '#d4a373'], '🧾', 12],
    jogos: [['#3a0ca3', '#4361ee'], '🎮', 22], artes: [['#ffbe0b', '#fb5607'], '🎨', 18],
    video_curto: [['#22223b', '#4a4e69'], '▶️', 14],
    video_medio: [['#1b263b', '#415a77'], '🎬', 9], video_longo: [['#0d1b2a', '#1b263b'], '🎞️', 4],
    duplicatas: [['#cfd8dc', '#90a4ae'], '⧉', 16], quase_iguais: [['#b0bec5', '#78909c'], '≈', 12],
    borradas: [['#9e9e9e', '#bdbdbd'], '〰️', 8], outros: [['#424242', '#616161'], '📄', 5],
  };
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 96;
  const ctx = canvas.getContext('2d');
  const itens = [];
  let id = 1;
  for (const [categoria, [[c1, c2], simbolo, quantidade]] of Object.entries(desenhos)) {
    for (let i = 0; i < quantidade; i++) {
      const grad = ctx.createLinearGradient(0, 0, 96 * Math.random(), 96);
      grad.addColorStop(0, c1);
      grad.addColorStop(1, c2);
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, 96, 96);
      if (categoria === 'borradas') ctx.filter = 'blur(3px)';
      ctx.font = `${40 + Math.random() * 16}px "Segoe UI Emoji", sans-serif`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(simbolo, 48 + (Math.random() - 0.5) * 20, 50 + (Math.random() - 0.5) * 20);
      ctx.filter = 'none';
      const video = categoria.startsWith('video');
      itens.push({
        id: id++, nome: `${video ? 'VID' : 'IMG'}_${String(1000 + id)}.${video ? 'mp4' : 'jpg'}`,
        tipo: categoria === 'outros' ? 'outro' : video ? 'video' : 'foto',
        tamanho: Math.round((video ? 40e6 : 3e6) * (0.4 + Math.random())),
        categoria, dataUrl: canvas.toDataURL('image/jpeg', 0.8),
      });
    }
  }
  return itens;
};
