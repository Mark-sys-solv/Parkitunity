# Parkitunity – technical notes

Details that are too long for the [README](../README.md): how the page is built, the theme, the phone
layout, the cities, the prices, the forecast, retraining and the data downloads, and the main
interfaces between the modules. The data sources of every city are described in
[swiss_parking_sources.md](swiss_parking_sources.md).

## 1. Page layout

```
Top:      navigation bar (sticky: logo, city switch, links Map / Forecast / About, light / dark switch
          (sun or moon), language switch DE | EN; English is the default) ·
          city hero: photo of the chosen city with a dark shade, city name, slogan ·
          search bar floating over the bottom of the hero: from · to (addresses, found via Nominatim, or
          coordinates) · date · departure (or arrival) time · "Find parking" (a form: the trip is
          recalculated when it is pressed) · switch "Departure | Arrival" · "Leave now" · "Options"
          popover: max. price/h, parking time, max. walk, enough free spaces, public transport toggle
Overview: "<city> right now": four cards from the live data – free spaces, number of car parks,
          cheapest car park with free spaces, occupancy of all spaces (with a bar)
Results:  map (st.pydeck_chart, 60 %) – light or dark map like the page, garages coloured by predicted
          availability (before a destination is entered: by the free spaces right now), tooltip with
          free spaces and price, recommendation = bigger dot, selected garage = blue ring, start = ring,
          destination = target; start or destination can be set by clicking the map
          next to it (40 %): priority (Balanced / Fastest / Cheapest / Most spaces) · top 3 garages as
          cards (free spaces at arrival of all spaces with a bar, availability, price, walk and total
          time, "Details" selects the garage) · one sentence on whether car or public transport is faster
Details:  tabs: forecast for the selected garage (next 6 h, longer if the arrival is later, at most
          24 h) · car and public transport side by side with time savings and buttons to Google Maps,
          plus a bar chart · table of all garages
Footer:   logo, what the app does and the data sources (occupancy source of the chosen city)
```

`app.py` only puts these parts together; every part has its own module in `src/ui/`.

| File | Content |
|---|---|
| `app.py` | Layout only |
| `src/ui/language.py` | Language switch; every text is written as `tr("German", "English")`; English is the default (`DEFAULT_LANGUAGE`) |
| `src/ui/cities.py` | City switch, which cities have live data or a forecast, example trips, photo credits |
| `src/ui/header.py` | Navigation bar, light / dark switch, city hero |
| `src/ui/search.py` | Search bar, options popover, address lookup status, scroll to the results |
| `src/ui/overview.py` | The four overview cards of the city and the "coming soon" card |
| `src/ui/priority.py`, `garage_cards.py` | Priority control and the top 3 garage cards |
| `src/ui/map_view.py` | Map, legend, picking start / destination on the map, table of all garages |
| `src/ui/forecast.py` | Forecast tab (Altair chart) |
| `src/ui/mode_cards.py`, `charts.py`, `navigation.py` | Car vs. public transport cards, bar chart, Google Maps links |
| `src/ui/footer.py` | Footer with the data sources |
| `src/ui/backend.py` | All backend calls, cached with `st.cache_data` |
| `src/ui/theme.py`, `styles.py`, `text.py` | Colours, CSS, escaping of Markdown characters |

## 2. How the page is styled

The page is built only from Streamlit elements (`st.markdown`, `st.caption`, `st.badge`, `st.progress`,
`st.container`, ...). Custom CSS (`src/ui/styles.py`) finds them in two ways:

- **The `st-key` trick:** Streamlit adds the CSS class `st-key-<key>` to every container and widget that
  has a `key`. `st.container(key="overview")` can therefore be styled with `.st-key-overview { ... }`.
  Some keys carry information for the CSS, e.g. `card_free_1_green` (colour of the bar) or
  `garage_card_2_selected` (blue outline).
- **`data-testid`:** Streamlit's own names of its elements, e.g. `stCaptionContainer` for `st.caption`.

Neither is an official interface of Streamlit: an update of Streamlit can rename them, and then single
rules stop working (the page still works, it only looks plainer).

The CSS is added with `st.html`, which runs it through a safety filter (DOMPurify). That filter deletes
the whole style block if it contains `<` followed by a letter, so the CSS never contains one, not even
in a comment (see `build_css` and `pin_icon`).

The only visible HTML snippet is the light / dark switch (`.pk-theme-switch`, `header.render_theme_switch`).
`search.scroll_to_results` adds a small script (no visible HTML) that scrolls down to the results after
"Find parking", because Streamlit has no command to scroll.

