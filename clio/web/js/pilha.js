/* A pilha central: espiral de girassol inclinada que gira devagar, e o voo de
   cada polaroid até o card da categoria (só transform + requestAnimationFrame). */
Clio.pilha = {
  MAX: 320,              // polaroids desenhadas; os contadores usam o total real
  INCLINACAO: 54,        // graus no eixo X
  JANELA_LANCAMENTO: 5200,
  DURACAO_VOO: 950,
  angulo: 0,
  girando: false,
  polaroids: [],         // {el, item}
  voos: [],
  separando: false,

  /* Amostra proporcional por categoria, ao menos 1 de cada categoria presente. */
  amostrar(itens) {
    if (itens.length <= this.MAX) return itens.slice();
    const porCategoria = {};
    for (const item of itens) (porCategoria[item.categoria] ||= []).push(item);
    const escolhidos = [];
    for (const lista of Object.values(porCategoria)) {
      const n = Math.max(1, Math.round((lista.length / itens.length) * this.MAX));
      const passo = lista.length / n;
      for (let i = 0; i < n; i++) escolhidos.push(lista[Math.floor(i * passo)]);
    }
    return escolhidos;
  },

  montar(itens) {
    const disco = Clio.$('disco');
    disco.innerHTML = '';
    Clio.$('voo').innerHTML = '';
    this.voos = [];
    this.separando = false;
    const amostra = this.amostrar(itens).sort(() => Math.random() - 0.5);
    const pilha = Clio.$('pilha');
    const raio = Math.min(pilha.clientWidth, pilha.clientHeight) * 0.42;
    const ouro = Math.PI * (3 - Math.sqrt(5));   // ângulo de ouro: espiral de girassol
    const c = raio / Math.sqrt(Math.max(amostra.length, 1));
    this.polaroids = amostra.map((item, i) => {
      const el = document.createElement('div');
      el.className = 'polaroid';
      el.appendChild(Clio.imagem(item));
      const r = c * Math.sqrt(i + 0.5);
      const t = i * ouro;
      const giro = (Math.random() - 0.5) * 50;
      el.style.transform = `translate(${r * Math.cos(t)}px, ${r * Math.sin(t)}px) rotate(${giro}deg) translateZ(${(amostra.length - i) * 0.02}px)`;
      disco.appendChild(el);
      return { el, item, giro };
    });
    this.iniciarGiro();
    return this.polaroids.map((p) => p.item);
  },

  limpar() {
    Clio.$('disco').innerHTML = '';
    Clio.$('voo').innerHTML = '';
    this.polaroids = [];
    this.voos = [];
  },

  iniciarGiro() {
    if (this.girando) return;
    this.girando = true;
    const disco = Clio.$('disco');
    const passo = () => {
      this.angulo = (this.angulo + 0.06) % 360;
      disco.style.transform = `rotateX(${this.INCLINACAO}deg) rotateZ(${this.angulo}deg)`;
      requestAnimationFrame(passo);
    };
    requestAnimationFrame(passo);
  },

  /* Lança cada polaroid num arco até o card; devagar no começo, mais rápido
     no fim (intervalo proporcional a raiz de i). */
  separar({ aoPousar, aoTerminar }) {
    if (this.separando || !this.polaroids.length) return;
    this.separando = true;
    const n = this.polaroids.length;
    const inicio = performance.now();
    const fila = this.polaroids.map((p, i) => ({ ...p, lancarEm: inicio + this.JANELA_LANCAMENTO * Math.sqrt(i / n) }));
    const camada = Clio.$('voo');
    let restantes = n;

    const quadro = (agora) => {
      while (fila.length && fila[0].lancarEm <= agora) {
        const p = fila.shift();
        const caixa = p.el.getBoundingClientRect();
        const voador = p.el.cloneNode(true);
        voador.style.transform = '';
        camada.appendChild(voador);
        p.el.classList.add('saiu');
        const alvo = Clio.cards.alvo(p.item.categoria);
        const de = { x: caixa.left + caixa.width / 2 - 19, y: caixa.top + caixa.height / 2 - 22 };
        const para = { x: alvo.x - 6, y: alvo.y - 9 };
        const meio = {
          x: (de.x + para.x) / 2 + (Math.random() - 0.5) * 120,
          y: Math.min(de.y, para.y) - 80 - Math.random() * 140,
        };
        this.voos.push({ voador, item: p.item, de, meio, para, giro: p.giro, inicio: agora });
      }
      this.voos = this.voos.filter((v) => {
        const t = Math.min(1, (agora - v.inicio) / this.DURACAO_VOO);
        const e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;   // easeInOutQuad
        const u = 1 - e;
        const x = u * u * v.de.x + 2 * u * e * v.meio.x + e * e * v.para.x;
        const y = u * u * v.de.y + 2 * u * e * v.meio.y + e * e * v.para.y;
        const escala = 1 - 0.32 * e;
        v.voador.style.transform = `translate(${x}px, ${y}px) rotate(${v.giro * u}deg) scale(${escala})`;
        if (t >= 1) {
          v.voador.remove();
          aoPousar(v.item);
          restantes -= 1;
          return false;
        }
        return true;
      });
      if (restantes > 0) requestAnimationFrame(quadro);
      else { this.separando = false; aoTerminar(); }
    };
    requestAnimationFrame(quadro);
  },
};
