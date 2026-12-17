import json
import os
import re
import tempfile
import urllib.parse
import urllib.request

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import requests

SHEET_ID = "1YJkAPMHQYIsRSGwy0aZfhXx2hPOL1GaSSdt2gTHyY60"
FEED_URL = "https://giancaniimmobiliare2-droid.github.io/cacciatori-immobili-live/cacciatore_db.json"
SHEET_WEBAPP_URL = "https://script.google.com/macros/s/AKfycbyN-G1ZaFCSqTqJGPBosK1VWachl-dW-MT-k_lbJ5lSeME8Ado2TLnRtYWF3nQNGUz-/exec"

HEADERS_CACCIATORI = [
    "ID_ANNUNCIO", "CATEGORIA", "COMUNE", "TITOLO", "PREZZO",
    "COL_F_DESCRIZIONE", "TELEFONO", "EMAIL", "METRI_QUADRI",
    "TIPOLOGIA", "VIA_ZONA", "NOME_CONTATTO_O_AGENZIA", "FONTE",
    "LINK_ANNUNCIO", "FOTO_URL", "AGGIORNATO_IL", "NOTE_RIBASSO_SOSPETTO",
]


def _normalizza_mq(val):
    s = str("" if val is None else val)
    s = re.sub(r"\bmq\.?\b", "metri quadri", s, flags=re.I)
    s = re.sub(r"m\s*²", "metri quadri", s, flags=re.I)
    s = re.sub(r"\bm2\b", "metri quadri", s, flags=re.I)
    s = re.sub(r"(metri\s+quadri\s*){2,}", "metri quadri ", s, flags=re.I)
    return re.sub(r"[^\S\n]{2,}", " ", s).strip()


def _assicura_firma(txt):
    clean = _normalizza_mq(txt or "")
    clean = re.sub(r"\s*[—\-–•|]*\s*immobiliare\s+giancani\.?\s*$", "", clean, flags=re.I).strip()
    if not clean:
        clean = "Immobile rilevato sul territorio"
    return f"{clean} — Immobiliare Giancani"


def _map_row(it):
    cat = str(it.get("categoria_classificazione") or ("privato" if it.get("is_privato", True) else "agenzia")).lower()
    nome_contatto = (
        (it.get("nome_agenzia") or it.get("nome_inserzionista") or "Agenzia")
        if cat == "agenzia"
        else (it.get("nome_privato") or it.get("nome_inserzionista") or "Privato")
    )
    note_extra = (
        f"Ribasso {it.get('ribasso_importo', '')}€ ({it.get('ribasso_percentuale', '')}%) | Prima: {it.get('prezzo_iniziale', '')}"
        if it.get("ha_ribasso")
        else (it.get("motivo_sospetto") or it.get("note") or "")
    )
    return [
        str(it.get("id") or ""),
        cat.upper(),
        str(it.get("comune") or ""),
        _normalizza_mq(it.get("titolo") or ""),
        str(it.get("prezzo") or ""),
        _assicura_firma(it.get("descrizione") or it.get("titolo") or ""),
        str(it.get("telefono") or ""),
        str(it.get("email_contatto") or ""),
        _normalizza_mq(it.get("superficie") or ""),
        str(it.get("tipologia") or ""),
        _normalizza_mq(it.get("via_zona") or ""),
        str(nome_contatto or ""),
        str(it.get("fonte") or ""),
        str(it.get("url") or ""),
        str(it.get("foto_url") or ""),
        str(it.get("ultimo_rilevamento") or it.get("timestamp") or "").replace("T", " ")[:19],
        str(note_extra or ""),
    ]


def _write_tab(wb, name, headers, rows, header_hex):
    ws = wb.create_sheet(title=name)
    ws.append(headers)
    fill = PatternFill(start_color=header_hex, end_color=header_hex, fill_type="solid")
    font = Font(bold=True, color="FFFFFF")
    for col_idx in range(1, len(headers) + 1):
        c = ws.cell(row=1, column=col_idx)
        c.fill = fill
        c.font = font
        c.alignment = Alignment(horizontal="center", vertical="center")
    ws.freeze_panes = "A2"

    for r in rows:
        safe_r = [str(x)[:48000] if x is not None else "" for x in r]
        ws.append(safe_r)

    widths = {1: 18, 2: 18, 3: 16, 4: 34, 5: 15, 6: 65, 7: 16, 8: 24, 9: 18, 10: 22, 11: 24, 12: 26, 13: 14, 14: 36, 15: 28, 16: 20, 17: 30}
    for col_idx in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = widths.get(col_idx, 20)


