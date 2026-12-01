# GenAI-Log

## 25.11.2026 – Frontend-Umbau Teil 1 von 4: Datenbasis, Priorität, Rangliste

**Was Claude Code gemacht hat**
- `CLAUDE.md` mit unseren Projektregeln angelegt.
- `predict_free()` als einzige Quelle für Prognosewerte (ersetzt `predict()`).
- `build_candidates()` (eine Zeile pro Parkhaus) und neue `rank_garages()` mit vier Prioritäten; die alte Bewertung entfernt.
- Komponente "Was ist dir wichtig?" (`src/ui/priority.py`), App, Karte, Empfehlung und ÖV-Vergleich auf die neue Rangliste umgestellt.
- Platzhalter-Preise, Gewichte und Schwellenwerte in `src/config.py` gesammelt, fehlende Docstrings ergänzt, Tests geschrieben.
- Danach: Regler "Max. Fussweg" und "So viele freie Plätze reichen mir", weil sonst Parkhäuser mit bis zu 87 min Fussweg auf Platz 1 kamen. Die Min-max-Skala entsteht nur noch aus Parkhäusern, die infrage kommen.

**Was wir entschieden haben**
- Alte Rangliste ganz ersetzen, Abfahrtszeit statt nur "jetzt", Preislimit vor der Rangliste, bestehende Fahrzeit-Schätzung behalten, ÖV-Vergleich nutzt das Parkhaus auf Platz 1.

**Was wir selbst angepasst haben**
- _(bitte ergänzen)_

## 25.11.2026 – Frontend-Umbau Teil 2 von 4: Karten "Die besten Parkhäuser für deine Fahrt"

**Was Claude Code gemacht hat**
- Top 3 der Rangliste als Karten (`src/ui/garage_cards.py`), eigenes CSS zentral in `src/ui/styles.py`, Farbschwellen in `src/config.py`.
- Klick auf den Chevron setzt `st.session_state["selected_garage"]`; die Auswahl beim Diagramm "Belegung" nutzt denselben Schlüssel.
- Hinweis, wenn die Live-Daten fehlen und Beispielwerte gezeigt werden, und Meldung bei leerer Rangliste. Tests geschrieben.

**Was wir selbst angepasst haben**
- _(bitte ergänzen)_

## 25.11.2026 – Frontend-Umbau Teil 3 von 4: "Wie kommst du am besten ans Ziel?"

**Was Claude Code gemacht hat**
- Vergleich Auto / ÖV als zwei Karten mit Ersparnis-Zeile (`src/ui/mode_cards.py`), Regler "Parkdauer".
- `compare_modes()` neu: Empfehlung nach Priorität statt über einen Zeitwert in CHF, Kilometerkosten wieder dabei (Platzhalter `COST_PER_KM_CHF`).
- Alte Empfehlungskarte und den einzelnen Google-Maps-Button entfernt, weil sie der neuen Empfehlung widersprochen hätten. Tests angepasst.

**Was wir selbst angepasst haben**
- _(bitte ergänzen)_

## 25.11.2026 – Frontend-Umbau Teil 4 von 4: "Parkhausprognose"

**Was Claude Code gemacht hat**
- Unplausible Prognose (Urania 130 → 194 → 130) untersucht: Ursache war die alte Rückwärtsrechnung entlang der "typischen Woche", nicht Zeitzone, Feiertage oder Feature-Reihenfolge. Regressionstest geschrieben.
- `predict_free()`: keine Abrundung auf 15 min mehr, Kurve beginnt exakt beim Live-Wert, Modell läuft pro Parkhaus nur einmal. Neu: `forecast_curve()`.
- Komponente `src/ui/forecast.py` (Altair) ersetzt das Diagramm "Belegung". Ampel-Schwellen in Karten, Stadtkarte und Prognose vereinheitlicht.

**Was wir selbst angepasst haben**
- _(bitte ergänzen)_

## 28.11.2026 – Experiment: bestes Modell für andere Prognosehorizonte

**Was Claude Code gemacht hat**
- Neues Skript `src/ml/compare_horizons.py`: trainiert dieselben 9 Modelle für mehrere Horizonte (z. B. 15 min, 1 h, 3 h, 6 h) und vergleicht sie auf dem Validierungsset mit den Baselines "gleich wie jetzt" und "typische Woche". Speichert kein Modell und ändert `docs/` nicht.
- Erster Lauf mit 5 Wochen echter Daten: k-NN (k=20) ist nicht überall am besten; bei 3 h und 6 h schlagen eigene Modelle die "typische Woche" deutlich.

