# Apprendimento da tutti i canali (2026-12-05)

Post letti: 144 (solo video: Short, Reel, video Threads/TikTok; almeno 12 ore di vita, ultimi 45 giorni), raggruppati in 60 contenuti (lo stesso video su più canali conta una volta).

Punteggio = volte la mediana del canale (1 = nella media). Instagram: views, tempo medio di visione, interazioni (salvataggi e condivisioni pesano di più); YouTube: views e % visto; Facebook, Threads, TikTok: views. Contenuto = media pesata dei canali (IG 30%, YT 30%, TikTok 15%, Threads 15%, FB 10%).

## Cosa ha funzionato
- **2028: NASA now plans to put astronauts back on the Moon, and two landers (SpaceX Starship**: 5.0x, 5 views totali (facebook 5.0x); temi: Pianeti e lune; ore None; 2026-10-26
- **What a light-year really is**: 4.382x, 1187 views totali (instagram 4.84x, facebook 3.0x); temi: Luce, distanze e anni luce, Spiegone di un concetto; ore 21; 2026-11-03
- **The most common planet size in the galaxy doesn't exist in our solar system. 🪐 Bigger tha**: 3.765x, 64 views totali (threads 3.77x); temi: Scala e dimensioni, Galassie, nebulose, stelle, Pianeti e lune; ore None; 2026-10-22
- **NASA's Roman Telescope Got Sharper by Moving a Mirror**: 3.307x, 938 views totali (youtube 3.31x); temi: Telescopi; ore 20; 2026-10-22
- **NASA's Perseverance rover has now driven 45.22 km on Mars: the longest drive ever on anoth**: 3.0x, 3 views totali (facebook 3.0x); temi: Record e missioni, Pianeti e lune; ore None; 2026-10-24
- **The Sun you see is 8 minutes old**: 2.891x, 378 views totali (threads 6.0x, youtube 1.34x); temi: Luce, distanze e anni luce; ore 21; 2026-11-06

## Cosa no
- The Nearest Star to the Sun Is Invisible to the Naked Eye: 0.482x, 25 views (Luce, distanze e anni luce, Galassie, nebulose, stelle)
- 5 Things You Can See Tonight Without a Telescope: 0.495x, 8 views (Telescopi)
- This Gas Giant Weighs 8.48 Jupiters: 0.548x, 123 views (Pianeti e lune)
- Has anyone actually seen Europa's ocean?: 0.555x, 156 views (Record e missioni, Pianeti e lune)

## Regole dai dati (almeno 3 contenuti, differenza almeno 20%)
- NO: Cielo stasera (format, -52%, n 3)
- NO: ore 22 (hour, -33%, n 3)
- NO: ore 15 (hour, -30%, n 9)
- SI: headline lunga (short_headline, +26%, n 33)
- NO: ore 16 (hour, -25%, n 4)
- NO: Missione + intoppo concreto (format, -21%, n 5)
- NO: Risposta a una domanda vera (format, -21%, n 5)
- NO: Paradosso (hook, -21%, n 4)
- NO: headline di 40 caratteri o meno (short_headline, -20%, n 27)

## Temi (media ridotta verso 1 finché i dati sono pochi)
- Scala e dimensioni: 1.665x su 8 contenuti
- Telescopi: 1.601x su 5 contenuti
- Luce, distanze e anni luce: 1.556x su 13 contenuti
- Estremi (temperatura, velocità): 1.531x su 2 contenuti
- Pianeti e lune: 1.507x su 30 contenuti
- Notizia del giorno: 1.473x su 7 contenuti
- Spiegone di un concetto: 1.359x su 7 contenuti
- Galassie, nebulose, stelle: 1.339x su 11 contenuti
- Record e missioni: 1.296x su 16 contenuti

## Decisioni automatiche
- Prossimo video lungo: sulla scia di "How a 12,800-Pound Spacecraft Flew 550 Miles Over Mars" (2.269x). longform-auto lo usa come indicazione di argomento quando non ne riceve una.
- Clip del giorno: tools/day_clip.py sceglie la clip non usata con il punteggio previsto più alto (1 giorno su 5 prova il tema meno testato).
- Clip dei nuovi video lunghi: tools/auto_clips.py ordina i capitoli con gli stessi pesi.
- Lo scrittore dei video lunghi riceve i temi che vanno e quelli da evitare.

## Medie per canale

- youtube:short: 55 post, mediana views 164
- youtube:long: 6 post, mediana views 21.5
- instagram:reel: 25 post, mediana views 130
- facebook:reel: 31 post, mediana views 1
- threads:video: 27 post, mediana views 17
