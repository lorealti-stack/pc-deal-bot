# 🛒 PC Deal Bot

Bot che gira **gratis su GitHub Actions** ogni ora e ti manda un messaggio **Telegram** (con link diretto e **pulsanti cliccabili**) quando i componenti del tuo PC (o alternative compatibili) scendono sotto la soglia che hai deciso. Evita i doppioni tra i 17 canali Telegram e ti mostra l'avanzamento della build alle 9:00.

| Fonte | Come la legge | Stato |
|---|---|---|
| Canali Telegram pubblici (17 canali verificati: SaddyTech, MoreThanTech, Prophecy Tech, ESSEDI, MVHardware, Prodigeek, AssemblarePCOnline, TrackDrop, Prezzi Impossibili HDblog, Space Coupon, ecc.) | anteprima web ufficiale `t.me/s/<canale>` | ✅ subito, nessuna chiave. Coprono **Amazon (anche Usato), MediaWorld, Unieuro, AliExpress...** e i **codici sconto** |
| Canali Telegram senza anteprima web | API ufficiale Telegram col tuo account (Telethon) | 🔧 opzionale |
| Vinted | pagina pubblica dei risultati | ✅ subito (se Vinted blocca gli IP di GitHub, la fonte viene saltata e ricevi un avviso) |
| Wallapop | API pubblica di ricerca v3 (priorità Milano/Lombardia + spedizione) | ✅ subito, nessuna chiave |
| LDLC Italia | catalogo ricerca HTML | ✅ subito, nessuna chiave (prezzi nuovi garanzia UE) |
| MediaWorld Italia | catalogo ricerca HTML | ✅ subito, nessuna chiave (se dovesse bloccare GitHub viene saltato) |
| eBay | **API ufficiale** Browse (gratuita) | 🔑 serve account sviluppatore eBay |
| Unieuro / altri negozi | pagina prodotto precisa (`shop_urls` in `config.yaml`) | 🔧 opzionale, best effort |
| Amazon, Subito, Trovaprezzi, Idealo, Euronics diretti | ❌ hanno protezioni anti-bot: il bot **non le aggira** | usa i canali Telegram + gli avvisi prezzo ufficiali (vedi sotto) |

## 1. Bot Telegram (5 minuti)
1. Su Telegram apri **@BotFather** → `/newbot` → copia il **token**.
2. Scrivi un messaggio qualsiasi al tuo nuovo bot.
3. Apri `https://api.telegram.org/bot<TOKEN>/getUpdates` e copia il numero in `"chat":{"id": ...}` → è il tuo **chat id**.

## 2. Repository GitHub
1. Crea un repo **privato** su github.com (es. `pc-deal-bot`).
2. Carica tutti i file di questa cartella (*Add file → Upload files*, trascinando anche la cartella `.github`; se non la vedi attiva "mostra file nascosti" in Esplora risorse). In alternativa installa Git/GitHub Desktop.
3. *Settings → Secrets and variables → Actions → New repository secret*:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
   - (opzionale) `EBAY_CLIENT_ID`, `EBAY_CLIENT_SECRET`
   - (opzionale) `TG_API_ID`, `TG_API_HASH`, `TG_SESSION`
4. *Settings → Actions → General → Workflow permissions* → **Read and write permissions** (serve per salvare lo stato).
5. *Actions → PC Deal Bot → Run workflow* con `mode = test` → deve arrivarti il messaggio di prova. Poi parte da solo ogni ora.

> Repo privato: 2000 minuti/mese gratis, una run dura ~1,5 minuti → ~1080 min/mese con 1 run/ora. Se vuoi controlli ogni 30 minuti rendi il repo pubblico (minuti illimitati; nessun segreto è nel codice).

## 3. Personalizza `config.yaml`
- `bought_categories`: aggiungi le categorie già comprate (es. `[psu, cooler]`) per smettere di ricevere avvisi su quei pezzi.
- `notify.show_ex_vat`: metti `true` se vuoi vedere anche la stima netto IVA (-22%) sul nuovo.
- `max_new` / `max_used`: soglie di prezzo per nuovo da negozio e usato/privato.
- `match_any` / `match_all` / `exclude`: regex sul titolo (già impostate per i tuoi pezzi + alternative compatibili con B760/DDR4).
- `telegram.channels`: aggiungi i canali dei tuoi youtuber (controlla che `https://t.me/s/<nome>` mostri i post).
- `shop_urls`: incolla eventuali pagine prodotto Unieuro/altro da monitorare.

## 4. eBay (opzionale, consigliato)
1. Registrati su https://developer.ebay.com → *Application Keys* → crea una keyset **Production**.
2. Copia **App ID (Client ID)** e **Cert ID (Client Secret)** nei secret `EBAY_CLIENT_ID` / `EBAY_CLIENT_SECRET`.

## 5. Canali Telegram senza anteprima (opzionale)
1. https://my.telegram.org → *API development tools* → ottieni `api_id` e `api_hash`.
2. Sul tuo PC: `pip install telethon` e `python tools/gen_telegram_session.py` → copia la stringa nel secret `TG_SESSION`.
3. Aggiungi i canali in `telegram.mtproto_channels` (il tuo account deve esserci iscritto).
> ⚠️ `TG_SESSION` dà accesso al tuo account Telegram: tienila solo nei Secrets.

## 6. Avvisi ufficiali da affiancare (siti che bloccano i bot)
- **Amazon**: avvisi prezzo di Keepa o CamelCamelCamel (email/Telegram).
- **Idealo / Trovaprezzi**: pulsante "avviso di prezzo" sulla scheda prodotto (copre MediaWorld, Euronics, Unieuro, ePRICE, BPM Power, Drako...).
- **Subito / Vinted**: "salva ricerca" con notifiche push nelle app.

## Test in locale
```powershell
pip install -r requirements.txt
python -m dealbot --dry-run                    # stampa gli avvisi senza inviarli
python -m dealbot --dry-run --only vinted      # una sola fonte
```

Il bot **non compra niente da solo**: ti avvisa e basta. Controlla sempre venditore, condizioni e garanzia prima di pagare.