## 3. Theme, colours and logo

**Design:** a calm, dark identity – page `#080D18`, cards `#111A2B`, blue accent `#287BFF`, text
`#F5F7FF` / `#8B9BB4`, green `#22C58B` for free spaces – with a matching light palette. Big numbers,
generous spacing, thin borders, round corners, and only short animations (cards slide in, the hero photo
fades in when the city changes; nothing moves if the device asks for reduced motion).

The look is set in two places:

- `.streamlit/config.toml`: Streamlit's own theme, with a dark and a light palette in `[theme.dark]` and
  `[theme.light]`, the Inter font and the radii. Streamlit's widgets use these colours.
- `src/ui/theme.py` (`DARK` and `LIGHT`): the same colours for our CSS, the map and the charts.

Change a colour in both files; `tests/test_ui.py` checks that they match.

**Light or dark – the reload trick.** Without a choice, the page follows the setting of the device.
Streamlit has no Python command to change the theme while the page is open. So the sun / moon button is a
link that reloads the page with `?embed_options=light_theme` (or `dark_theme`), a URL parameter that
Streamlit reads itself. A reload starts a new session, so the language, the city and the two addresses go
along in the address (`theme.switch_url`) and are read again at the start (`theme.start_value`). Python
learns the shown theme from `st.context.theme.type`.

**Logo:** `static/logo-light-mode.png` (navy letters, for the light page), `static/logo-dark-mode.png`
(light letters, for the dark page) and `static/icon.png` (the "P" alone, in the browser tab).
`header.logo_path()` picks the file that suits the theme. Streamlit serves the folder `static/` at
`app/static/…` because `.streamlit/config.toml` sets `[server] enableStaticServing = true`.

## 4. Phones and touch screens

Made with the iPhone in mind. Below 640 px Streamlit stacks the columns; `styles.py` then hides the nav
links, puts the city switch on its own line, shows the overview cards two by two, keeps date and time on
one line, and makes the map 320 px high, so that you can still scroll past it.

On touch screens (`@media (pointer: coarse)`) text fields use 16 px letters, so Safari does not zoom in
when you tap one, and every button is at least 44 px high. Hover effects are for a mouse only
(`@media (hover: hover)`), so a tapped card does not stay highlighted.

## 5. Cities

The city switch offers Zurich, Basel, Bern, Geneva, St. Gallen and Winterthur (`src/ui/cities.py`). It
shows each city's own name (Zürich, Genève, …) in both languages, because Streamlit remembers the chosen
option by its text.

Which cities have live data comes from the data layer (`src/data/cities/registry.py`): all but Bern,
whose operator shares its data only on request – Bern shows its photo and a "coming soon" card. Choosing
a city fills the search with an example trip in that city; addresses and map clicks then use that city's
area.

**Zurich and Basel have an ML model.** Geneva, St. Gallen and Winterthur publish no history to learn from,
so their numbers are the current occupancy, and the page says so wherever a number could be taken for a
forecast: the hero, a note above the cards and "free now" on them, the forecast tab and its legend, the
map info, the table column "Free now (no ML)" and the footer. Which city has a model is checked on the
model file itself (`cities.has_forecast` → `predict.has_model`): a city whose model file is missing or
cannot be loaded is labelled the same way.

**City photos:** `static/cities/<city>.jpg`, one per city, from Wikimedia Commons under Creative Commons
licences. Author and licence are shown on each photo and listed with the source links in
`static/cities/SOURCES.md`. If a photo file is missing, the hero shows a plain dark blue background.

## 6. Hourly prices

None of the live sources has prices. `data/garage_prices.csv` holds the price of the **first hour on a
weekday during the day** for 63 garages in Zurich, Basel and St. Gallen. They were copied by hand from
the official websites of the parking guidance systems on 3 Dec 2026 (`PRICES_CHECKED_ON` in
`src/config.py`); every row names its source page. `src/data/prices.py` reads the file. Garages without a
price (Winterthur, Geneva and four others) are ranked and costed with
`ASSUMED_RATE_IF_UNKNOWN_CHF_PER_H` (CHF 5.00). Many garages get more expensive after the first hour, so
long stays come out a bit too cheap. Prices change: check the websites again from time to time and update
the CSV and the date.

## 7. Recommendation logic

The time a user enters is the **departure time**, or, with the switch on "Arrival", the time they want
to be at the destination (`arrive_by`). `build_candidates` makes one row per garage:

