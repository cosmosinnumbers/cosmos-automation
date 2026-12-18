# Prompt: video lunghi coinvolgenti (03/11/2026, ottimizzato il 17/12/2026)

Richiesta di simone del 03/11/2026: il video lungo deve intrattenere ed essere coinvolgente per chi guarda. Niente
capitoli: non servono allo spettatore. Più immagini per ogni parte. La voce parla a chi guarda: fa domande, chiede
di commentare e di seguire, e presenta la guida LOOK UP su Gumroad, anche con uno spot a metà video. Titoli e hook
sono specifici e chiari, scritti come copywriting o nello stile dei video in trend della nicchia. Tutto gira su
GitHub Actions, mai sul PC.

Valgono le regole già fissate: solo asset liberi su YouTube (NASA/ESA, CC0), ogni numero viene dalle fonti, mai un
codice sconto (COSMOS9 tolto il 2/12/2026: nessun codice né a schermo né in descrizione), caricamento solo via API YouTube, nessun ok umano su script e
video (contano i controlli automatici).

Ogni step si fa in ordine, si verifica con test o con un controllo su Actions e solo dopo si passa al successivo.

## Step 0. Procedura settimanale (aggiornata 17/12/2026, si rilegge e si migliora a ogni lungo)

Simone (17/12/2026): "ottimizza prompt sempre". A ogni video lungo si parte da qui, si applica, e alla fine si aggiorna
questa sezione con quello che i dati hanno insegnato (data + numero, mai opinioni).

1. **Argomento dai dati, non dal gusto.** Leggi `07-analytics/metrics/youtube.jsonl` (ultime views per video),
   `research/cosmos/trends-<oggi>.md` (formati, hook, temi in crescita, eventi del cielo) e l'offerta del momento
   (`tools/offer.py`). Fai 3-5 candidati e falli valutare a Jev (`video/ytf/jev.py score_items`, livelli 0-4,
   contesto = numeri del canale). Vince il punteggio più alto; a pari merito, l'evento del cielo più vicino.
2. **Cosa dicono i dati finora (aggiornare ogni volta):**
   - Lunghi: l'unico sopra 100 views è un evento datato e utile ("Geminids 2026", 122 views, uscito 8 giorni
     prima del picco). Liste generiche e storie senza data restano a 8-55 views. → Preferire l'evento del cielo dei
     prossimi 7-10 giorni, con data nel titolo, pubblicato 3-5 giorni prima.
   - Short migliori: Luna (rocce Apollo 17 970, escursione 295 °C 752), scala di Giove (960), Curiosity (863).
     Trend della nicchia (17/12): formato scale_zoom e tema moon in testa. → Mescolare evento + Luna + confronti
     di scala visivi.
   - 17/12/2026: Jev sceglie "Superluna della Vigilia" 0,82 contro Luna in numeri 0,68, scala 0,67, solstizio 0,48,
     Voyager 0,29.
3. **Chi scrive.** `longform-auto` dipende da LLM gratuiti: dal 21/11 fallisce quasi sempre (Gemini 429, Groq/
   GitHub Models 429, GLM senza saldo; 12/12 di nuovo). Se il sabato fallisce o se Simone chiede il lungo, lo scrive
   Claude a mano in `longform/specs/<id>.json` (stesso schema dei lunghi precedenti) e lo fa passare da
   `longform-auto` con `spec` (stessi controlli: numeri nelle fonti, script_check, revisore).
