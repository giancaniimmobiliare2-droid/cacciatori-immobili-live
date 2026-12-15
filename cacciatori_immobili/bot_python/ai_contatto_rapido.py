#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Contatto Rapido Privati con IA Gratuita — Immobiliare Giancani
Apre gli annunci pubblici (rispettando sempre blocchi/CAPTCHA/login), estrae
descrizione, nome inserzionista ed eventuali recapiti pubblici, usa la catena IA
gratuita (Groq -> OpenRouter Free -> Ollama locale) per scartare le agenzie
nascoste e comporre messaggi personalizzati, e genera una dashboard HTML 1-click.
"""

import argparse
import csv
import json
import re
import sys
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import os
import requests
from bs4 import BeautifulSoup

os.environ.setdefault("GROQ_MODEL", "openai/gpt-oss-20b")

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from free_llm_router import route_prompt
from ai_contatto_html import genera_dashboard_contatto_rapido
from cacciatore_bot import (
    _pulisci_testo_senza_firma_giancani,
    converti_abbreviazioni_metri_quadri,
    estrai_email_da_testo,
    estrai_nome_cognome_privato,
    estrai_telefono_da_testo,
    formatta_testo_colonna_f,
    normalizza_metri_quadri,
)

DB_PATH = SCRIPT_DIR / "cacciatore_db.json"
OUT_HTML = SCRIPT_DIR.parent / "contatto_rapido_privati.html"
OUT_CSV = SCRIPT_DIR.parent / "contatto_rapido_privati.csv"

CAPTCHA_MARKERS = (
    "captcha",
    "cf-turnstile",
    "g-recaptcha",
    "hcaptcha",
    "verify you are human",
    "verifica di essere umano",
    "access denied",
    "accedi per continuare",
    "datadome",
)

HEADERS_HTTP = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
}


def _rileva_blocco_accesso(status_code: int, html_text: str) -> bool:
    """Rileva blocchi anti-bot, CAPTCHA o login wall: se presenti, ci si ferma."""
    if status_code in (401, 403, 429):
        return True
    low = (html_text or "").lower()
    if len(low) < 1200 and any(m in low for m in CAPTCHA_MARKERS):
        return True
    return any(m in low for m in ("g-recaptcha", "cf-turnstile", "hcaptcha", "datadome"))


def _estrai_dati_pubblici_da_html(html_text: str, item: Dict[str, Any]) -> Dict[str, Any]:
    """Estrae solo i dati pubblici visibili nell'HTML dell'annuncio."""
    soup = BeautifulSoup(html_text, "lxml")
    body_full = ""
    adv_name = ""
    phone = ""
    is_company: Optional[bool] = None

    next_tag = soup.find("script", id="__NEXT_DATA__")
    if next_tag and next_tag.string:
        try:
            nd = json.loads(next_tag.string)
            ad = nd.get("props", {}).get("pageProps", {}).get("ad", {})
            if isinstance(ad, dict) and ad:
                adv = ad.get("advertiser") or {}
                adv_name = str(adv.get("name") or "").strip()
                phone = str(adv.get("phone") or "").strip()
                if "company" in adv:
                    is_company = bool(adv.get("company"))
                if phone in ("0", "None", "null"):
                    phone = ""
                body_full = str(ad.get("body") or "").strip()
        except Exception:
            pass

    if not body_full:
        for sel in ("[class*='AdDescription']", "[data-testid*='description']", "#description", ".description", "article"):
            el = soup.select_one(sel)
            if el:
                cand = el.get_text("\n", strip=True)
                if len(cand) > len(body_full):
                    body_full = cand
        if not body_full:
            meta_d = soup.find("meta", attrs={"name": "description"})
            if meta_d and meta_d.get("content"):
                body_full = str(meta_d.get("content") or "").strip()

    if not phone:
        tel_a = soup.select_one("a[href^='tel:']")
        if tel_a and tel_a.get("href"):
            phone = re.sub(r"\D", "", tel_a["href"])

    phone = phone or estrai_telefono_da_testo(body_full)
    email = estrai_email_da_testo(body_full)
    return {
        "body_full": body_full,
        "adv_name": adv_name,
        "phone": phone,
        "email": email,
        "is_company": is_company,
    }


def _arricchisci_singolo_http(session: requests.Session, item: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
    """Tenta lettura pubblica via HTTP con rispetto di CAPTCHA/403."""
    url = str(item.get("url") or "").strip()
    if not url:
        return item, False
    try:
        resp = session.get(url, headers=HEADERS_HTTP, timeout=14)
        if _rileva_blocco_accesso(resp.status_code, resp.text):
            return item, True
        if resp.status_code >= 400:
            return item, False
        ext = _estrai_dati_pubblici_da_html(resp.text, item)
        if ext["body_full"] and len(ext["body_full"]) > len(str(item.get("descrizione") or "")) - 25:
            item["descrizione"] = formatta_testo_colonna_f(ext["body_full"], item.get("titolo", ""))
        if ext["adv_name"]:
            item["nome_inserzionista"] = ext["adv_name"]
            if item.get("is_privato", True):
                item["nome_privato"] = estrai_nome_cognome_privato(ext["adv_name"], ext["body_full"])
        if ext["phone"] and not item.get("telefono"):
            item["telefono"] = ext["phone"]
        if ext["email"] and not item.get("email_contatto"):
            item["email_contatto"] = ext["email"]
        if ext["is_company"] is True:
            item["is_privato"] = False
            item["categoria_classificazione"] = "agenzia"
            item["nome_agenzia"] = ext["adv_name"] or item.get("nome_agenzia") or "Agenzia"
        return item, False
    except Exception:
        return item, False


def _estrai_json_da_risposta_llm(raw_text: str) -> Any:
    """Estrae array o oggetto JSON valido dalla risposta testuale dell'IA."""
    txt = (raw_text or "").strip()
    if txt.startswith("```"):
        lines = txt.splitlines()
        txt = "\n".join(lines[1:-1] if lines and lines[-1].startswith("```") else lines[1:]).strip()
    m = re.search(r"(\[.*\]|\{.*\})", txt, flags=re.DOTALL)
    if not m:
        raise ValueError("Nessun JSON trovato nella risposta IA")
    return json.loads(m.group(1))