def _get_drive_access_token():
    raw_oauth = os.environ.get("CLASP_OAUTH_JSON", "").strip()
    if raw_oauth:
        d = json.loads(raw_oauth)
    else:
        clasprc = os.path.expanduser("~/.clasprc.json")
        d = json.load(open(clasprc, encoding="utf-8"))
    tok_info = d.get("tokens", d).get("default", d)
    resp = urllib.request.urlopen(
        "https://oauth2.googleapis.com/token",
        data=urllib.parse.urlencode({
            "client_id": tok_info["client_id"],
            "client_secret": tok_info["client_secret"],
            "refresh_token": tok_info["refresh_token"],
            "grant_type": "refresh_token",
        }).encode("utf-8"),
        timeout=20,
    )
    return json.loads(resp.read().decode("utf-8"))["access_token"]


def _carica_feed_preferendo_locale():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    local_db = os.path.join(base_dir, "bot_python", "cacciatore_db.json")
    if os.path.exists(local_db):
        try:
            d_loc = json.load(open(local_db, encoding="utf-8"))
            if isinstance(d_loc, dict) and d_loc.get("immobili"):
                return d_loc
        except Exception:
            pass
    return json.loads(urllib.request.urlopen(f"{FEED_URL}?ts={os.getpid()}", timeout=25).read().decode("utf-8"))


def _leggi_stato_manuale_da_sheet(access_tok):
    """Preserva AGENZIE_SEGNALATE e MEMORIA_30GG dallo Sheet live prima del PATCH."""
    ids, tels, rows, mem_sheet = set(), set(), [], {}
    try:
        r = requests.get(
            f"https://www.googleapis.com/drive/v3/files/{SHEET_ID}/export?mimeType=application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Authorization": f"Bearer {access_tok}"},
            timeout=25,
        )
        if r.status_code == 200:
            import io
            wb_cur = openpyxl.load_workbook(io.BytesIO(r.content), read_only=True, data_only=True)
            if "AGENZIE_SEGNALATE" in wb_cur.sheetnames:
                sh = wb_cur["AGENZIE_SEGNALATE"]
                for idx, row in enumerate(sh.iter_rows(values_only=True)):
                    if idx == 0:
                        continue
                    id_s = str(row[0] or "").strip() if len(row) > 0 else ""
                    tel_s = re.sub(r"\D", "", str(row[1] or ""))[-9:] if len(row) > 1 else ""
                    dt_s = str(row[2] or "") if len(row) > 2 else ""
                    mot_s = str(row[3] or "") if len(row) > 3 else ""
                    if id_s:
                        ids.add(id_s)
                    if len(tel_s) >= 8:
                        tels.add(tel_s)
                    if id_s or tel_s:
                        rows.append([id_s, tel_s, dt_s, mot_s])
            if "MEMORIA_30GG" in wb_cur.sheetnames:
                shm = wb_cur["MEMORIA_30GG"]
                for idx, row in enumerate(shm.iter_rows(values_only=True)):
                    if idx == 0:
                        continue
                    k_m = str(row[0] or "").strip() if len(row) > 0 else ""
                    if k_m:
                        mem_sheet[k_m] = {
                            "id": str(row[1] or "").strip() if len(row) > 1 else "",
                            "canale": str(row[2] or "") if len(row) > 2 else "",
                            "telefono": str(row[3] or "") if len(row) > 3 else "",
                            "email_contatto": str(row[4] or "") if len(row) > 4 else "",
                            "nota": str(row[5] or "") if len(row) > 5 else "",
                            "data_invio": str(row[6] or "") if len(row) > 6 else "",
                            "comune": str(row[7] or "") if len(row) > 7 else "",
                        }
            wb_cur.close()
    except Exception:
        pass
    return ids, tels, rows, mem_sheet


