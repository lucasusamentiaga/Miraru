// v1.23: «Mi semana en Miraru», una imagen para compartir (redes, Discord, WhatsApp).
//
// Se dibuja en un canvas de 1080×1350 (4:5, lo que mejor encaja en el muro de
// Instagram, en Discord y en los chats) con la identidad de Miraru: negro
// azulado, el sello carmesí, Space Grotesk en los números y una sola luz
// violeta. Al pulsar «Compartir» se copia al portapapeles; si el navegador no
// deja, se descarga. No sale nada de tu PC: la imagen la pegas tú donde quieras.
(function (g) {
  'use strict';

  const W = 1080, H = 1350, M = 88;
  const C = {bg: '#0a0812', fg: '#edecf4', gris: '#a49dc0', linea: '#2b2542', acento: '#a855f7'};

  // Las filas de la tarjeta: solo lo que tiene algo esta semana.
  function filas(d, tr) {
    const t = tr || (s => s);
    const out = [];
    if (d && d.episodios > 0) out.push({n: d.episodios, txt: t(d.episodios === 1 ? 'episodio de anime' : 'episodios de anime')});
    if (d && d.capitulos > 0) out.push({n: d.capitulos, txt: t(d.capitulos === 1 ? 'capítulo de manga' : 'capítulos de manga')});
    if (d && d.series > 0) out.push({n: d.series, txt: t(d.series === 1 ? 'episodio o peli' : 'episodios y pelis')});
    return out;
  }

  // «11–17 dic.» en el idioma de la extensión.
  function rango(lang, hoy) {
    const fin = hoy || new Date();
    const ini = new Date(fin.getTime() - 6 * 86400000);
    try {
      const f = new Intl.DateTimeFormat(lang || 'es', {day: 'numeric', month: 'short'});
      if (f.formatRange) return f.formatRange(ini, fin);
      return f.format(ini) + ' – ' + f.format(fin);
    } catch (_) {
      return ini.toLocaleDateString() + ' – ' + fin.toLocaleDateString();
    }
  }

  // Encoge el texto hasta que quepa en el ancho (nunca se sale de la tarjeta).
  function ajustar(ctx, txt, peso, tam, familia, ancho, minimo) {
    let t = tam;
    ctx.font = `${peso} ${t}px ${familia}`;
    while (t > minimo && ctx.measureText(txt).width > ancho) {
      t -= 2;
      ctx.font = `${peso} ${t}px ${familia}`;
    }
    return t;
  }

  async function cargarImagen(src) {
    return new Promise(res => {
      const im = new Image();
      im.onload = () => res(im);
      im.onerror = () => res(null);
      im.src = src;
    });
  }

  async function dibujar(canvas, d, opt) {
    const tr = (opt && opt.tr) || (s => s);
    const lang = (opt && opt.lang) || 'es';
    const TIT = '"Space Grotesk", "Inter", system-ui, sans-serif';
    const TXT = '"Inter", system-ui, "Segoe UI", sans-serif';
    try {
      if (g.document && document.fonts) {
        await Promise.all([document.fonts.load(`700 120px ${TIT}`), document.fonts.load(`600 40px ${TXT}`),
                           document.fonts.load(`400 34px ${TXT}`)]);
      }
    } catch (_) { /* sin fuentes: las del sistema */ }
    canvas.width = W; canvas.height = H;
    const ctx = canvas.getContext('2d');

    // Fondo y una sola luz violeta detrás del sello.
    ctx.fillStyle = C.bg; ctx.fillRect(0, 0, W, H);
    const luz = ctx.createRadialGradient(170, 150, 0, 170, 150, 620);
    luz.addColorStop(0, 'rgba(124,58,237,.34)'); luz.addColorStop(1, 'rgba(124,58,237,0)');
    ctx.fillStyle = luz; ctx.fillRect(0, 0, W, H);

    // Sello y nombre.
    const sello = opt && opt.sello ? await cargarImagen(opt.sello) : null;
    if (sello) ctx.drawImage(sello, M, M, 104, 104);
    ctx.fillStyle = C.fg; ctx.textBaseline = 'middle';
    ctx.font = `700 46px ${TIT}`;
    ctx.fillText('Miraru', sello ? M + 132 : M, M + 52);

    // Título y fechas.
    ctx.textBaseline = 'alphabetic';
    const titulo = tr('Mi semana');
    ajustar(ctx, titulo, 700, 128, TIT, W - 2 * M, 72);
    ctx.fillStyle = C.fg; ctx.fillText(titulo, M, 398);
    ctx.fillStyle = C.acento; ctx.beginPath(); ctx.arc(M + 9, 458, 9, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = C.gris; ctx.font = `400 38px ${TXT}`;
    ctx.fillText(rango(lang, opt && opt.hoy), M + 34, 471);

    // Las cifras: número grande y, a su lado, qué es.
    const fs = filas(d, tr);
    // Con pocas cifras, más grandes y centradas en el hueco (no queda un vacío abajo).
    const alto = fs.length >= 3 ? 196 : fs.length === 2 ? 250 : 330;
    const tamNum = fs.length >= 3 ? 150 : fs.length === 2 ? 190 : 260;
    let y = 560 + Math.max(0, (H - 196 - 560 - alto * fs.length) / 2 - 20);
    fs.forEach((f, i) => {
      if (i) { ctx.fillStyle = C.linea; ctx.fillRect(M, y, W - 2 * M, 2); }
      const base = y + alto - 52;
      const num = String(f.n);
      ctx.fillStyle = C.fg;
      ajustar(ctx, num, 700, tamNum, TIT, 460, 90);
      ctx.fillText(num, M, base);
      const x = M + ctx.measureText(num).width + 32;
      ctx.fillStyle = C.gris;
      ajustar(ctx, f.txt, 600, 44, TXT, W - M - x, 26);
      ctx.fillText(f.txt, x, base - 8);
      y += alto;
    });

    // Pie: qué es Miraru y dónde conseguirlo.
    ctx.fillStyle = C.linea; ctx.fillRect(M, H - 196, W - 2 * M, 2);
    ctx.fillStyle = C.fg;
    ajustar(ctx, tr('Anime, manga, series y pelis en un solo sitio'), 600, 36, TXT, W - 2 * M, 24);
    ctx.fillText(tr('Anime, manga, series y pelis en un solo sitio'), M, H - 128);
    ctx.fillStyle = C.gris;
    ajustar(ctx, tr('Miraru, gratis en la Microsoft Store'), 400, 32, TXT, W - 2 * M, 22);
    ctx.fillText(tr('Miraru, gratis en la Microsoft Store'), M, H - 80);
    return canvas;
  }

  // Copia la imagen; si el navegador no deja, la descarga. Devuelve 'copiada' o 'descargada'.
  async function compartir(canvas) {
    const blob = await new Promise(r => canvas.toBlob(r, 'image/png'));
    if (!blob) throw new Error('sin imagen');
    try {
      if (g.ClipboardItem && navigator.clipboard && navigator.clipboard.write) {
        await navigator.clipboard.write([new ClipboardItem({'image/png': blob})]);
        return 'copiada';
      }
    } catch (_) { /* sin permiso: se descarga */ }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'mi-semana-miraru.png';
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    return 'descargada';
  }

  const api = {W, H, filas, rango, dibujar, compartir};
  if (typeof module !== 'undefined') module.exports = api;
  else g.MiraruTarjeta = api;
})(typeof self !== 'undefined' ? self : this);
