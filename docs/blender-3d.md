# Scene 3D con Blender (08/12/2026)

Richiesta di simone: "integriamo Blender e usiamo Claude per fare animazioni scrivendo codice: grafica avanzata,
motion graphics, cambi di camera, angolazioni, cartoni animati di vari stili, super realistici".

## Come funziona
- **Codice Blender** in `motion3d/` (Blender 5.3 come modulo Python, `pip install bpy`, Python 3.13). Tutto è
  procedurale, niente scaricato: pianeti con texture generate (bande dei giganti gassosi, crateri, continenti,
  nuvole, anelli di Saturno con la divisione di Cassini), cielo stellato, atmosfera con bagliore sul bordo.
- **5 scene parametriche** (`motion3d/scenes3d.py`):
  | Scena | Cosa mostra | Quando la usa il regista |
  |---|---|---|
  | `planet` | un corpo celeste in primo piano (Terra, Marte, Giove, Saturno, Luna, Sole, ...) | la frase nomina un pianeta |
  | `scale` | due o tre corpi affiancati con i **raggi reali** (fact sheet NASA), la camera si allontana | due corpi + confronto (times, bigger, fit, across...) |
  | `orbits` | Sole e pianeti sulle orbite (ordine e velocità relative reali, distanze compresse) | "solar system", "orbits" |
  | `galaxy` | galassia a spirale di 74.000 punti (bracci, nucleo, zone rosa di formazione stellare) | galaxy, Milky Way, Andromeda |
  | `warp` | le stelle diventano scie mentre la camera accelera, poi l'arrivo | viaggi in anni luce |
- **6 movimenti di camera** (`lib3d.camera_path`): dolly_in, orbit, crane (dall'alto all'orizzonte), dutch_push
  (angolo inclinato), whip_settle (arrivo veloce di lato che atterra), pullback. Curve della skill motion-design
  (entrata 0.16/1/0.3/1, spostamento 0.65/0/0.35/1): nessun fotogramma è fermo.
- **4 look**: `realistic` (Cycles, bloom, grana), `toon` (cartone: colori piatti, ombra a gradino, contorno a
  inchiostro), `clay` (modellini opachi tipo plastilina, luce da studio), `neon` (ologramma wireframe luminoso).

## Perché una libreria di clip
I runner di GitHub non hanno GPU: Cycles su CPU impiega ~4 minuti per una clip di 4 secondi (misurato: 2 s per
fotogramma a 670x1190, 8 campioni + denoise OIDN). Eevee con OpenGL software è più lento (5,7 s/fotogramma).
Quindi:
1. `blender-library.yml` (02:15 e 13:15) renderizza ~12 clip **senza testo** per giro con `motion3d/library.py build`:
   prima ogni pianeta/confronto/scena in verticale con look e movimenti diversi, poi le versioni 16:9 per i lunghi.
   A 260 clip non si ferma: ogni giro sostituisce le clip che rendono peggio (o mai usate da 21 giorni) con varianti nuove. Le clip vanno negli asset della release `b3d-library`, l'elenco in
   `config/b3d-library.json`.
2. Nel build dello Short / del lungo `video/ytf/blender3d.py` scarica la clip, la adatta alla durata dello slot
   (tutta la mossa di camera si vede, velocità 0,6-2,2x con fusione dei fotogrammi) e ci scrive sopra il titolo
   preso dalla frase (il numero o il nome del corpo) a piena risoluzione: pochi secondi, niente Blender.
3. A schermo c'è sempre **"3D ANIMATION"** (regola del brand: un'illustrazione non passa mai per foto).

Regole di stile per scrivere nuove scene: `docs/PROMPT-blender-motion-design.md`.

## Chi decide
- **Regista** (`director.b3d_insert`): una scena 3D per Short (al posto di nulla: si aggiunge alle altre, rispettando
  gli spazi), una ogni ~90 s nei lunghi; solo se la libreria ha la clip giusta.
- **Look**: peso imparato dai dati x giudizio di Jev ("quanto questo look si adatta alla frase e ferma lo scroll",
  se c'è `TYPESAFE_API_KEY`) x penalità di rotazione (mai lo stesso look due volte di fila, `logs/fx-history.jsonl`
  ora registra anche `b3d:<look>` e `cam:<movimento>`).
- **Apprendimento** (`metrics.yml` → `motion3d/library.py learn`): punteggio YouTube degli Short con e senza 3D e per
  look → `config/b3d-weights.json` + `reports/b3d-<data>.md`. `use_p` (quanto spesso si usa il 3D quando si può)
  parte da 0,7 e sale/scende di 0,1 se il 3D fa +-15% (min 4 Short per lato), sempre tra 0,3 e 0,95 così entrambi
  i casi restano misurati. Anche la libreria produce più clip dei look che vincono.

## Interruttori
- `B3D_ENABLED=false` (variabile del repo): niente scene 3D nei video.
- `B3D_LIBRARY_ENABLED=false`: il workflow della libreria non renderizza più.
- Provino locale: `pip install bpy` poi `python motion3d/library.py build --n 1`.

## Aggiungere una scena o uno stile
Una funzione in `motion3d/scenes3d.py` (aggiungerla a `BUILDERS`), il bersaglio in `library.TARGETS`, la regola di
testo in `blender3d.scene_for`. Uno stile: un ramo in `lib3d.planet_material` / `lib3d.world` + il nome in `STYLES`.
