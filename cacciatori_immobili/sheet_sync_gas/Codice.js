const LIVE_DB_FEED_URL = 'https://giancaniimmobiliare2-droid.github.io/cacciatori-immobili-live/cacciatore_db.json';

function onOpen() {
  try {
    SpreadsheetApp.getUi()
      .createMenu('🎯 Cacciatori Live')
      .addItem('🔄 Sincronizza Adesso da JSON Live', 'syncDaGitHubFeed')
      .addItem('⏰ Attiva Aggiornamento Automatico Ogni Ora', 'installaTriggerOrarioCacciatori')
      .addToUi();
  } catch (e) {}
}

function _scriviTabAtomico(ss, sheetName, headers, rows, headerColorHex) {
  let sh = ss.getSheetByName(sheetName);
  if (!sh) {
    sh = ss.insertSheet(sheetName);
  }
  const safeRows = (rows || []).map((r) =>
    headers.map((_, i) => {
      let val = r[i] === undefined || r[i] === null ? '' : String(r[i]);
      if (val.length > 49000) val = val.slice(0, 48990) + '...';
      return val;
    })
  );

  sh.clearContents();
  const matrix = [headers].concat(safeRows);
  sh.getRange(1, 1, matrix.length, headers.length).setValues(matrix);

  const hdrRange = sh.getRange(1, 1, 1, headers.length);
  hdrRange.setBackground(headerColorHex || '#0f172a').setFontColor('#ffffff').setFontWeight('bold');
  sh.setFrozenRows(1);
  return safeRows.length;
}

function _caricaJsonFeedSicuro() {
  const url = `${LIVE_DB_FEED_URL}?ts=${Date.now()}`;
  const resp = UrlFetchApp.fetch(url, { muteHttpExceptions: true, followRedirects: true });
  if (resp.getResponseCode() !== 200) {
    throw new Error(`Feed JSON HTTP ${resp.getResponseCode()}`);
  }
  const parsed = JSON.parse(resp.getContentText('UTF-8') || '{}');
  if (!parsed || typeof parsed !== 'object' || !parsed.immobili) {
    throw new Error('Struttura JSON feed non valida: campo immobili assente');
  }
  return parsed;
}

function _ordinaPerDataDesc(arr) {
  return arr.sort((a, b) => {
    const ta = String(a.ultimo_rilevamento || a.timestamp || '');
    const tb = String(b.ultimo_rilevamento || b.timestamp || '');
    return tb.localeCompare(ta);
  });
}