def sync_live_feed_to_google_sheet():
    feed = _carica_feed_preferendo_locale()
    access_tok = _get_drive_access_token()
    seg_ids, seg_tels, seg_rows, mem_sheet = _leggi_stato_manuale_da_sheet(access_tok)

    imm_map = feed.get("immobili", {})
    all_items = sorted(
        [{**v, "id": v.get("id") or k} for k, v in imm_map.items()],
        key=lambda x: str(x.get("ultimo_rilevamento") or x.get("timestamp") or ""),
        reverse=True,
    )

    priv_rows, ag_rows, sosp_rows, all_rows = [], [], [], []
    for it in all_items:
        id_str = str(it.get("id") or "").strip()
        tel9 = re.sub(r"\D", "", str(it.get("telefono") or ""))[-9:]
        if id_str in seg_ids or (len(tel9) >= 8 and tel9 in seg_tels):
            it["categoria_classificazione"] = "agenzia"
            it["is_privato"] = False
            if not it.get("nome_agenzia") or it.get("nome_agenzia") == "Privato":
                it["nome_agenzia"] = f"Agenzia ({tel9})" if tel9 else "Agenzia Segnalata"
        row = _map_row(it)
        cat = str(it.get("categoria_classificazione") or ("privato" if it.get("is_privato", True) else "agenzia")).lower()
        all_rows.append(row)
        if cat == "agenzia":
            ag_rows.append(row)
        elif cat == "sospetto_agenzia":
            sosp_rows.append(row)
        else:
            priv_rows.append(row)

    mem_map = {**mem_sheet, **(feed.get("memoria_invii_30gg") or {})}
    mem_headers = ["CHIAVE", "ID_ANNUNCIO", "CANALE", "TELEFONO", "EMAIL", "COL_F_DETTAGLIO", "DATA_INVIO", "COMUNE"]
    mem_rows = [
        [
            k, m.get("id", ""), m.get("canale", ""), m.get("telefono", ""), m.get("email_contatto", ""),
            _assicura_firma(m.get("nota") or m.get("titolo") or f"Contatto via {m.get('canale', 'App')}"),
            m.get("data_invio", ""), m.get("comune", ""),
        ]
        for k, m in mem_map.items()
    ]

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    _write_tab(wb, "PRIVATI", HEADERS_CACCIATORI, priv_rows, "047857")
    _write_tab(wb, "AGENZIE", HEADERS_CACCIATORI, ag_rows, "1D4ED8")
    _write_tab(wb, "SOSPETTI_AGENZIE", HEADERS_CACCIATORI, sosp_rows, "D97706")
    _write_tab(wb, "TUTTI_IMMOBILI", HEADERS_CACCIATORI, all_rows, "0F172A")
    _write_tab(wb, "MEMORIA_30GG", mem_headers, mem_rows, "7C3AED")
    _write_tab(wb, "AGENZIE_SEGNALATE", ["ID_ANNUNCIO", "TELEFONO", "DATA_SEGNALAZIONE", "MOTIVO"], seg_rows, "991B1B")

    riep_headers = ["PARAMETRO", "VALORE", "FONTE", "AGGIORNATO_FEED", "NOTE", "COL_F_RIEPILOGO"]
    riep_rows = [
        ["Totale Annunci Sincronizzati", str(len(all_rows)), FEED_URL, str(feed.get("ultimo_aggiornamento", "")), "Sync automatico", _assicura_firma(f"Sincronizzati {len(all_rows)} annunci totali ({len(priv_rows)} privati, {len(ag_rows)} agenzie, {len(sosp_rows)} sospetti)")],
        ["Privati Verificati", str(len(priv_rows)), "PRIVATI", str(feed.get("ultimo_aggiornamento", "")), "Include NO agenzia", _assicura_firma(f"{len(priv_rows)} annunci privati pronti per contatto")],
        ["Agenzie Immobiliari", str(len(ag_rows)), "AGENZIE", str(feed.get("ultimo_aggiornamento", "")), "Include ID CRM / Studio / Immobiliare", _assicura_firma(f"{len(ag_rows)} annunci di agenzie immobiliari")],
        ["Sospetti Agenzia", str(len(sosp_rows)), "SOSPETTI_AGENZIE", str(feed.get("ultimo_aggiornamento", "")), "Multi-annuncio", _assicura_firma(f"{len(sosp_rows)} annunci sospetti da verificare")],
        ["Memoria Contatti 30gg", str(len(mem_rows)), "MEMORIA_30GG", str(feed.get("ultimo_aggiornamento", "")), "Storico contatti", _assicura_firma(f"{len(mem_rows)} record in memoria contatti")],
    ]
    _write_tab(wb, "RIEPILOGO_LIVE", riep_headers, riep_rows, "991B1B")

    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tf:
        tmp_xlsx = tf.name
    try:
        wb.save(tmp_xlsx)
        with open(tmp_xlsx, "rb") as f:
            up = requests.patch(
                f"https://www.googleapis.com/upload/drive/v3/files/{SHEET_ID}?uploadType=media",
                headers={
                    "Authorization": f"Bearer {access_tok}",
                    "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                },
                data=f.read(),
                timeout=60,
            )
        if up.status_code not in (200, 201):
            raise RuntimeError(f"Drive PATCH HTTP {up.status_code}: {up.text[:300]}")
        print(f"SHEET_SYNC_OK id={SHEET_ID} privati={len(priv_rows)} agenzie={len(ag_rows)} sospetti={len(sosp_rows)} totale={len(all_rows)}")
        return {
            "ok": True,
            "sheet_id": SHEET_ID,
            "sheet_url": f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit",
            "totale": len(all_rows),
            "privati": len(priv_rows),
            "agenzie": len(ag_rows),
            "sospetti": len(sosp_rows),
            "memoria": len(mem_rows),
        }
    finally:
        if os.path.exists(tmp_xlsx):
            os.remove(tmp_xlsx)


if __name__ == "__main__":
    sync_live_feed_to_google_sheet()
