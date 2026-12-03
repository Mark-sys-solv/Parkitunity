# City photos: sources and licences

The hero at the top of the page shows a photo of the chosen city. All photos come
from [Wikimedia Commons](https://commons.wikimedia.org) and are free to use under the
Creative Commons licence named below, as long as the author and the licence are named.
The app shows this credit on each photo (top right corner of the hero) and in the footer.

The files were downloaded as 1920 px wide versions and saved again with stronger
JPEG compression (about 160 to 330 KB each); nothing else was changed. The dark
shade over the photo is added by the CSS of the page, not in the files.

| File | Shows | Author | Licence | Source |
|---|---|---|---|---|
| `zurich.jpg` | Grossmünster on the Limmat river | Jakub Hałun | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0) | https://commons.wikimedia.org/wiki/File:Grossm%C3%BCnster_and_Limmat_River,_Zurich,_20250330_1239_7931.jpg |
| `basel.jpg` | The Rhine and Basel Minster | kuhnmi | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0) | https://commons.wikimedia.org/wiki/File:Ausblick_auf_den_Rhein_und_zum_Basler_M%C3%BCnster_(11621092183).jpg |
| `bern.jpg` | The old town seen from the Rosengarten | Daniel Kraft | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0) | https://commons.wikimedia.org/wiki/File:Bern_Altstadt_von_Rosengarten_20211007.jpg |
| `geneva.jpg` | The harbour with the Jet d'eau | Thibaut120094 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0) | https://commons.wikimedia.org/wiki/File:Rade_de_Gen%C3%A8ve_2010-10-02.JPG |
| `st-gallen.jpg` | The abbey courtyard with the cathedral | JoachimKohler-HB | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | https://commons.wikimedia.org/wiki/File:Klosterhof_mit_Stiftskirche_St._Gallen.jpg |
| `winterthur.jpg` | The towers of the town church | JoachimKohler-HB | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | https://commons.wikimedia.org/wiki/File:T%C3%BCrme_der_Stadtkirche_Winterthur.jpg |

CC BY-SA ("ShareAlike"): the resized files above stay under the same licence as the original.

## Adding a city

1. Add the city to `CITIES` in `src/ui/cities.py` (name, author, licence, source).
2. Save its photo as `static/cities/<city key>.jpg` (landscape, about 1920 px wide, under 400 KB).
3. Add a row to the table above. Without a photo file, the hero shows a plain dark blue background.
