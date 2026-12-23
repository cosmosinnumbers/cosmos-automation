# Apprendimento da tutti i canali (2026-12-23)

Post letti: 167 (solo video: Short, Reel, video Threads/TikTok; almeno 12 ore di vita, ultimi 45 giorni), raggruppati in 69 contenuti (lo stesso video su più canali conta una volta).

Punteggio = volte la mediana del canale (1 = nella media). Instagram: views, tempo medio di visione, interazioni (salvataggi e condivisioni pesano di più); YouTube: views e % visto; Facebook, Threads, TikTok: views. Contenuto = media pesata dei canali (IG 30%, YT 30%, TikTok 15%, Threads 15%, FB 10%).

## Cosa ha funzionato
- **Curiosity Explores Mars for 5,091 Days**: 3.568x, 863 views totali (youtube 3.57x); temi: Record e missioni, Pianeti e lune; ore 15; 2026-12-05
- **Is the Moon really 14 percent bigger?**: 3.14x, 728 views totali (youtube 3.14x); temi: Scala e dimensioni, Pianeti e lune; ore 16; 2026-12-20
- **The Sun's Atmosphere Hits 2 Million Degrees**: 3.0x, 3 views totali (facebook 3.0x); temi: Estremi (temperatura, velocità); ore None; 2026-12-16
- **The Moon is slowly moving away**: 2.886x, 381 views totali (youtube 2.89x); temi: Luce, distanze e anni luce, Pianeti e lune; ore 21; 2026-12-21
- **Apollo 17 Returned 110 Kilograms of Moon Rocks**: 2.807x, 985 views totali (youtube 3.51x, threads 1.4x); temi: Pianeti e lune; ore 21; 2026-11-28
- **How a 12,800-Pound Spacecraft Flew 550 Miles Over Mars**: 2.403x, 74 views totali (youtube 3.25x, threads 0.7x); temi: Record e missioni, Pianeti e lune; ore 21; 2026-11-30

## Cosa no
- The far side of the Moon is not dark: 0.339x, 11 views (Scala e dimensioni, Pianeti e lune)
- This Barred Galaxy Sits 60 Million Light-Years Away 60 million light-years aw: 0.4x, 4 views (Luce, distanze e anni luce, Galassie, nebulose, stelle)
- This Dead Galaxy Holds Gas 40 Times Wider Than Its Stars (ESO data): 0.418x, 51 views (Scala e dimensioni, Galassie, nebulose, stelle)
- 5 Things You Can See Tonight Without a Telescope: 0.605x, 8 views (Telescopi)

## Regole dai dati (almeno 3 contenuti, differenza almeno 20%)
- NO: Telescopi (theme, -39%, n 4)
- NO: Paradosso (hook, -34%, n 3)
- NO: Notizia con un numero forte (format, -29%, n 4)
- NO: Missione + intoppo concreto (format, -29%, n 4)
- NO: Spiegone di un concetto (theme, -26%, n 5)
- SI: Cosa ti succederebbe su X (format, +25%, n 3)
- NO: Domanda (hook, -24%, n 7)

## Temi (media ridotta verso 1 finché i dati sono pochi)
- Estremi (temperatura, velocità): 1.474x su 2 contenuti
- Pianeti e lune: 1.321x su 28 contenuti
- Record e missioni: 1.313x su 17 contenuti
- Scala e dimensioni: 1.293x su 7 contenuti
- Luce, distanze e anni luce: 1.247x su 10 contenuti
- Galassie, nebulose, stelle: 1.098x su 11 contenuti
- Notizia del giorno: 1.089x su 3 contenuti
- Spiegone di un concetto: 0.981x su 5 contenuti
- Telescopi: 0.811x su 4 contenuti

## Decisioni automatiche
- Prossimo video lungo: sulla scia di "The Moon is slowly moving away" (2.886x). longform-auto lo usa come indicazione di argomento quando non ne riceve una.
- Clip del giorno: tools/day_clip.py sceglie la clip non usata con il punteggio previsto più alto (1 giorno su 5 prova il tema meno testato).
- Clip dei nuovi video lunghi: tools/auto_clips.py ordina i capitoli con gli stessi pesi.
- Lo scrittore dei video lunghi riceve i temi che vanno e quelli da evitare.

## Medie per canale

- youtube:long: 4 post, mediana views 22.5
- youtube:short: 55 post, mediana views 132
- instagram:reel: 31 post, mediana views 116
- facebook:reel: 42 post, mediana views 1.0
- threads:video: 35 post, mediana views 10