```
arrival_time    = departure + drive_min                        (different for every garage)
                  arrival - walk_min                           (with an arrival time: park before the walk)
free_at_arrival = predict_free(garage, arrival_time)
walk_min        = straight line x 1.3 at 4.5 km/h, rounded up
```

With an arrival time, public transport asks transport.opendata.ch with `isArrivalTime=1` and takes the
connection that leaves last but still arrives in time; its time is ride + buffer until the wanted
arrival. The comparison cards then show when to leave ("Leave at 13:42").

`rank_garages` scales travel time (drive + walk), price per hour and free spots to 0–1 (min-max) and
adds them up with the weights of the chosen priority (`PRIORITY_WEIGHTS`: Fastest / Cheapest / Most
spaces put 0.7 on their criterion and 0.15 on the other two; Balanced weights all three equally). Garages
further than the longest acceptable walk (default 20 min) come near the end, and more than "enough" free
spots (default 200) do not improve the score. Garages with fewer than 10 expected free spots come last.
The 0–1 scale only uses suitable garages (close enough, enough spots), so one garage 87 minutes away
cannot stretch the scale. Garages above the price limit are not ranked and only shown in grey.

`compare_modes` compares rank 1 of this ranking with the next public transport connection:

```
car:     time = drive + walk             costs = price per hour x length of stay (parking only, no fuel)
transit: time = waiting + travel time    (no price: reliable ticket prices depend on zones, Halbtax, GA, …)
```

Only the travel time decides: the faster option is recommended. With the same time or without transit
data nothing is recommended. **All assumptions** (speeds, weights, prices, …) are commented
constants in `src/config.py` under "Recommendation: assumptions". The car costs are only the
parking costs and are shown as "Parking costs" in the app; fuel and wear are not included.

**Driving times:** with `ROUTING_API_KEY` in `.env`, OpenRouteService's matrix API returns the drives from
the start to all garages in one request (real road network, no live traffic). Without a key, or if the
API fails, the drive is estimated: straight line x 1.4 at 25 km/h (`ROAD_FACTOR`, `AVG_CITY_SPEED_KMH`).

## 8. How `predict_free` combines the models

The 1-hour model and the extra models for 2, 3, 4 and 6 hours (`LONG_HORIZONS_MIN`) each predict one
point in time. `predict_free` turns them into a value for any arrival time (details in the docstring of
`src/ml/predict.py`):

1. **Now:** the latest measurement.
2. **Up to 1 hour:** a straight line from the measurement to the 1-hour forecast.
3. **Between two models** (e.g. 90 min): the "typical week" (mean free spaces at the same weekday and time
   over the last 4 weeks), shifted by how much the two models differ from it, blended linearly. At 90 min
   the 1-hour and the 2-hour model count half each.
4. **After the last model:** the typical week, shifted by the last model's difference; this shift fades
   out (half-life about 1 hour).

The typical week needs the history in `data/parkitunity.db`. Without the database the models still work,
but between two models the curve is a straight line, and after 6 hours it stays at the last forecast.
For Basel (hourly history) the typical week draws a straight line between two full hours.

## 9. Retraining and downloading the history

### Zurich (ParkenDD)

```bash
python -m src.data.download_history             # -> history.csv + data/parkitunity.db (several hours)
python -m src.ml.train                          # -> models/model.pkl + docs/zurich/ (a few minutes)
python -m src.ml.train --holiday                # also use public holidays as a feature
python -m src.ml.train --long-horizons          # only the 1-hour model (faster)
```

`download_history` fetches the history of all Zurich garages (default: last 12 months; `--start` /
`--end` to change) and writes:

- the history into `data/parkitunity.db`, which training and the app read,
- the same as CSV files (git-ignored, not needed afterwards): `data/processed/history.csv`
  (`timestamp`, `garage_id`, `garage_name`, `free`, `total`, ~150 MB) and `data/garages.csv`
  (`id`, `name`, `lat`, `lon`, `total`).

The API allows at most 7 days per request and needs ~10 s per request, so 12 months for all garages take
**several hours**. That is why every finished garage is saved right away in
`data/raw/history_<garage_id>.csv`. If the download stops, start it again: garages that already have a
file are skipped, and at the end all files are merged into `history.csv`. To download a different period,
delete `data/raw/history_*.csv` first. **ParkenDD has no data from 18 July to 18 October 2026.** Run the
download again now and then, so that the app's "typical week" stays up to date.

### Basel (Open Data Basel-Stadt)

```bash
python -m src.data.download_basel               # -> history_basel.csv + data/parkitunity.db (~10 s)
python -m src.ml.train --city basel             # -> models/model_basel.pkl + docs/basel/
```