function syncDaGitHubFeed() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(25000)) {
    return { ok: false, error: 'Sincronizzazione già in corso su un altro processo' };
  }
  try {
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const feed = _caricaJsonFeedSicuro();
    const itemsMap = feed.immobili || {};
    const allItems = _ordinaPerDataDesc(Object.keys(itemsMap).map((k) => {
      const it = Object.assign({}, itemsMap[k] || {});
      if (!it.id) it.id = k;
      return it;
    }));

    const privatiRows = [];
    const agenzieRows = [];
    const sospettiRows = [];
    const tuttiRows = [];

    allItems.forEach((it) => {
      const row = mappaItemInRigaCacciatori(it);
      const cat = String(it.categoria_classificazione || (it.is_privato === false ? 'agenzia' : 'privato')).toLowerCase();
      tuttiRows.push(row);
      if (cat === 'agenzia') agenzieRows.push(row);
      else if (cat === 'sospetto_agenzia') sospettiRows.push(row);
      else privatiRows.push(row);
    });

    const memMap = feed.memoria_invii_30gg || {};
    const memHeaders = ['CHIAVE', 'ID_ANNUNCIO', 'CANALE', 'TELEFONO', 'EMAIL', 'COL_F_DETTAGLIO', 'DATA_INVIO', 'COMUNE'];
    const memRows = Object.keys(memMap).map((k) => {
      const m = memMap[k] || {};
      return [
        k,
        m.id || '',
        m.canale || '',
        m.telefono || '',
        m.email_contatto || '',
        assicuraFirmaGiancani(m.nota || m.titolo || `Contatto registrato via ${m.canale || 'App'}`),
        m.data_invio || '',
        m.comune || ''
      ];
    });

    const nPriv = _scriviTabAtomico(ss, 'PRIVATI', HEADERS_CACCIATORI, privatiRows, '#047857');
    const nAg = _scriviTabAtomico(ss, 'AGENZIE', HEADERS_CACCIATORI, agenzieRows, '#1d4ed8');
    const nSosp = _scriviTabAtomico(ss, 'SOSPETTI_AGENZIE', HEADERS_CACCIATORI, sospettiRows, '#d97706');
    const nTutti = _scriviTabAtomico(ss, 'TUTTI_IMMOBILI', HEADERS_CACCIATORI, tuttiRows, '#0f172a');
    const nMem = _scriviTabAtomico(ss, 'MEMORIA_30GG', memHeaders, memRows, '#7c3aed');

    const riepHeaders = ['PARAMETRO', 'VALORE', 'FONTE', 'ORARIO', 'NOTE', 'COL_F_RIEPILOGO'];
    const nowStr = Utilities.formatDate(new Date(), 'Europe/Rome', 'yyyy-MM-dd HH:mm:ss');
    const riepRows = [
      ['Totale Annunci Sincronizzati', String(nTutti), LIVE_DB_FEED_URL, nowStr, 'Sync automatico orario', assicuraFirmaGiancani(`Sincronizzati ${nTutti} annunci totali (${nPriv} privati, ${nAg} agenzie, ${nSosp} sospetti)`)],
      ['Privati Verificati', String(nPriv), 'PRIVATI', nowStr, 'Include NO agenzia', assicuraFirmaGiancani(`${nPriv} annunci privati pronti per contatto`)],
      ['Agenzie Immobiliari', String(nAg), 'AGENZIE', nowStr, 'Include ID CRM / Studio / Immobiliare', assicuraFirmaGiancani(`${nAg} annunci di agenzie immobiliari`)],
      ['Sospetti Agenzia', String(nSosp), 'SOSPETTI_AGENZIE', nowStr, 'Multi-annuncio', assicuraFirmaGiancani(`${nSosp} annunci sospetti da verificare`)],
      ['Memoria Contatti 30gg', String(nMem), 'MEMORIA_30GG', nowStr, 'Storico contatti', assicuraFirmaGiancani(`${nMem} record in memoria contatti`)],
      ['Ultimo Aggiornamento Feed JSON', String(feed.ultimo_aggiornamento || ''), 'cacciatore_db.json', nowStr, 'GitHub Pages Live', assicuraFirmaGiancani('Collegamento diretto al database Cacciatori di Immobili')]
    ];
    _scriviTabAtomico(ss, 'RIEPILOGO_LIVE', riepHeaders, riepRows, '#991b1b');

    // Rimuove il vecchio foglio vuoto iniziale "Foglio1" / "Sheet1" se presente
    ['Foglio1', 'Sheet1'].forEach((defName) => {
      const defSh = ss.getSheetByName(defName);
      if (defSh && ss.getSheets().length > 1) {
        try { ss.deleteSheet(defSh); } catch (eDel) {}
      }
    });

    return {
      ok: true,
      sheetId: ss.getId(),
      sheetUrl: ss.getUrl(),
      totale: nTutti,
      privati: nPriv,
      agenzie: nAg,
      sospetti: nSosp,
      memoria: nMem,
      aggiornato_feed: feed.ultimo_aggiornamento || '',
      sync_eseguita_il: nowStr,
      brand: 'Immobiliare Giancani'
    };
  } finally {
    lock.releaseLock();
  }
}

function installaTriggerOrarioCacciatori() {
  const existing = ScriptApp.getProjectTriggers();
  let hasHourly = false;
  existing.forEach((tr) => {
    if (tr.getHandlerFunction() === 'syncDaGitHubFeed') {
      if (!hasHourly) hasHourly = true;
      else ScriptApp.deleteTrigger(tr);
    }
  });
  if (!hasHourly) {
    ScriptApp.newTrigger('syncDaGitHubFeed').timeBased().everyHours(1).create();
  }
  return { triggerAttivo: true, intervallo: 'everyHours(1)' };
}