def _fallback_messaggio(nome: str, titolo: str, comune: str) -> str:
    """Compone messaggio professionale di riserva conforme alle regole di branding."""
    saluto = f"Buongiorno {nome}" if nome and nome not in ("Proprietario", "Proprietario Privato") else "Buongiorno"
    tit_clean = converti_abbreviazioni_metri_quadri((titolo or "il Suo immobile").strip())
    loc = f" a {comune}" if comune else ""
    return (
        f"{saluto}, ho visto il Suo annuncio per {tit_clean}{loc}. "
        "Collaboro con clienti referenziati realmente interessati alla zona e vorrei chiederLe "
        "se l'immobile è ancora disponibile per poter fissare un breve contatto telefonico. "
        "— Immobiliare Giancani"
    )


def analizza_batch_con_ia_gratuita(batch: List[Dict[str, Any]], provider: str = "auto") -> Dict[str, Dict[str, Any]]:
    """Classifica un blocco di annunci con Groq/OpenRouter/Ollama a basso consumo token."""
    compact_payload = []
    for it in batch:
        compact_payload.append({
            "id": it.get("id"),
            "titolo": _pulisci_testo_senza_firma_giancani(it.get("titolo") or "")[:75],
            "comune": str(it.get("comune") or ""),
            "nome_rilevato": str(it.get("nome_inserzionista") or it.get("nome_privato") or ""),
            "testo": _pulisci_testo_senza_firma_giancani(it.get("descrizione") or "")[:200],
        })

    prompt = (
        "Classifica questi annunci immobiliari italiani. Rispondi SOLO array JSON:\n"
        "[{\"id\":\"...\",\"tipo\":\"PRIVATO\"|\"AGENZIA\",\"motivo\":\"max 5 parole\",\"nome\":\"nome persona o ''\",\"tel\":\"solo cifre tel o ''\"}]\n"
        "AGENZIA solo se nel testo/nome compare studio, agenzia, immobiliare, broker, consulenza, provvigione o codice CRM "
        "(se dice 'no agenzie' o 'senza agenzia' e' PRIVATO). NON inventare telefoni.\n"
        f"INPUT:{json.dumps(compact_payload, ensure_ascii=False)}"
    )
    sys_msg = "Classificatore immobiliare preciso. Output SOLO JSON array valido."
    out_map: Dict[str, Dict[str, Any]] = {}
    try:
        res = route_prompt(prompt, system=sys_msg, provider=provider)
        if not res.get("ok"):
            raise RuntimeError(str(res.get("errors") or "Provider IA non disponibile"))
        parsed = _estrai_json_da_risposta_llm(res.get("response", ""))
        if isinstance(parsed, list):
            for row in parsed:
                if isinstance(row, dict) and row.get("id"):
                    is_ag = str(row.get("tipo") or "").strip().upper().startswith("AGENZ")
                    out_map[str(row["id"])] = {
                        "stato_ai": "agenzia" if is_ag else "privato",
                        "motivo_ai": str(row.get("motivo") or ""),
                        "nome_contatto": str(row.get("nome") or ""),
                        "telefono_testo": str(row.get("tel") or ""),
                    }
    except Exception as exc:
        print(f"  [IA Batch Fallback] {exc}", flush=True)
    return out_map