`download_basel` fetches the Basel history in **one request** (the portal's CSV export has no row limit;
default: last 12 months) into the same database and `data/processed/history_basel.csv`. It cuts free
spaces above the capacity to the capacity (as the live data does) and leaves out values that stay exactly
the same for more than 3 days (stuck sensor or closed garage: "Post Basel" shows 77 free all year,
Rebgasse showed 0 free for 75 days in summer 2026).

All cities share one database; `--city` takes only the garages of that city (their ids start with
`zuerich` or `basel`, `ML_CITY_ID_PREFIXES` in `src/config.py`).

### Synthetic development data

For quick experiments without downloading there is clearly marked synthetic data in a separate file
(never real results):

```bash
python notebooks/generate_synthetic_data.py     # -> data/synthetic.db (8 weeks, real garage ids)
python -m src.ml.train --db data/synthetic.db   # trains on it (overwrites models/model.pkl!)
PARKITUNITY_DB_PATH=data/synthetic.db streamlit run app.py   # the app shows a "synthetic" warning
```

### The model files

The trained models are saved with `joblib` (it comes with scikit-learn) and are in git, so every user gets
the forecast without training. They only load reliably with the scikit-learn version pinned in
`requirements.txt` (1.9.1): after retraining with another version, update the pin and commit the new
files.

## 10. Key interfaces

| Function | Module | Returns |
|---|---|---|
| `predict_free(garage_id, timestamps) -> array` | `src/ml/predict.py` | Predicted free spots, the only source of forecasts (see section 8) |
| `forecast_curve(garage_id, hours=6) -> DataFrame` | `src/ml/predict.py` | `timestamp`, `free_pred` in 15-min steps (via `predict_free`) |
| `build_table(history, extra_horizons_min=None) -> DataFrame` | `src/ml/features.py` | One row per garage per 15 min, with target `free_in_1h` (and one column per extra horizon) |
| `add_features(table, garages, city="zurich") -> DataFrame` | `src/ml/features.py` | Adds the features (shared by training and prediction) |
| `build_candidates(start, ziel, trip_time=None, city="zurich", arrive_by=False) -> DataFrame` | `src/recommendation/candidates.py` | One row per garage: live data, travel times, price, forecast at arrival |
| `rank_garages(candidates, priority, max_walk_min, enough_spots) -> DataFrame` | `src/recommendation/parking_score.py` | Same rows sorted, with `score` and `rank` |
| `compare_modes(best, transit, parking_hours) -> dict` | `src/recommendation/mode_compare.py` | `{"car": {...}, "transit": {...}, "recommendation": "car" \| "transit" \| None}` (fields: `src/models.py`) |
| `fetch_garages(city="zurich") -> list[Garage]` | `src/data/garages.py` | Garages of any city for the app (Zurich via `cities.zurich.fetch_garages`, the others via `cities.registry`) |
| `fetch_occupancy(retries=2) -> list[dict]` | `src/data/cities/zurich.py` | Raw Zurich occupancy per garage: `garage_id`, `name`, `free_spots`, `capacity`, `timestamp` (UTC), `lat`, `lon` |
| `load_city(city) -> DataFrame` | `src/data/cities/registry.py` | Standard table of one city (cached 60 s) |
| `get_transit_options(origin, destination, departure_time=None, arrive_by=False) -> dict \| None` | `src/data/transit_api.py` | Best public transport connection: `duration_min`, `transfers`, `departure`, `arrival`, `sections` (cached 5 min) |
| `get_drives(origin, destinations) -> list[(km, min)]` | `src/data/routing.py` | Drives to many destinations at once (OpenRouteService with a key, otherwise estimated) |
| `geocode(address, viewbox=None) -> (lat, lon) \| None` | `src/data/geocoding.py` | Coordinates of an address in Switzerland (Nominatim, cached, max. 1 request/s) |
| `load_history(garage_id=None, since=None) -> DataFrame` | `src/data/database.py` | Historical occupancy from SQLite |

For transit connections, places can be given as an address string, a `(lat, lon)` tuple or a `Location`.
Changing one of these signatures? Tell the team and update `tests/test_interfaces.py`.

## 11. Code conventions

- Every module, class and function has a Google-style docstring (summary, `Args`, `Returns`, `Raises`
  where relevant); short private helpers (`_name`) have at least one line.
- Comments and docstrings are in English and explain *why* a step is done.
- AI use is documented in one `AI use:` line in each module docstring. Single functions or blocks that
  were written with AI are marked with a short `AI citation:` comment or docstring line.
