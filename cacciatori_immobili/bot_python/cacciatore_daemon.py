#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=============================================================================
DEMONE CONTINUO: "Cacciatori di Immobili" — Immobiliare Giancani
Esegue la scansione a intervalli regolari (es. ogni 60 minuti) 24/7.
=============================================================================
"""

import os
import sys
import time
import traceback
from datetime import datetime
from cacciatore_bot import esegui_ciclo_scansione, CONFIG, DB_PATH, pubblica_su_github_pages

try:
    _ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if _ROOT_DIR not in sys.path:
        sys.path.insert(0, _ROOT_DIR)
    from free_llm_router import load_env
    load_env()
except Exception:
    pass

INTERVAL_MINUTES = CONFIG.get("settings", {}).get("check_interval_minutes", 60)
INTERVAL_SECONDS = INTERVAL_MINUTES * 60

LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cacciatore_daemon.log")


def log(msg):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    full_msg = f"[{timestamp}] {msg}"
    print(full_msg)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(full_msg + "\n")
    except Exception:
        pass


def main():
    log("=" * 70)
    log("🚀 AVVIO DEMONE DI MONITORAGGIO 24/7 — CACCIATORI DI IMMOBILI")
    log("Brand: Immobiliare Giancani • Antonio Giancani (+39 320 166 7156)")
    log(f"Intervallo di scansione configurato: ogni {INTERVAL_MINUTES} minuti")
    log("=" * 70)

    ciclo = 1
    while True:
        try:
            log(f"\n▶ Inizio Ciclo #{ciclo} di Scansione Automatica...")
            esegui_ciclo_scansione()
            try:
                from ai_contatto_rapido import esegui_pipeline
                ai_out = esegui_pipeline(
                    limit=0,
                    fetch_details=False,
                    provider="auto",
                    force_refresh=False,
                    open_browser=False,
                )
                log(f"✔ Contatto Rapido IA aggiornato: {ai_out.get('stats')} — Immobiliare Giancani")
                html_ia = ai_out.get("html")
                if html_ia and os.path.exists(html_ia):
                    pubblica_su_github_pages({
                        html_ia: "contatto_rapido_privati.html",
                        DB_PATH: "cacciatore_db.json",
                    })
            except Exception as ai_exc:
                log(f"⚠️ Contatto Rapido IA (non bloccante): {ai_exc}")
            log(f"✔ Ciclo #{ciclo} completato con successo.")
        except Exception as e:
            log(f"❌ Errore imprevisto durante il ciclo #{ciclo}: {e}")
            traceback.print_exc()

        log(f"Prossima scansione programmata tra {INTERVAL_MINUTES} minuti ({INTERVAL_SECONDS} secondi)...")
        ciclo += 1
        time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
