import json
from pathlib import Path

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="it">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Contatto Rapido Privati — Immobiliare Giancani</title>
  <style>
    :root { --blu:#0f3d7a; --oro:#c99a2e; --bg:#f4f6f9; --card:#fff; --txt:#1e293b; --muted:#64748b; }
    * { box-sizing:border-box; }
    body { margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--txt); padding-bottom:68px; }
    header { background:linear-gradient(135deg,var(--blu),#1e56a0); color:#fff; padding:16px 20px; border-bottom:4px solid var(--oro); }
    header h1 { margin:0; font-size:20px; }
    header p { margin:4px 0 0; font-size:13px; opacity:.9; }
    .wrap { max-width:1280px; margin:0 auto; padding:16px; }
    .kpis { display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:12px; margin-bottom:14px; }
    .kpi { background:var(--card); border-radius:12px; padding:12px 14px; box-shadow:0 2px 8px rgba(0,0,0,.06); border-left:4px solid var(--blu); }
    .kpi.oro { border-left-color:var(--oro); }
    .kpi.ok { border-left-color:#16a34a; }
    .kpi.warn { border-left-color:#dc2626; }
    .kpi .v { font-size:24px; font-weight:800; }
    .kpi .l { font-size:12px; color:var(--muted); margin-top:2px; }
    .toolbar { display:flex; flex-wrap:wrap; gap:8px; align-items:center; background:var(--card); padding:12px; border-radius:12px; box-shadow:0 2px 8px rgba(0,0,0,.05); margin-bottom:16px; }
    .toolbar input { flex:1; min-width:210px; padding:9px 12px; border:1px solid #cbd5e1; border-radius:8px; font-size:14px; }
    .fbtn { padding:8px 12px; border:1px solid #cbd5e1; background:#fff; border-radius:8px; cursor:pointer; font-weight:600; font-size:13px; }
    .fbtn.active { background:var(--blu); color:#fff; border-color:var(--blu); }
    .grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(340px,1fr)); gap:14px; }
    .card { background:var(--card); border-radius:14px; padding:14px; box-shadow:0 3px 10px rgba(0,0,0,.06); display:flex; flex-direction:column; gap:8px; border:1px solid #e2e8f0; }
    .card.done { opacity:.68; border-color:#86efac; background:#f0fdf4; }
    .card.is-ag { border-color:#fecaca; background:#fef2f2; }
    .top { display:flex; justify-content:space-between; gap:8px; align-items:flex-start; }
    .badge { display:inline-block; padding:3px 9px; border-radius:999px; font-size:11px; font-weight:700; }
    .b-priv { background:#dcfce7; color:#166534; }
    .b-ag { background:#fee2e2; color:#991b1b; }
    .b-prot { background:#fef3c7; color:#92400e; }
    .title { font-weight:800; font-size:15px; line-height:1.3; }
    .meta { font-size:12.5px; color:var(--muted); display:flex; flex-wrap:wrap; gap:8px; }
    .contact-box { background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:8px 10px; font-size:13px; }
    textarea.msg { width:100%; min-height:92px; padding:8px 10px; border:1px solid #cbd5e1; border-radius:8px; font-family:inherit; font-size:13px; resize:vertical; }
    .acts { display:flex; flex-wrap:wrap; gap:6px; margin-top:auto; }
    .btn { flex:1; min-width:110px; padding:9px 10px; border:none; border-radius:8px; cursor:pointer; font-weight:700; font-size:12.5px; text-align:center; text-decoration:none; color:#fff; display:inline-block; }
    .btn-call { background:#16a34a; }
    .btn-wa { background:#128c7e; }
    .btn-open { background:var(--blu); }
    .btn-mail { background:#0284c7; }
    .btn-ggl { background:#475569; }
    .btn-mark { background:#e2e8f0; color:#1e293b; }
    .btn-mark.on { background:#16a34a; color:#fff; }
    .btn-ag { background:#fee2e2; color:#991b1b; }
    footer { position:fixed; bottom:0; left:0; right:0; background:var(--blu); color:#fff; text-align:center; padding:10px; font-size:13px; border-top:3px solid var(--oro); }
    #toast { position:fixed; bottom:62px; left:50%; transform:translateX(-50%); background:#0f172a; color:#fff; padding:9px 16px; border-radius:999px; font-size:13px; display:none; z-index:99; }
  </style>
</head>
<body>
  <header>
    <h1>Contatto Rapido Privati — Immobiliare Giancani</h1>
    <p>Scrematura automatica agenzie con IA gratuita + messaggi pronti personalizzati con 1 click</p>
  </header>
  <div class="wrap">
    <div class="kpis" id="kpis"></div>
    <div class="toolbar">
      <input type="text" id="q" placeholder="Cerca comune, nome proprietario, titolo o telefono..." />
      <button class="fbtn active" data-f="privati">Solo Privati</button>
      <button class="fbtn" data-f="con_tel">Con Telefono</button>
      <button class="fbtn" data-f="senza_tel">Senza Telefono</button>
      <button class="fbtn" data-f="agenzie">Agenzie Scartate</button>
      <button class="fbtn" data-f="contattati">Contattati</button>
      <button class="fbtn" data-f="tutti">Tutti</button>
    </div>
    <div class="grid" id="grid"></div>
  </div>
  <div id="toast"></div>
  <footer>Contatto Rapido Privati — Immobiliare Giancani</footer>

  <script id="data-items" type="application/json">__DATA_JSON__</script>
  <script id="data-stats" type="application/json">__STATS_JSON__</script>
  <script>
    const ITEMS = JSON.parse(document.getElementById('data-items').textContent || '[]');
    const STATS = JSON.parse(document.getElementById('data-stats').textContent || '{}');
    const LS_KEY = 'ig_contatti_stato_v1';
    let userState = {};
    try { userState = JSON.parse(localStorage.getItem(LS_KEY) || '{}'); } catch (e) { userState = {}; }
    let currentFilter = 'privati';

    function saveState() {
      try { localStorage.setItem(LS_KEY, JSON.stringify(userState)); } catch (e) {}
    }
    function showToast(txt) {
      const t = document.getElementById('toast');
      t.textContent = txt;
      t.style.display = 'block';
      clearTimeout(window._tTimer);
      window._tTimer = setTimeout(() => { t.style.display = 'none'; }, 2400);
    }
    function cleanPhone(tel) {
      const d = String(tel || '').replace(/\\D/g, '');
      if (!d) return '';
      return d.startsWith('39') ? d : '39' + d;
    }
    function renderKpis() {
      const box = document.getElementById('kpis');
      const doneCnt = Object.values(userState).filter(v => v && v.contattato).length;
      const tot = STATS.totale ?? ITEMS.length;
      const priv = STATS.privati ?? ITEMS.filter(x => x.stato_ai !== 'agenzia').length;
      const ag = STATS.agenzie_scartate ?? ITEMS.filter(x => x.stato_ai === 'agenzia').length;
      const tel = STATS.con_telefono ?? ITEMS.filter(x => !!x.telefono).length;
      box.innerHTML = '';
      [
        ['Analizzati', tot, ''],
        ['Veri Privati', priv, 'ok'],
        ['Agenzie Scartate IA', ag, 'warn'],
        ['Con Telefono / WA', tel, 'oro'],
        ['Già Contattati', doneCnt, 'ok']
      ].forEach(([lbl, val, cls]) => {
        const d = document.createElement('div');
        d.className = 'kpi ' + cls;
        const vEl = document.createElement('div'); vEl.className = 'v'; vEl.textContent = String(val);
        const lEl = document.createElement('div'); lEl.className = 'l'; lEl.textContent = lbl;
        d.append(vEl, lEl);
        box.appendChild(d);
      });
    }
    function copyText(txt) {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        return navigator.clipboard.writeText(txt).catch(() => {});
      }
      const ta = document.createElement('textarea');
      ta.value = txt;
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand('copy'); } catch (e) {}
      ta.remove();
      return Promise.resolve();
    }
    function render() {
      const q = (document.getElementById('q').value || '').toLowerCase().trim();
      const grid = document.getElementById('grid');
      grid.innerHTML = '';
      const filtered = ITEMS.filter(it => {
        const st = userState[it.id] || {};
        const isAg = st.agenzia || it.stato_ai === 'agenzia';
        const isDone = !!st.contattato;
        if (currentFilter === 'privati' && isAg) return false;
        if (currentFilter === 'con_tel' && (isAg || !it.telefono)) return false;
        if (currentFilter === 'senza_tel' && (isAg || !!it.telefono)) return false;
        if (currentFilter === 'agenzie' && !isAg) return false;
        if (currentFilter === 'contattati' && !isDone) return false;
        if (q) {
          const hay = [it.titolo, it.comune, it.nome_contatto, it.telefono, it.motivo_ai].join(' ').toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      if (!filtered.length) {
        const empty = document.createElement('div');
        empty.style.padding = '24px';
        empty.textContent = 'Nessun annuncio trovato per questo filtro.';
        grid.appendChild(empty);
        return;
      }

      filtered.forEach(it => {
        const st = userState[it.id] || {};
        const isAg = st.agenzia || it.stato_ai === 'agenzia';
        const card = document.createElement('div');
        card.className = 'card' + (st.contattato ? ' done' : '') + (isAg ? ' is-ag' : '');

        const top = document.createElement('div');
        top.className = 'top';
        const badge = document.createElement('span');
        badge.className = 'badge ' + (isAg ? 'b-ag' : (it.protetto ? 'b-prot' : 'b-priv'));
        badge.textContent = isAg ? '🏢 Agenzia Scartata' : (it.protetto ? '🛡️ Protetto (Usa Messaggio)' : '👤 Privato Verificato');
        const src = document.createElement('span');
        src.className = 'meta';
        src.textContent = it.fonte || '';
        top.append(badge, src);

        const title = document.createElement('div');
        title.className = 'title';
        title.textContent = it.titolo || 'Immobile';

        const meta = document.createElement('div');
        meta.className = 'meta';
        meta.textContent = '📍 ' + (it.comune || 'N/D') + ' • 💶 ' + (it.prezzo || 'N/D') + (it.superficie ? ' • 📐 ' + it.superficie : '');

        const cbox = document.createElement('div');
        cbox.className = 'contact-box';
        const row1 = document.createElement('div');
        row1.textContent = '👤 Nome: ' + (it.nome_contatto || 'Proprietario') + (it.telefono ? ' | 📞 ' + it.telefono : ' | 📞 Nascosto sul portale');
        cbox.appendChild(row1);
        if (it.motivo_ai) {
          const row2 = document.createElement('div');
          row2.style.fontSize = '11.5px';
          row2.style.color = '#64748b';
          row2.textContent = '🤖 IA: ' + it.motivo_ai;
          cbox.appendChild(row2);
        }

        const ta = document.createElement('textarea');
        ta.className = 'msg';
        ta.value = it.messaggio_pronto || '';

        const acts = document.createElement('div');
        acts.className = 'acts';

        const waNum = cleanPhone(it.telefono);
        if (waNum) {
          const aCall = document.createElement('a');
          aCall.className = 'btn btn-call';
          aCall.href = 'tel:' + it.telefono;
          aCall.textContent = '📞 Chiama';
          const aWa = document.createElement('a');
          aWa.className = 'btn btn-wa';
          aWa.target = '_blank';
          aWa.rel = 'noopener';
          aWa.href = 'https://wa.me/' + waNum + '?text=' + encodeURIComponent(ta.value);
          aWa.textContent = '💬 WhatsApp 1-Click';
          aWa.addEventListener('click', () => { aWa.href = 'https://wa.me/' + waNum + '?text=' + encodeURIComponent(ta.value); });
          acts.append(aCall, aWa);
        }

        const bOpen = document.createElement('button');
        bOpen.type = 'button';
        bOpen.className = 'btn btn-open';
        bOpen.textContent = '🌐 Copia Msg + Apri Annuncio';
        bOpen.onclick = () => {
          copyText(ta.value).then(() => showToast('Messaggio copiato! Incolla sull\\'annuncio.'));
          if (it.url) window.open(it.url, '_blank', 'noopener');
        };
        acts.appendChild(bOpen);

        if (it.email) {
          const aEm = document.createElement('a');
          aEm.className = 'btn btn-mail';
          aEm.href = 'mailto:' + it.email + '?subject=' + encodeURIComponent('Info immobile: ' + (it.titolo || '')) + '&body=' + encodeURIComponent(ta.value);
          aEm.textContent = '📧 Email 1-Click';
          acts.appendChild(aEm);
        }

        const gQuery = [it.nome_contatto, it.comune, it.titolo].filter(Boolean).join(' ');
        const aGgl = document.createElement('a');
        aGgl.className = 'btn btn-ggl';
        aGgl.target = '_blank';
        aGgl.rel = 'noopener';
        aGgl.href = 'https://www.google.com/search?q=' + encodeURIComponent(gQuery);
        aGgl.textContent = '🔍 Cerca Nome';
        acts.appendChild(aGgl);

        const bDone = document.createElement('button');
        bDone.type = 'button';
        bDone.className = 'btn btn-mark' + (st.contattato ? ' on' : '');
        bDone.textContent = st.contattato ? '✅ Contattato' : 'Segna Contattato';
        bDone.onclick = () => {
          userState[it.id] = { ...(userState[it.id] || {}), contattato: !st.contattato };
          saveState(); renderKpis(); render();
        };

        const bAg = document.createElement('button');
        bAg.type = 'button';
        bAg.className = 'btn btn-ag';
        bAg.textContent = st.agenzia ? '↩️ Ripristina Privato' : '🏢 È Agenzia';
        bAg.onclick = () => {
          userState[it.id] = { ...(userState[it.id] || {}), agenzia: !st.agenzia };
          saveState(); renderKpis(); render();
        };
        acts.append(bDone, bAg);

        card.append(top, title, meta, cbox, ta, acts);
        grid.appendChild(card);
      });
    }

    document.querySelectorAll('.fbtn').forEach(b => {
      b.onclick = () => {
        document.querySelectorAll('.fbtn').forEach(x => x.classList.remove('active'));
        b.classList.add('active');
        currentFilter = b.dataset.f;
        render();
      };
    });
    document.getElementById('q').addEventListener('input', render);
    renderKpis();
    render();
  </script>
</body>
</html>
"""


def genera_dashboard_contatto_rapido(items: list, output_html_path: str, stats: dict | None = None) -> str:
    """Genera la dashboard HTML locale con pulsanti 1-click per contattare i privati."""
    out_path = Path(output_html_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    data_json = json.dumps(items or [], ensure_ascii=False).replace("</", "<\\/")
    stats_json = json.dumps(stats or {}, ensure_ascii=False).replace("</", "<\\/")
    html = _HTML_TEMPLATE.replace("__DATA_JSON__", data_json).replace("__STATS_JSON__", stats_json)
    out_path.write_text(html, encoding="utf-8")
    return str(out_path)
