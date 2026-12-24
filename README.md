# Vemer per Home Assistant

Integrazione non ufficiale dei cronotermostati Wi-Fi Vemer tramite il cloud Vemer.

> **Stato: da verificare.** Le letture funzionano su un termostato reale, i comandi non
> sono ancora stati provati. Comanda il riscaldamento: provali davanti al termostato.

**Limite di Vemer:** ogni account ammette una sola sessione. Quando Home Assistant
accede, l'app sul telefono viene scollegata, e viceversa. Quando apri l'app, Home
Assistant sospende le letture per 15 minuti e mostra gli ultimi dati; un comando dato da
Home Assistant riapre subito la sessione e scollega l'app.

## Installazione

1. In HACS apri il menu in alto a destra → Archivi digitali personalizzati, aggiungi
   `https://github.com/lucamartinelli-gl/ha-vemer` con tipo **Integrazione** e scarica **Vemer**.
2. Riavvia Home Assistant.
3. Impostazioni → Dispositivi e servizi → Aggiungi integrazione → **Vemer**.

Un nuovo termostato aggiunto all'account compare dopo aver ricaricato l'integrazione.

## Verifica in sola lettura

```bash
python3 tools/leggi_stato.py
```

Chiede la password nel terminale e stampa lo stato senza token, nomi o identificativi.

## Sviluppo

```bash
uv sync
uv run pre-commit install
uv run ruff check && uv run ruff format --check && uv run mypy && uv run pytest
```