function _jsonOut(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function leggiCacciatoriDaSheet() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const immobili = {};
  const tabs = [
    { name: 'PRIVATI', cat: 'privato' },
    { name: 'AGENZIE', cat: 'agenzia' },
    { name: 'SOSPETTI_AGENZIE', cat: 'sospetto_agenzia' }
  ];
  tabs.forEach((t) => {
    const sh = ss.getSheetByName(t.name);
    if (!sh || sh.getLastRow() < 2) return;
    const vals = sh.getRange(2, 1, sh.getLastRow() - 1, Math.min(17, sh.getLastColumn())).getValues();
    vals.forEach((row) => {
      const id = String(row[0] || '').trim();
      if (!id) return;
      const cat = String(row[1] || t.cat).toLowerCase();
      immobili[id] = {
        id,
        categoria_classificazione: cat,
        is_privato: cat === 'privato',
        is_sospetto_agenzia: cat === 'sospetto_agenzia',
        comune: String(row[2] || ''),
        titolo: String(row[3] || ''),
        prezzo: String(row[4] || ''),
        descrizione: String(row[5] || ''),
        telefono: String(row[6] || ''),
        email_contatto: String(row[7] || ''),
        superficie: String(row[8] || ''),
        tipologia: String(row[9] || ''),
        via_zona: String(row[10] || ''),
        nome_privato: cat === 'agenzia' ? '' : String(row[11] || 'Proprietario Privato'),
        nome_agenzia: cat === 'agenzia' ? String(row[11] || 'Agenzia') : 'Privato',
        fonte: String(row[12] || 'Google Sheet'),
        url: String(row[13] || ''),
        foto_url: String(row[14] || ''),
        ultimo_rilevamento: String(row[15] || ''),
        motivo_sospetto: cat === 'sospetto_agenzia' ? String(row[16] || '') : ''
      };
    });
  });

  const memObj = {};
  const shMem = ss.getSheetByName('MEMORIA_30GG');
  if (shMem && shMem.getLastRow() >= 2) {
    const mVals = shMem.getRange(2, 1, shMem.getLastRow() - 1, Math.min(8, shMem.getLastColumn())).getValues();
    mVals.forEach((r) => {
      const key = String(r[0] || '').trim();
      if (!key) return;
      memObj[key] = {
        id: String(r[1] || ''),
        canale: String(r[2] || ''),
        telefono: String(r[3] || ''),
        email_contatto: String(r[4] || ''),
        nota: String(r[5] || ''),
        data_invio: String(r[6] || ''),
        comune: String(r[7] || '')
      };
    });
  }

  return {
    ok: true,
    fonte: 'google_sheet',
    sheetId: ss.getId(),
    sheetUrl: ss.getUrl(),
    ultimo_aggiornamento: Utilities.formatDate(new Date(), 'Europe/Rome', 'yyyy-MM-dd HH:mm:ss'),
    immobili,
    memoria_invii_30gg: memObj
  };
}

function doGet(e) {
  try {
    const p = (e && e.parameter) || {};
    const action = String(p.action || 'status').toLowerCase();
    if (action === 'get_cacciatori_da_sheet' || action === 'get_cacciatori' || action === 'read') {
      return _jsonOut(leggiCacciatoriDaSheet());
    }
    if (action === 'sync_and_setup' || action === 'sync') {
      const res = syncDaGitHubFeed();
      const trg = installaTriggerOrarioCacciatori();
      res.trigger = trg;
      return _jsonOut(res);
    }
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    return _jsonOut({
      ok: true,
      sheetId: ss.getId(),
      sheetUrl: ss.getUrl(),
      feedUrl: LIVE_DB_FEED_URL,
      brand: 'Immobiliare Giancani'
    });
  } catch (err) {
    return _jsonOut({ ok: false, error: String(err && err.message ? err.message : err) });
  }
}

function doPost(e) {
  try {
    const body = e && e.postData && e.postData.contents ? JSON.parse(e.postData.contents) : {};
    const action = String(body.action || 'salva_batch').toLowerCase();
    if (action === 'salva_batch' || action === 'sync' || action === 'sync_and_setup') {
      const res = syncDaGitHubFeed();
      installaTriggerOrarioCacciatori();
      return _jsonOut(res);
    }
    return _jsonOut({ ok: false, error: 'Azione non riconosciuta: ' + action });
  } catch (err) {
    return _jsonOut({ ok: false, error: String(err && err.message ? err.message : err) });
  }
}