4. **Fonti leggibili prima di scrivere.** Il container non raggiunge nasa.gov: fai una prova a secco con una spec
   che contiene solo `sources` (il log stampa i testi che vede il fact check) e scrivi SOLO con i numeri stampati.
   Solo domini primari (`auto_short.ALLOWED`); EarthSky, Star Walk, riviste vengono rifiutati. Un numero che non è
   in una fonte si ottiene con `calc` dagli operandi delle fonti, oppure non si dice.
   Il revisore dei fatti vede solo i primi 6.000 caratteri di ogni fonte (gli atti ne ricevono anche meno): un
   numero che compare dopo (es. temperature della Luna in /moon/facts, 17/12) viene bocciato anche se c'è. Usa i
   numeri dell'inizio della pagina e metti in `sources` dell'atto tutte le fonti che la frase cita.
   Il revisore boccia anche: frasi che collegano due fatti in modo non detto dalla fonte ("supermoon → spring tide"),
   attribuzioni "NASA says/puts it", promesse numeriche nel finale non ripetute dalla fonte dell'atto.
   Pagine NASA lette bene: science.nasa.gov/moon/facts, /moon/tides, /moon/moon-phases, spaceplace.nasa.gov/
   moon-distance, What's Up del mese. Supermoon: science.nasa.gov/moon/supermoons (14% / 30% / perigeo 363.300 km), nasa.gov/blogs/watch-the-skies/
   2026/01/16/... (Christmas Eve Supermoon). 404: /moon/supermoon, /moon/moon-illusion, /mission/apollo-17.
5. **Durata 8-10 minuti, mai sotto 8:00** (sotto 8 minuti niente annunci a metà: Geminidi 7:46). Con la voce a 1,1
   servono almeno 1.550 parole: 1.404 parole = 7:35 (superluna, 17/12), 1.567 parole ≈ 8:25.
6. **Data giusta per lo spettatore.** Gli eventi si dicono con la data degli Stati Uniti e dell'Europa quando
   cambiano (es. luna piena 23/12 sera negli USA = 24/12 in UTC/Europa).
7. **Visual:** ogni atto ha almeno una scena di grafica dati che si capisce senza audio (scale/compare/bars) e, dove
   il soggetto è un corpo celeste, la scena 3D Blender della libreria (regole in PROMPT-blender-motion-design.md).
   Ricontrolla `assets.yaml` prima della build: la ricerca NASA porta spesso immagini fuori tema.
8. **Prima della build:** cerca parole doppie e refusi nella narrazione (`grep -E "\b(\w+) \1\b"`): la voce li
   legge così come sono (17/12: "and and" ha costretto a rifare 45 minuti di build). Ricontrolla le immagini con un
   foglio di anteprime: al secondo giro di longform-auto la ricerca NASA riporta le stesse immagini sbagliate.
9. **Dopo la build:** QC video almeno 90/100, durata, sottotitoli en + it, es, pt, de (`tools/srt_translate.py`;
   lo step ha 25 minuti e di solito fa solo it: es a mano in `longform/<id>/captions/<id>.es.srt` e poi
   `youtube-long-upload` con `captions=<videoId>`; pt/de li completa captions-backfill), miniature A/B, descrizione con fonti + link del negozio da
   `config/stores.json` / offerta del momento. Caricamento solo via API (`youtube-long-upload`), slot del primo
   pomeriggio europeo (16:00 Roma) 3-5 giorni prima dell'evento.
10. **Chiusura:** aggiorna questa sezione (dati, cosa ha funzionato), la copia in
   `/mnt/project-files/prompt/prompt-video-lunghi-coinvolgenti.md` e la memoria del progetto.

## Step 1. Una storia sola, senza capitoli a schermo

- Lo script resta diviso in "atti" (6-8) solo per il ritmo interno: ogni atto apre rispondendo alla domanda lasciata
  da quello prima e chiude con una nuova domanda o una svolta.
- La voce non annuncia mai un capitolo o una parte ("Chapter 2", "Part three", "In this section"). I passaggi tra
  atti sono frasi che tirano avanti ("So if that is true, why does NASA…?").
- A schermo: niente cartelli "CHAPTER 01", niente titoli di capitolo, niente Typewriter di capitolo.
- In descrizione: niente elenco di capitoli con i minuti.
- Il QC non chiede più "almeno 3 capitoli" quando lo script dice `chapters: false`.
- Tra un atto e l'altro restano la transizione (glitch o zoom-through) e il riser, che fanno ritmo senza nominare
  niente.

## Step 2. Parlare a chi guarda

