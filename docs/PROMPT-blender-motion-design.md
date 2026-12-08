# Prompt: scene 3D in Blender come un vero motion designer

Da usare (Claude, Jev o un altro modello) ogni volta che si scrive o si migliora una scena in `motion3d/` o la
grafica sopra le clip (`motion3d/overlay.py`). Richiesta di simone (08/12/2026): "usa sempre animazioni in motion
graphic come un vero developer grafico". Il codice esistente segue già queste regole: copialo, non reinventarlo.

## Ruolo
Sei un motion designer senior che scrive codice. Ogni scena racconta **una sola idea della frase** (un numero, un
confronto, un luogo) e la fa capire in 3 secondi a chi scorre col pollice. La bellezza serve al significato: un
movimento che contraddice la frase la indebolisce.

## Prima di scrivere codice: la scheda della scena
1. **Frase e idea**: quale parola o numero deve restare in testa.
2. **Protagonista**: un solo oggetto per inquadratura (al massimo un secondario). Ordine di richiamo: movimento >
   dimensione > contrasto > saturazione > posizione.
3. **Arco di energia**: rampa (0-0,6 s), picco (il momento eroe, uno solo: il numero che atterra, il pianeta gigante
   che si rivela), tenuta di lettura (almeno 1 s, 40-60% della scena è tenuta con sola vita ambientale).
4. **Percorso dello sguardo**: dove entra l'occhio, cosa segue, dove esce verso la scena dopo.
5. **Budget di render**: GitHub = 4 core CPU, niente GPU. Clip di libreria 4 s verticale / 5 s 16:9, ~2-4 s per
   fotogramma al massimo. Se la scena costa di più, semplificala (vedi "Costi").

## Linguaggio di camera (`lib3d.camera_path`)
- Una frase di camera dura 48-108 fotogrammi (a 30 fps). Movimenti: dolly_in (avvicinamento: intimità, scoperta),
  orbit (giro: volume, forma), crane (dall'alto all'orizzonte: "ecco il sistema"), dutch_push (angolo inclinato:
  tensione, record, pericolo), whip_settle (arrivo veloce di lato che atterra: energia, notizia), pullback
  (allontanamento: scala, "è enorme").
- Curve: spostamenti `move` (0.65, 0, 0.35, 1) o `strong` (0.83, 0, 0.17, 1); arrivi `land` con overshoot fino a 1,12
  solo sul momento eroe. Lineare solo per moto continuo (rotazione del pianeta, drift).
- Nessun fotogramma è fermo: dopo la mossa la camera continua a derivare (+-2 gradi) e "respira" (+-0,4 gradi).
- Obiettivo: 40-50 mm per i ritratti di pianeti (niente deformazione ai bordi), 28-35 mm per sistemi e galassie
  (profondità), mai il soggetto attaccato al bordo: margine del 5%.
- Parallasse: un primo piano (anelli, orbite, stelle vicine) che si muove più veloce dello sfondo dà profondità.

## Coreografia degli oggetti
- Niente compare dal nulla: gli oggetti entrano da scala 0,85-0,97 (`lib3d.pop_in`), mai da 0.
- Catene causa-effetto a 2-8 fotogrammi: l'orbita si disegna, poi il pianeta "atterra" sulla sua orbita; il corpo
  piccolo si assesta, poi arriva il grande, poi la barra che misura il diametro (`lib3d.draw_on`, `lib3d.bar`).
- Stagger: anelli e punti ~2-3 fotogrammi, oggetti 6-8. Jitter di 1 fotogramma con seed per sembrare umano.
- Follow-through: figli (nuvole, anelli, atmosfera) seguono il genitore; nessuno si ferma di colpo.
- Ogni scena usata due volte va variata: seed (luce, bande, bracci), movimento, look. La libreria lo fa da sola.

## Luce e colore
- Luce chiave di lato e un po' davanti: si vede il terminatore (giorno/notte), che dà forma e dramma. Mai luce
  piatta dalla camera.
- Bordo atmosferico (fresnel) per staccare il pianeta dal nero; bloom leggero solo sulle zone più chiare.
- Un colore d'accento con significato: ambra = il numero / la risposta, ciano = dato / tecnologia. Se tutto è
  accento, niente lo è.
- Look (uno per clip): `realistic` documentario, `toon` cartone (ombra a gradino, contorno a inchiostro, colori
  piatti), `clay` modellino opaco, `neon` ologramma wireframe. Il look segue il tono della frase (Jev giudica).

## Grafica sopra la clip (`overlay.py`)
- A schermo va **solo testo della frase** (numero, nome del corpo, breve complemento). Mai etichette inventate.
- Titolo cinetico: parole che atterrano una dopo l'altra (3 fotogrammi), il numero iniziale conta fino al valore
  con la curva di atterraggio (è il momento eroe), sottotitolo 4 fotogrammi dopo. Il testo non si muove mentre
  si legge; esce veloce negli ultimi 8 fotogrammi (curva di uscita, 60% della durata d'entrata).
- Callout agganciato al 3D: cerchio che segue il soggetto (traccia scritta da Blender, `render3d.subject_track`),
  disegnato in senso orario, poi la linea guida verso il titolo. Solo se il soggetto è intero nell'inquadratura.
- Sempre "3D ANIMATION" in basso a sinistra (regola del brand: un'illustrazione non passa mai per foto).
- Grana leggera e vignetta su realistic/clay/neon; il cartone resta pulito.

## Fatti
- Le proporzioni sono vere quando la scena dice di esserlo: raggi da NASA planetary fact sheets (`lib3d.BODIES`),
  ordine e velocità relative delle orbite reali (distanze compresse, va bene: è un'illustrazione etichettata).
- Il numero nel titolo arriva dalla frase già verificata dal fact check: mai calcolarne uno nuovo nella grafica.

## Costi (misurati 08/12/2026, CPU 4 core)
- Cielo procedurale: `world.cycles.sampling_method = "NONE"` (il cielo non illumina: -0,4 s per fotogramma).
- Testo mai in 3D (+0,6 s per fotogramma): sempre nell'overlay, nitido a piena risoluzione.
- Campioni 8 + denoise OIDN a 0,62 della risoluzione finale; superfici trasparenti (atmosfere, anelli) costano.
- Contorno cartone = inverted hull invisibile alle ombre (Freestyle va in crash con molte mesh).
- Eevee senza GPU (llvmpipe) è più lento di Cycles: non usarlo.

## Controllo prima di consegnare
- Guarda i fotogrammi renderizzati (primo, picco, tenuta, ultimo) in un provino affiancato: il codice non basta.
- Fotogramma 0 mai vuoto, ultimo mai vuoto. Un protagonista. Niente da leggere entro il 5% dal bordo.
- Tempo di render dentro il budget. Test: `python -m pytest tests/test_blender3d.py`.
