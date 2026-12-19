# TrenoCast

**English** · [Italiano](#italiano)

TrenoCast forecasts how late an Italian train will arrive, 30 to 60 minutes ahead, so commuters can plan before the official "+15 min" appears on the board.

About one high-speed train in three in Italy arrives late when all causes are counted, yet popular apps such as Trenìt! and the official operator apps only show the *current* delay. TrenoCast starts with one corridor, **Bologna Centrale ↔ Milano Centrale**.

## Status

| Milestone | State |
| --- | --- |
| 1. Collector live | In progress |
| 2. First look and baseline | Waiting for about two weeks of data |
| 3. Model beats baseline | Not started |
| 4. Web app and Telegram alerts | Not started |
| 5. Portfolio polish | Not started |

## How it works

1. **Collect.** Every 5 minutes the collector reads the departure boards at Bologna Centrale and Milano Centrale from ViaggiaTreno (the FS live-status service), keeps the trains that run between the two, and stores a snapshot of each train's stop-by-stop status in SQLite.
2. **Learn** *(coming)*. A gradient-boosting model learns how delays evolve from the train's recent delays, the trains ahead of it, time of day and weather.
3. **Serve** *(coming)*. A bilingual web app and a Telegram bot show the forecast and send alerts. Every forecast is measured against the simple rule "the delay stays what it is now".

## Run the collector

Requires Python 3.10+. ViaggiaTreno blocks most cloud servers, so the collector runs on a home connection (a Mac, a Linux box or a Raspberry Pi).

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m trenocast collect            # one pass
.venv/bin/python -m trenocast collect --loop 300 # every 5 minutes, until stopped
.venv/bin/python -m trenocast stats              # what has been collected
```

On macOS, `./scripts/install_macos.sh` installs a LaunchAgent that runs a pass every 5 minutes in the background; `./scripts/uninstall_macos.sh` removes it. The running copy, the database and the log live in `~/Library/Application Support/TrenoCast`, because macOS blocks background jobs from reading `~/Documents`, so the repo itself can live anywhere. After changing the code, run the install script again to update the running copy. The Mac must stay awake: on a laptop, plug it in, keep the lid open and turn on "Prevent automatic sleeping when the display is off" in System Settings.

## Data and licensing

ViaggiaTreno's endpoints are public but undocumented, and FS reserves rights over their content. TrenoCast polls gently (one request every half second, one pass every 5 minutes) and **does not publish raw data**: the database stays on the collecting machine and `data/` is git-ignored. Only code, models and aggregated statistics are shared. Code is MIT-licensed.

---

## Italiano

TrenoCast prevede con 30-60 minuti di anticipo quanto ritardo avrà un treno, così chi viaggia può organizzarsi prima che sul tabellone compaia "+15 min".

In Italia circa un treno Alta Velocità su tre arriva in ritardo considerando tutte le cause, ma le app più diffuse (Trenìt!, le app ufficiali) mostrano solo il ritardo *attuale*. TrenoCast parte da una sola tratta: **Bologna Centrale ↔ Milano Centrale**.

### Come funziona

1. **Raccolta.** Ogni 5 minuti il collector legge i tabelloni partenze di Bologna Centrale e Milano Centrale da ViaggiaTreno, tiene i treni che collegano le due stazioni e salva in SQLite lo stato fermata per fermata di ciascun treno.
2. **Apprendimento** *(in arrivo)*. Un modello di gradient boosting impara come evolvono i ritardi a partire dai ritardi recenti del treno, dai treni che lo precedono, dall'orario e dal meteo.
3. **Servizio** *(in arrivo)*. Una web app bilingue e un bot Telegram mostrano la previsione e inviano avvisi. Ogni previsione è confrontata con la regola semplice "il ritardo resta quello attuale".

### Avviare il collector

Serve Python 3.10+. ViaggiaTreno blocca la maggior parte dei server cloud, quindi il collector gira su una connessione domestica (Mac, PC Linux o Raspberry Pi). I comandi sono quelli della sezione inglese; su macOS `./scripts/install_macos.sh` lo avvia in background ogni 5 minuti. Copia in esecuzione, database e log stanno in `~/Library/Application Support/TrenoCast`, perché macOS non permette ai processi in background di leggere `~/Documents`; dopo aver modificato il codice, rilancia lo script. Il Mac deve restare acceso e non in stop.

### Dati e licenze

Gli endpoint di ViaggiaTreno sono pubblici ma non documentati e FS si riserva i diritti sui contenuti. TrenoCast interroga il servizio con moderazione e **non pubblica i dati grezzi**: la cartella `data/` è esclusa da git. Si condividono solo codice, modelli e statistiche aggregate. Codice con licenza MIT.