Nella narrazione:
- "you" in tutto il video: almeno una frase su cinque si rivolge allo spettatore ("Picture yourself standing on…").
- Almeno 4 domande dirette allo spettatore, sparse. La prima entro il primo minuto, dove si chiede di scommettere
  ("Before I tell you, guess: closer to 10 or to 100? Write it in the comments.").
- 2 battute "ask": una domanda breve, al massimo 12 parole, a cui si risponde nei commenti. Compare a schermo con il
  Typewriter ("> your turn" + domanda). Una nella prima metà, una nel finale.
- 1 invito a seguire il canale, una sola volta e subito dopo il momento "wow" più forte, mai all'inizio:
  "If numbers like this make your day, follow: there is a new one every day."
- Mai "smash the like", "in this video", "did you know" o saluti.

## Step 3. Lo spot della guida a metà video

- Una battuta "spot" tra il 35% e il 65% del video, subito dopo aver dato valore e mai mentre una domanda è aperta
  da meno di 20 secondi. Sono 2 frasi, al massimo 40 parole: cos'è LOOK UP (la guida per principianti per trovare
  in cielo quello di cui parliamo) e dove si trova ("link in the description"). Mai prezzo o codice.
- A schermo c'è la scena Phone Screens con la copertina della guida ("LOOK UP · Link in description").
- Alla fine c'è un secondo richiamo a LOOK UP nelle ultime 3 battute, più un'ultima domanda per i commenti.
- LOOK UP compare quindi esattamente 2 volte: nello spot e nel finale.

## Step 4. Più immagini, mai una foto ferma

- Ogni battuta (1-2 frasi, circa 5 s) ha il suo visual. Almeno 30% foto o clip vere e almeno 40% grafica dati,
  mai tre dello stesso tipo di fila (regole già presenti).
- Ogni atto ha almeno 3 query di immagini diverse: niente stessa query due volte nello stesso atto.
- Il montaggio taglia comunque ogni inquadratura sopra gli 8 s e trasforma in testo animato i numeri detti (PR #35).

## Step 5. Titolo e hook da copywriter

Il titolo:
- specifico: il soggetto concreto più un numero vero o un contrasto preciso ("Why NASA Will Fly Past Europa 49
  Times", non "The Secret of Europa");
- chiaro in 2 secondi, al massimo 60 caratteri, con una sola promessa e senza parole vaghe da sole (secret,
  mystery, amazing, insane, shocking, truth, crazy);
- nello stile dei titoli che crescono questa settimana nella nicchia (research/cosmos/trends-*.json: formati, hook ed
  esempi): si copia la struttura, mai il titolo.

L'hook (prima frase, entro 5 s, al massimo 14 parole):
- è la promessa del titolo detta con altre parole, con il numero o il contrasto subito;
- nelle prime 75 parole ci sono la posta in gioco, la promessa del finale e la prima domanda allo spettatore.

Ci sono 2 titoli alternativi per il test A/B, con hook diversi (paradox, extreme_number, comparison, question, you).
Il critico di ritenzione dà un voto anche a "engagement", cioè quanto il video parla a chi guarda: deve essere
almeno 7.

## Step 6. Controlli automatici (script_check)

Bloccano lo script e lo rimandano allo scrittore:
- parole che annunciano un capitolo o una parte;
- meno di 4 domande con "you" o "your";
- battute "ask" diverse da 2, battuta "spot" diversa da 1 o fuori dal 35-65%;
- LOOK UP diverso da 2 volte (spot + ultime 3 battute), oppure un codice sconto o un prezzo nella narrazione;
- un titolo senza numero o contrasto, più lungo di 60-70 caratteri o con parole vaghe da sole;
- un atto con meno di 3 query di immagini diverse.

## Step 7. Misurare e correggere

- Dopo 7 giorni da ogni lungo, metrics.yml legge la ritenzione (r25/r50/r75) e i commenti. Il report del lunedì
  confronta lo spot (calo di ritenzione nei 20 s dello spot), le battute ask (commenti arrivati) e i titoli A/B.
- Se lo spot fa perdere più di 5 punti di ritenzione, va spostato più tardi o accorciato. Se le domande non portano
  commenti, vanno cambiate in domande a scelta (A o B).