**Was wir selbst angepasst haben**
- _(bitte ergänzen)_

## 28.11.2026 – Experiment: Genauigkeit der Prognose-Regel für andere Ankunftszeiten

**Was Claude Code gemacht hat**
- Neues Skript `src/ml/evaluate_forecast_rule.py`: trainiert das 1-h-Modell nur im Speicher und misst die Regel aus `predict.py` (Linie bis 1 h, danach "typische Woche") rückwirkend auf dem Validierungszeitraum für 15 min bis 6 h. Benutzt die Funktionen aus `predict.py` selbst, speichert nichts.
- Ergebnis mit 5 Wochen echter Daten: Regel 3.5 (15 min), 7.1 (1 h), 14.5 (3 h), 16.1 (6 h) Plätze daneben; eigene Modelle pro Horizont 2.7 / 6.7 / 10.9 / 12.0.

**Was wir selbst angepasst haben**
- _(bitte ergänzen)_

## 28.11.2026 – Eigene Modelle für spätere Ankunftszeiten (2, 3, 4 und 6 Stunden)

**Was Claude Code gemacht hat**
- `train.py` trainiert zusätzlich ein Modell pro Horizont (`LONG_HORIZONS_MIN` in `src/config.py`), gleich ausgewählt (Validierung) und einmal getestet; neuer Abschnitt im Bericht. `--long-horizons` ohne Wert = nur das 1-h-Modell.
- `features.build_table` kann zusätzliche Zielspalten (z. B. `free_in_180min`), `time_split` hat einen Parameter für die Lücke an den Grenzen.
- `predict_free()`: bis 1 h unverändert; danach wird zwischen zwei Modellen überblendet (bei 90 min zählen das 1-h- und das 2-h-Modell je zur Hälfte), nach dem letzten Modell wie bisher die "typische Woche". Alte `model.pkl` ohne Zusatzmodelle funktionieren weiter.
- `evaluate_forecast_rule.py` vergleicht alt und neu. Mit 5 Wochen echter Daten (Validierung): 2 h 12.0 → 10.8, 3 h 14.5 → 12.0, 4 h 15.4 → 13.0, 6 h 16.1 → 13.8 Plätze daneben. Bis 1 h keine Änderung.
- Tests ergänzt (186 bestanden), README aktualisiert.

**Was wir selbst angepasst haben**
- Idee von Loïc: für spätere Ankunftszeiten ab ca. 90 min andere Modelle verwenden.
- _(bitte ergänzen)_

## 01.12.2026 – Branch long-horizon-forecast geprüft, neu trainiert, App fürs Handy

**Was das KI-Tool gemacht hat**
- Branch `long-horizon-forecast` ausgecheckt. 2 Tests schlugen fehl, weil der `predict.py`-Teil fehlte; Commit 36c8ae2 von `main` lokal per Cherry-Pick übernommen → 186 Tests bestanden.
- Neu trainiert auf der ganzen Datenbank (12 Monate, Test 08.–22.11.2026): 1-h-Modell k-NN (k=20), Test-MAE 7.24 (Baseline 9.98). Zusatzmodelle (alle k-NN, k=20): 2 h 10.26, 3 h 12.18, 4 h 13.36, 6 h 14.73 Plätze daneben.
- `evaluate_forecast_rule.py` (Validierung): App mit Zusatzmodellen vs. alte Regel: 2 h 15.13 → 12.97, 3 h 18.88 → 15.63, 4 h 20.08 → 17.40, 6 h 21.10 → 19.27. Bis 1 h gleich.
- Handy-Ansicht: weniger Abstände, Zahlenreihen bleiben nebeneinander, Karte auf dem Handy 340 px hoch, Zoom passt auf schmale Bildschirme, Hinweis auf die Seitenleiste (`styles.py`, `map_view.py`, `app.py`).
- Fehler behoben: ein CSS-Kommentar enthielt `<key>`; der Sicherheitsfilter von `st.html` (DOMPurify) hat deshalb das ganze CSS gelöscht und die App sah unformatiert aus. Neuer Test `test_css_has_no_tag_like_text`.

**Was wir selbst angepasst haben**
- _(bitte ergänzen – z. B. Kontrolle auf dem eigenen Handy)_
