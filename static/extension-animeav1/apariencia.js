// Miraru (extensión 1.17) — la misma apariencia que Miraru (v1.22: claro u oscuro para todos; colores, con Plus).
// Se aplica al momento con lo guardado y luego se comprueba con Miraru.
(function () {
  'use strict';
  const CLARO = {'--bg': '#f5f4fb', '--bg2': '#ffffff', '--card': '#ffffff', '--card-hi': '#f0eef8', '--borde': '#d9d5ee',
                 '--borde-hi': '#c4bfe3', '--fg': '#1e1b2e', '--gris': '#5c5878'};
  const rgb = h => { const m = /^#?([\da-f]{2})([\da-f]{2})([\da-f]{2})$/i.exec(h || ''); return m ? [1, 2, 3].map(i => parseInt(m[i], 16)).join(',') : '124,58,237'; };
  function aplicar(d) {
    const s = document.documentElement.style;
    if (!d || !d.plus || !d.a) {                       // sin Plus: los colores de siempre
      ['--acento', '--acento2', '--acento-rgb', ...Object.keys(CLARO)].forEach(k => s.removeProperty(k));
      document.documentElement.removeAttribute('data-tema');
      // v1.22: claro u oscuro como Miraru, para todos (los temas y colores siguen siendo de Plus).
      if (d && d.theme === 'light') {
        for (const [k, v] of Object.entries(CLARO)) s.setProperty(k, v);
        s.setProperty('--acento', '#5b34d6');
        document.documentElement.setAttribute('data-tema', 'claro');
      }
      return;
    }
    const claro = d.theme === 'light';
    s.setProperty('--acento', claro ? (d.ink || d.a) : d.a);
    s.setProperty('--acento2', claro ? d.a : (d.b || d.a));
    s.setProperty('--acento-rgb', rgb(d.a));
    // v2.18.40: con un tema de Miraru (Negro, Océano, Niebla…) la extensión usa sus mismos colores.
    const f = d.fondo;
    if (f && f.bg) {
      const capas = {'--bg': f.bg, '--bg2': f.elev || f.card, '--card': f.card, '--card-hi': f.card2 || f.card,
                     '--borde': f.border, '--borde-hi': f.border, '--fg': f.fg, '--gris': f.muted};
      for (const [k, v] of Object.entries(capas)) { if (v) s.setProperty(k, v); else s.removeProperty(k); }
    } else {
      for (const [k, v] of Object.entries(CLARO)) { if (claro) s.setProperty(k, v); else s.removeProperty(k); }
    }
    document.documentElement.setAttribute('data-tema', claro ? 'claro' : 'oscuro');
  }
  try {
    chrome.storage.local.get('miraruApariencia').then(r => aplicar(r && r.miraruApariencia)).catch(() => {});
    chrome.runtime.sendMessage({tipo: 'apariencia'}).then(aplicar).catch(() => {});
  } catch (_) { /* fuera de la extensión */ }
  self.MiraruApariencia = {aplicar};
})();
