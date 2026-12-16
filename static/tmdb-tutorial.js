/* Miraru — tutorial para conectar TMDB (v2.18.41).
   Cuatro pasos con un dibujo de lo que vas a ver en la web de TMDB, un botón
   que abre justo esa página y, al final, el cuadro para pegar la clave que te
   dice al momento si es la buena (la corta) o el token largo.
   Textos en 5 idiomas aquí mismo (las frases llevan enlaces y negritas: el
   traductor de la página no puede unirlas).                                   */
(function () {
  'use strict';
  const SU = 'https://www.themoviedb.org/signup', SA = 'https://www.themoviedb.org/settings/api';
  const T = {
    es: {h: 'Conecta Series y pelis en 2 minutos', s: 'Miraru usa TMDB, la gran base de datos de cine y series, para buscar y poner portadas. Es gratis: solo necesitas una clave tuya. Sigue estos 4 pasos.',
      chip: '2 minutos · gratis',
      p: [
        {t: 'Crea tu cuenta en TMDB', d: 'Regístrate y confirma el correo que te mandan.', b: 'Abrir registro'},
        {t: 'Ve a Ajustes › API', d: 'Con la sesión iniciada, abre la página de la API y pulsa «Crear».', b: 'Abrir la página de la API'},
        {t: 'Rellena el formulario', d: 'Elige «Developer», acepta y pon datos sencillos. Vale cualquier web, como http://localhost.'},
        {t: 'Copia la clave corta', d: 'Verás dos valores. Copia el primero: la «Clave de la API», de 32 letras y números.'},
      ],
      m: {user: 'Usuario', pass: 'Contraseña', mail: 'Correo', reg: 'Registrarse', perfil: 'Perfil', ajustes: 'Ajustes', api: 'API', crear: 'Crear',
          tipo: 'Tipo', nombre: 'Nombre', uso: 'Uso', personal: 'Personal', clave: 'Clave de la API', token: 'Token de acceso de lectura a la API', esta: 'Esta', no: 'Esta no'},
      pega: 'Pega aquí tu clave', ph: 'Pega aquí la Clave de la API (32 caracteres)', b: 'Conectar',
      ok: 'Tiene buena pinta: 32 caracteres.', largo: 'Eso es el token largo. Copia la «Clave de la API», la corta de arriba.', cuenta: '{n} de 32 caracteres',
      n: 'La clave se guarda solo en este PC. No se comparte con nadie.', ayuda: '¿Cómo consigo una clave nueva?'},
    en: {h: 'Connect Series & movies in 2 minutes', s: 'Miraru uses TMDB, the big movie and TV database, to search and show posters. It\'s free: you just need your own key. Follow these 4 steps.',
      chip: '2 minutes · free',
      p: [
        {t: 'Create your TMDB account', d: 'Sign up and confirm the email they send you.', b: 'Open sign-up'},
        {t: 'Go to Settings › API', d: 'While signed in, open the API page and click "Create".', b: 'Open the API page'},
        {t: 'Fill in the form', d: 'Choose "Developer", accept and enter simple details. Any website works, such as http://localhost.'},
        {t: 'Copy the short key', d: 'You\'ll see two values. Copy the first one: the "API Key", 32 letters and numbers.'},
      ],
      m: {user: 'Username', pass: 'Password', mail: 'Email', reg: 'Sign up', perfil: 'Profile', ajustes: 'Settings', api: 'API', crear: 'Create',
          tipo: 'Type', nombre: 'Name', uso: 'Use', personal: 'Personal', clave: 'API Key', token: 'API Read Access Token', esta: 'This one', no: 'Not this'},
      pega: 'Paste your key here', ph: 'Paste the API Key here (32 characters)', b: 'Connect',
      ok: 'Looks right: 32 characters.', largo: 'That\'s the long token. Copy the "API Key", the short one above it.', cuenta: '{n} of 32 characters',
      n: 'The key is only stored on this PC. It\'s never shared.', ayuda: 'How do I get a new key?'},
    pt: {h: 'Conecte Séries e filmes em 2 minutos', s: 'O Miraru usa o TMDB, o grande banco de dados de filmes e séries, para buscar e mostrar capas. É grátis: você só precisa de uma chave sua. Siga estes 4 passos.',
      chip: '2 minutos · grátis',
      p: [
        {t: 'Crie sua conta no TMDB', d: 'Cadastre-se e confirme o e-mail que eles enviarem.', b: 'Abrir cadastro'},
        {t: 'Vá em Configurações › API', d: 'Com a sessão iniciada, abra a página da API e clique em «Criar».', b: 'Abrir a página da API'},
        {t: 'Preencha o formulário', d: 'Escolha «Developer», aceite e coloque dados simples. Qualquer site serve, como http://localhost.'},
        {t: 'Copie a chave curta', d: 'Vão aparecer dois valores. Copie o primeiro: a «Chave da API», com 32 letras e números.'},
      ],
      m: {user: 'Usuário', pass: 'Senha', mail: 'E-mail', reg: 'Cadastrar', perfil: 'Perfil', ajustes: 'Configurações', api: 'API', crear: 'Criar',
          tipo: 'Tipo', nombre: 'Nome', uso: 'Uso', personal: 'Pessoal', clave: 'Chave da API', token: 'Token de leitura da API', esta: 'Esta', no: 'Esta não'},
      pega: 'Cole sua chave aqui', ph: 'Cole aqui a Chave da API (32 caracteres)', b: 'Conectar',
      ok: 'Parece certa: 32 caracteres.', largo: 'Esse é o token longo. Copie a «Chave da API», a curta de cima.', cuenta: '{n} de 32 caracteres',
      n: 'A chave fica salva só neste PC. Não é compartilhada.', ayuda: 'Como consigo uma chave nova?'},
    fr: {h: 'Connecte Séries et films en 2 minutes', s: 'Miraru utilise TMDB, la grande base de données de films et séries, pour chercher et afficher les affiches. C\'est gratuit : il te faut juste ta propre clé. Suis ces 4 étapes.',
      chip: '2 minutes · gratuit',
      p: [
        {t: 'Crée ton compte TMDB', d: 'Inscris-toi et confirme l\'e-mail qu\'on t\'envoie.', b: 'Ouvrir l\'inscription'},
        {t: 'Va dans Paramètres › API', d: 'Une fois connecté, ouvre la page de l\'API et clique sur « Créer ».', b: 'Ouvrir la page de l\'API'},
        {t: 'Remplis le formulaire', d: 'Choisis « Developer », accepte et mets des infos simples. N\'importe quel site convient, comme http://localhost.'},
        {t: 'Copie la clé courte', d: 'Tu verras deux valeurs. Copie la première : la « Clé d\'API », 32 lettres et chiffres.'},
      ],
      m: {user: 'Identifiant', pass: 'Mot de passe', mail: 'E-mail', reg: 'S\'inscrire', perfil: 'Profil', ajustes: 'Paramètres', api: 'API', crear: 'Créer',
          tipo: 'Type', nombre: 'Nom', uso: 'Usage', personal: 'Personnel', clave: 'Clé d\'API', token: 'Jeton d\'accès en lecture à l\'API', esta: 'Celle-ci', no: 'Pas celle-ci'},
      pega: 'Colle ta clé ici', ph: 'Colle ici la clé d\'API (32 caractères)', b: 'Connecter',
      ok: 'Ça a l\'air bon : 32 caractères.', largo: 'Ça, c\'est le long jeton. Copie la « Clé d\'API », la courte au-dessus.', cuenta: '{n} sur 32 caractères',
      n: 'La clé est enregistrée uniquement sur ce PC. Elle n\'est jamais partagée.', ayuda: 'Comment obtenir une nouvelle clé ?'},
    de: {h: 'Serien & Filme in 2 Minuten verbinden', s: 'Miraru nutzt TMDB, die große Film- und Seriendatenbank, zum Suchen und für Cover. Es ist kostenlos: Du brauchst nur einen eigenen Schlüssel. Folge diesen 4 Schritten.',
      chip: '2 Minuten · kostenlos',
      p: [
        {t: 'Erstelle dein TMDB-Konto', d: 'Registriere dich und bestätige die E-Mail, die du bekommst.', b: 'Registrierung öffnen'},
        {t: 'Geh zu Einstellungen › API', d: 'Angemeldet öffnest du die API-Seite und klickst auf „Erstellen“.', b: 'API-Seite öffnen'},
        {t: 'Fülle das Formular aus', d: 'Wähle „Developer“, akzeptiere und gib einfache Daten ein. Jede Website geht, zum Beispiel http://localhost.'},
        {t: 'Kopiere den kurzen Schlüssel', d: 'Du siehst zwei Werte. Kopiere den ersten: den „API-Schlüssel“ mit 32 Buchstaben und Zahlen.'},
      ],
      m: {user: 'Benutzername', pass: 'Passwort', mail: 'E-Mail', reg: 'Registrieren', perfil: 'Profil', ajustes: 'Einstellungen', api: 'API', crear: 'Erstellen',
          tipo: 'Typ', nombre: 'Name', uso: 'Zweck', personal: 'Privat', clave: 'API-Schlüssel', token: 'API-Lesezugriffstoken', esta: 'Diesen', no: 'Nicht diesen'},
      pega: 'Füge hier deinen Schlüssel ein', ph: 'API-Schlüssel hier einfügen (32 Zeichen)', b: 'Verbinden',
      ok: 'Sieht gut aus: 32 Zeichen.', largo: 'Das ist das lange Token. Kopiere den „API-Schlüssel“, den kurzen darüber.', cuenta: '{n} von 32 Zeichen',
      n: 'Der Schlüssel wird nur auf diesem PC gespeichert und nie geteilt.', ayuda: 'Wie bekomme ich einen neuen Schlüssel?'},
  };
  const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);
  const lang = l => (T[(l || 'es').slice(0, 2)] ? (l || 'es').slice(0, 2) : 'en');

  // Dibujos de cada paso (lo que verás en TMDB, simplificado)
  function dibujo(i, m) {
    const barra = u => `<div class="tt-nav"><i></i><i></i><i></i><span>${u}</span></div>`;
    if (i === 0) return `<div class="tt-web">${barra('themoviedb.org/signup')}<div class="tt-in">
      <label>${esc(m.user)}<b></b></label><label>${esc(m.pass)}<b></b></label><label>${esc(m.mail)}<b></b></label>
      <span class="tt-btn">${esc(m.reg)}</span></div></div>`;
    if (i === 1) return `<div class="tt-web">${barra('themoviedb.org/settings/api')}<div class="tt-in tt-dos">
      <ul><li>${esc(m.perfil)}</li><li>${esc(m.ajustes)}</li><li class="on">${esc(m.api)}</li></ul>
      <div class="tt-col"><b></b><b class="c"></b><span class="tt-btn tt-pulso">${esc(m.crear)}</span></div></div></div>`;
    if (i === 2) return `<div class="tt-web">${barra('themoviedb.org/settings/api/new')}<div class="tt-in tt-form">
      <p><span>${esc(m.tipo)}</span><code class="si">Developer ✓</code></p><p><span>${esc(m.nombre)}</span><code>Miraru</code></p>
      <p><span>URL</span><code>http://localhost</code></p><p><span>${esc(m.uso)}</span><code>${esc(m.personal)}</code></p></div></div>`;
    return `<div class="tt-web">${barra('themoviedb.org/settings/api')}<div class="tt-in tt-claves">
      <div class="k si"><small>${esc(m.clave)}</small><code>20f6c1a7…b98644</code><em>✓ ${esc(m.esta)}</em></div>
      <div class="k no"><small>${esc(m.token)}</small><code>eyJhbGciOiJIUzI1NiJ9.eyJhdWQi…</code><em>✗ ${esc(m.no)}</em></div></div></div>`;
  }

  function html(l, opciones) {
    const k = T[lang(l)], o = opciones || {};
    const pasos = k.p.map((p, i) => {
      const url = i === 0 ? SU : i === 1 ? SA : '';
      return `<li class="tt-paso"><div class="tt-cab"><span class="tt-n" aria-hidden="true">${i + 1}</span><div><h4>${esc(p.t)}</h4><p>${esc(p.d)}</p></div></div>
        ${dibujo(i, k.m)}
        ${url ? `<a class="tt-ir" href="${url}" target="_blank" rel="noopener">${esc(p.b)} ↗</a>` : ''}</li>`;
    }).join('');
    const cuerpo = `<ol class="tt-pasos">${pasos}</ol>
      <div class="tt-pega"><label for="key-input">${esc(k.pega)}</label>
        <div class="key-row"><input type="text" id="key-input" autocomplete="off" spellcheck="false" placeholder="${esc(k.ph)}"
          onkeydown="if(event.key==='Enter')guardarKey()" aria-describedby="key-pista">
        <button class="btn btn-primary" id="key-save-btn" onclick="guardarKey()">${esc(k.b)}</button></div>
        <div id="key-pista" class="tt-pista" aria-live="polite"></div>
        <div id="key-status" style="margin-top:6px;font-size:12.5px;min-height:18px"></div>
        <p class="tt-nota">🔒 ${esc(k.n)}</p></div>`;
    if (o.plegado) return `<details class="tt-plegado"><summary>${esc(k.ayuda)}</summary><ol class="tt-pasos">${pasos}</ol></details>`;
    return `<div class="keybox tt" data-no-i18n><div class="tt-top"><h3>🔑 ${esc(k.h)}</h3><span class="tt-chip">${esc(k.chip)}</span></div>
      <p class="tt-sub">${esc(k.s)}</p>${cuerpo}</div>`;
  }

  // Pista al momento mientras pegas
  document.addEventListener('input', e => {
    if (!e.target || e.target.id !== 'key-input') return;
    const k = T[lang(window._LANG_UI)], v = e.target.value.trim(), p = document.getElementById('key-pista');
    if (!p) return;
    p.className = 'tt-pista';
    if (!v) { p.textContent = ''; return; }
    if (v.startsWith('eyJ') || v.length > 60) { p.textContent = '✗ ' + k.largo; p.classList.add('mal'); }
    else if (/^[a-f0-9]{32}$/i.test(v)) { p.textContent = '✓ ' + k.ok; p.classList.add('bien'); }
    else p.textContent = k.cuenta.replace('{n}', v.length);
  });

  window.MiraruTmdbTut = {html, textos: T};
})();
