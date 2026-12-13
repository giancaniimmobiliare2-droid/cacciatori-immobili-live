function normalizzaMetriQuadriGas(val) {
  let s = String(val === undefined || val === null ? '' : val);
  s = s.replace(/\bmq\.?\b/gi, 'metri quadri').replace(/m\s*²/gi, 'metri quadri').replace(/\bm2\b/gi, 'metri quadri');
  s = s.replace(/(metri\s+quadri\s*){2,}/gi, 'metri quadri ');
  return s.replace(/[^\S\n]{2,}/g, ' ').trim();
}

function assicuraFirmaGiancani(txt) {
  let clean = normalizzaMetriQuadriGas(txt || '');
  clean = clean.replace(/\s*[—\-–•|]*\s*immobiliare\s+giancani\.?\s*$/i, '').trim();
  if (!clean) clean = 'Immobile rilevato sul territorio';
  return `${clean} — Immobiliare Giancani`;
}

const HEADERS_CACCIATORI = [
  'ID_ANNUNCIO', 'CATEGORIA', 'COMUNE', 'TITOLO', 'PREZZO',
  'COL_F_DESCRIZIONE', 'TELEFONO', 'EMAIL', 'METRI_QUADRI',
  'TIPOLOGIA', 'VIA_ZONA', 'NOME_CONTATTO_O_AGENZIA', 'FONTE',
  'LINK_ANNUNCIO', 'FOTO_URL', 'AGGIORNATO_IL', 'NOTE_RIBASSO_SOSPETTO'
];

function mappaItemInRigaCacciatori(it) {
  const obj = it || {};
  const cat = String(obj.categoria_classificazione || (obj.is_privato === false ? 'agenzia' : 'privato')).toLowerCase();
  const nomeContatto = cat === 'agenzia'
    ? (obj.nome_agenzia || obj.nome_inserzionista || 'Agenzia')
    : (obj.nome_privato || obj.nome_inserzionista || 'Privato');
  const noteExtra = obj.ha_ribasso
    ? `Ribasso ${obj.ribasso_importo || ''}€ (${obj.ribasso_percentuale || ''}%) | Prima: ${obj.prezzo_iniziale || ''}`
    : (obj.motivo_sospetto || obj.note || '');
  return [
    String(obj.id || ''),
    cat.toUpperCase(),
    String(obj.comune || ''),
    normalizzaMetriQuadriGas(obj.titolo || ''),
    String(obj.prezzo || ''),
    assicuraFirmaGiancani(obj.descrizione || obj.titolo || ''),
    String(obj.telefono || ''),
    String(obj.email_contatto || ''),
    normalizzaMetriQuadriGas(obj.superficie || ''),
    String(obj.tipologia || ''),
    normalizzaMetriQuadriGas(obj.via_zona || ''),
    String(nomeContatto || ''),
    String(obj.fonte || ''),
    String(obj.url || ''),
    String(obj.foto_url || ''),
    String(obj.ultimo_rilevamento || obj.timestamp || '').replace('T', ' ').slice(0, 19),
    String(noteExtra || '')
  ];
}