def _necessita_ia(it: Dict[str, Any]) -> bool:
    """Invia all'IA solo gli annunci con testo o nome inserzionista non banale."""
    desc_c = _pulisci_testo_senza_firma_giancani(it.get("descrizione") or "")
    tit_c = _pulisci_testo_senza_firma_giancani(it.get("titolo") or "")
    has_name = bool(str(it.get("nome_inserzionista") or it.get("nome_privato") or "").strip())
    return has_name or (len(desc_c) > len(tit_c) + 15) or len(desc_c) >= 95


def esegui_pipeline(
    limit: int = 0,
    fetch_details: bool = True,
    provider: str = "auto",
    force_refresh: bool = False,
    open_browser: bool = False,
) -> Dict[str, Any]:
    """Esegue estrazione pubblica + classificazione IA gratuita + generazione HTML 1-click."""
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database non trovato: {DB_PATH}")

    db = json.loads(DB_PATH.read_text(encoding="utf-8"))
    immobili: Dict[str, Dict[str, Any]] = db.get("immobili", {})
    cache_ai: Dict[str, Dict[str, Any]] = db.setdefault("ai_contatto_cache", {})

    candidati = [
        it for it in immobili.values()
        if it.get("categoria_classificazione") in ("privato", "sospetto_agenzia")
        or it.get("is_privato")
        or cache_ai.get(str(it.get("id") or ""), {}).get("stato_ai") == "agenzia"
    ]
    if limit > 0:
        candidati = candidati[:limit]

    print(f"[1/3] Candidati da elaborare: {len(candidati)} (su {len(immobili)} totali) — Immobiliare Giancani")

    http_sess = requests.Session()
    da_analizzare: List[Dict[str, Any]] = []
    protetti_map: Dict[str, bool] = {}

    for idx, it in enumerate(candidati, 1):
        ad_id = str(it.get("id") or "")
        if not force_refresh and ad_id in cache_ai:
            continue
        if fetch_details:
            _, is_blocked = _arricchisci_singolo_http(http_sess, it)
            protetti_map[ad_id] = is_blocked
            if idx % 20 == 0 or idx == len(candidati):
                print(f"  Letti dettagli pubblici {idx}/{len(candidati)}...")
            time.sleep(0.25)
        da_analizzare.append(it)

    ia_queue: List[Dict[str, Any]] = []
    for it in da_analizzare:
        if _necessita_ia(it):
            ia_queue.append(it)
        else:
            ad_id = str(it.get("id") or "")
            nome_b = str(it.get("nome_privato") or it.get("nome_inserzionista") or "Proprietario").strip()
            tel_b = str(it.get("telefono") or "").strip() or estrai_telefono_da_testo(it.get("descrizione") or "")
            cache_ai[ad_id] = {
                "stato_ai": "agenzia" if it.get("categoria_classificazione") == "agenzia" else "privato",
                "motivo_ai": "Solo titolo (nessun indizio agenzia)",
                "nome_contatto": nome_b,
                "telefono": tel_b,
                "messaggio_pronto": _fallback_messaggio(nome_b, it.get("titolo", ""), it.get("comune", "")),
                "protetto": bool(protetti_map.get(ad_id, False)),
            }

    print(f"[2/3] IA gratuita ({provider}): {len(ia_queue)} annunci con testo/nome (+ {len(da_analizzare) - len(ia_queue)} rapidi locali)", flush=True)
    batch_size = 10
    for start in range(0, len(ia_queue), batch_size):
        chunk = ia_queue[start : start + batch_size]
        ai_res = analizza_batch_con_ia_gratuita(chunk, provider=provider)
        if not ai_res:
            time.sleep(6.0)
            ai_res = analizza_batch_con_ia_gratuita(chunk, provider=provider)
        for it in chunk:
            ad_id = str(it.get("id") or "")
            has_ai = ad_id in ai_res
            r = ai_res.get(ad_id, {})
            tel_ai = re.sub(r"\D", "", str(r.get("telefono_testo") or ""))
            if tel_ai and len(tel_ai) < 8:
                tel_ai = ""
            tel_fin = str(it.get("telefono") or "").strip() or tel_ai
            if not it.get("is_privato", True) or it.get("categoria_classificazione") == "agenzia":
                stato_ai = "agenzia"
                motivo_ai = str(r.get("motivo_ai") or "Rilevata agenzia sul portale")
            else:
                stato_ai = "agenzia" if str(r.get("stato_ai") or "").lower() == "agenzia" else "privato"
                motivo_ai = str(r.get("motivo_ai") or ("Analisi IA completata" if has_ai else "Fallback locale (IA occupata)"))

            nome_fin = str(r.get("nome_contatto") or it.get("nome_privato") or it.get("nome_inserzionista") or "Proprietario").strip()
            msg_fin = _fallback_messaggio(nome_fin, it.get("titolo", ""), it.get("comune", ""))

            if has_ai or not it.get("is_privato", True):
                cache_ai[ad_id] = {
                    "stato_ai": stato_ai,
                    "motivo_ai": motivo_ai,
                    "nome_contatto": nome_fin,
                    "telefono": tel_fin,
                    "messaggio_pronto": msg_fin,
                    "protetto": bool(protetti_map.get(ad_id, False)),
                }
            it["ai_stato"] = stato_ai
            it["ai_motivo"] = motivo_ai
            it["ai_nome_contatto"] = nome_fin
            it["ai_messaggio_pronto"] = msg_fin
            if stato_ai == "agenzia":
                it["categoria_classificazione"] = "agenzia"
                it["is_privato"] = False
                if not it.get("nome_agenzia") or it.get("nome_agenzia") == "Privato":
                    it["nome_agenzia"] = motivo_ai or "Agenzia (IA)"
            elif nome_fin and nome_fin not in ("Proprietario", "Proprietario Privato"):
                cur_nome = str(it.get("nome_privato") or "").strip()
                if not cur_nome or cur_nome == "Proprietario Privato":
                    it["nome_privato"] = nome_fin
                    it["nome_inserzionista"] = nome_fin
            if tel_fin and not it.get("telefono"):
                it["telefono"] = tel_fin
        DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  Batch IA salvato: {min(start + batch_size, len(ia_queue))}/{len(ia_queue)}", flush=True)
        if start + batch_size < len(ia_queue):
            time.sleep(2.0)

    dashboard_items: List[Dict[str, Any]] = []
    for it in candidati:
        ad_id = str(it.get("id") or "")
        cached = cache_ai.get(ad_id, {})
        nome = cached.get("nome_contatto") or it.get("nome_privato") or it.get("nome_inserzionista") or "Proprietario"
        tel = cached.get("telefono") or str(it.get("telefono") or "").strip()
        msg = cached.get("messaggio_pronto") or _fallback_messaggio(nome, it.get("titolo", ""), it.get("comune", ""))
        stato_c = cached.get("stato_ai", "privato")
        motivo_c = cached.get("motivo_ai", "")
        if cached:
            it["ai_stato"] = stato_c
            it["ai_motivo"] = motivo_c
            it["ai_nome_contatto"] = nome
            it["ai_messaggio_pronto"] = msg
            if tel and not it.get("telefono"):
                it["telefono"] = tel
            if stato_c == "agenzia":
                it["categoria_classificazione"] = "agenzia"
                it["is_privato"] = False
                if not it.get("nome_agenzia") or it.get("nome_agenzia") == "Privato":
                    it["nome_agenzia"] = motivo_c or "Agenzia (IA)"
        dashboard_items.append({
            "id": ad_id,
            "titolo": str(it.get("titolo") or ""),
            "comune": str(it.get("comune") or ""),
            "prezzo": str(it.get("prezzo") or ""),
            "superficie": normalizza_metri_quadri(str(it.get("superficie") or "")),
            "fonte": str(it.get("fonte") or ""),
            "nome_contatto": nome,
            "telefono": tel,
            "email": str(it.get("email_contatto") or ""),
            "url": str(it.get("url") or ""),
            "messaggio_pronto": msg,
            "stato_ai": cached.get("stato_ai", "privato"),
            "motivo_ai": cached.get("motivo_ai", ""),
            "protetto": bool(cached.get("protetto", False)),
        })

    # Ordina: prima Veri Privati con telefono, poi Veri Privati senza telefono, infine Agenzie scartate
    dashboard_items.sort(key=lambda x: (1 if x["stato_ai"] == "agenzia" else 0, 0 if x["telefono"] else 1, x["comune"]))

    stats = {
        "totale": len(dashboard_items),
        "privati": sum(1 for x in dashboard_items if x["stato_ai"] != "agenzia"),
        "agenzie_scartate": sum(1 for x in dashboard_items if x["stato_ai"] == "agenzia"),
        "con_telefono": sum(1 for x in dashboard_items if x["stato_ai"] != "agenzia" and x["telefono"]),
        "protetti": sum(1 for x in dashboard_items if x["protetto"]),
    }

    # Assicura persistenza DB anche quando i lotti IA erano vuoti (es. soli annunci rapidi)
    DB_PATH.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")

    html_out = genera_dashboard_contatto_rapido(dashboard_items, str(OUT_HTML), stats=stats)
    root_html = PROJECT_ROOT / "contatto_rapido_privati.html"
    if (PROJECT_ROOT / "cacciatori.html").exists():
        root_html.write_text(Path(html_out).read_text(encoding="utf-8"), encoding="utf-8")
        (PROJECT_ROOT / "cacciatore_db.json").write_text(
            json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as fcsv:
        writer = csv.DictWriter(
            fcsv,
            fieldnames=["id", "stato_ai", "comune", "titolo", "prezzo", "nome_contatto", "telefono", "email", "url", "messaggio_pronto"],
        )
        writer.writeheader()
        for row in dashboard_items:
            writer.writerow({k: row.get(k, "") for k in writer.fieldnames})

    print(f"[3/3] Dashboard 1-Click salvata: {html_out} | Stats: {stats} — Immobiliare Giancani")
    if open_browser:
        webbrowser.open(Path(html_out).resolve().as_uri())
    return {"html": html_out, "csv": str(OUT_CSV), "stats": stats}


def main():
    parser = argparse.ArgumentParser(description="Analisi IA gratuita annunci + Contatto Rapido 1-Click")
    parser.add_argument("--limit", type=int, default=0, help="Limite annunci (0 = tutti i privati nel DB)")
    parser.add_argument("--fetch", action="store_true", help="Tenta anche lettura HTML pubblico degli annunci (rispetta blocchi/CAPTCHA)")
    parser.add_argument("--no-fetch", action="store_true", help="Deprecato/default: usa solo DB locale senza aprire URL")
    parser.add_argument("--provider", default="auto", choices=["auto", "groq", "openrouter", "ollama"], help="Provider IA gratuito")
    parser.add_argument("--refresh", action="store_true", help="Rianalizza anche annunci gia in cache IA")
    parser.add_argument("--open", action="store_true", help="Apre la dashboard HTML nel browser al termine")
    args = parser.parse_args()

    esegui_pipeline(
        limit=args.limit,
        fetch_details=bool(args.fetch and not args.no_fetch),
        provider=args.provider,
        force_refresh=args.refresh,
        open_browser=args.open,
    )


if __name__ == "__main__":
    main()
