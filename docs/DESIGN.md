# Vemer per Home Assistant: design e piano

**Scopo:** leggere e comandare i cronotermostati Vemer da Home Assistant tramite l'API cloud `https://ws.vemer.it`.

## Approcci
- **Cloud (scelto):** nessuna modifica alla rete di casa; dipende dai server Vemer.
- **Locale (`vemer-gw`):** indipendente dal cloud, ma richiede DNS, MQTT e un server; provato su due soli moduli.

## Comportamento
- Configurazione dall'interfaccia con email e password; un'entità clima per termostato.
- Modalità: spento, auto (ultimo programma della stagione), manuale (caldo o freddo secondo la stagione del termostato).
- Cambiare temperatura porta in manuale. Lettura ogni 60 secondi.
- Se un altro login chiude la sessione, le letture si fermano 15 minuti per non scollegare
  l'app; un comando riapre subito la sessione.
- Fuori: modifica programmi, gruppi, vacanze, cambio stagione.

## API
- Ogni chiamata è un POST JSON con `idUtente` e `tokenGUID`, ottenuti da `/User/Login`.
- `StatusCode` 0 = ok; 11 = sessione non valida (osservato con un token inesistente): nei
  comandi un nuovo login e un solo nuovo tentativo, nelle letture la pausa.
- Campi `...User` = richiesto dal cloud; `...Mithos` = riferito dal termostato.

## Verificato sul termostato reale (firmware 3.3, 2026-12-25)
- `cdStato*`: 1 programma, 2 manuale, 3 spento. Manuale senza scadenza: `vlMinutiManuale` nullo.
- Dopo un comando `...User` cambia subito, `...Mithos` alla comunicazione successiva
  (osservati oltre 6 minuti di attesa).
- Dopo una modifica dal pannello i campi `...User` e `...Mithos` coincidono e
  `flFunzionamentoLocale*` è vero.
- Una sola sessione per account: ogni nuovo login scollega l'altro, app compresa.

## Ancora da verificare
1. I comandi inviati da Home Assistant.
2. Lo sblocco: dopo una modifica dal pannello il termostato ignora il cloud (fonte:
   `vemer-gw`), quindi l'integrazione invia `Unlock` prima del comando.

## Piano
1. `tools/leggi_stato.py`: sola lettura, verifica le ipotesi.
2. `api.py`: login, rinnovo sessione, letture e comandi.
3. `coordinator.py`, `config_flow.py`, `climate.py`.
4. Test con API simulata; poi prova dei comandi sul termostato reale.
