# Amazon Ergo come provider LLM

Aggiunto il 02/12/2026 (revisione vendite). Ergo è il primo modello a pesi aperti di Amazon, presentato a re:Invent
il 01/12/2026: 1,1 mila miliardi di parametri (55 miliardi attivi), contesto 1 milione di token, solo testo.
Su Amazon Bedrock costa circa $1 per milione di token in ingresso e $3 in uscita: un video lungo (scrittura,
revisione, critico) sta sotto i 10 centesimi.

Perché: dal 21/11 il video lungo automatico del sabato fallisce perché gli LLM gratuiti sono senza quota (Gemini
429/503, GLM senza credito, Groq limite al minuto). Il lungo è l'unico video YouTube con link cliccabili verso
Gumroad e Amazon.

## Cosa deve fare simone (una volta)
1. Account AWS (console.aws.amazon.com) con carta: lo crea simone.
2. Console AWS, regione **US West (Oregon) us-west-2** → Amazon Bedrock → **API keys** → "Generate long-term API key"
   (scadenza: 1 anno). Se Bedrock chiede di abilitare l'accesso al modello, abilitare **Amazon Ergo 1.0**.
3. GitHub → cosmosinnumbers/cosmos-automation → Settings → Secrets → Actions → nuovo secret `ERGO_API_KEY` con la
   chiave. Mai in chat.
4. Lanciare il workflow `backup-llm-check`: deve stampare `Amazon Ergo: OK`.

Facoltativi (Settings → Variables): `ERGO_REGION` (default `us-west-2`), `ERGO_MODELS` (default
`global.amazon.ergo-1.0,us.amazon.ergo-1.0`), `LLM_FIRST=ergo` per farlo scrivere prima di Gemini anche negli Short.
Consiglio: impostare un budget AWS di 5 $/mese (Billing → Budgets) con avviso email.

## Dove interviene (codice: `video/ytf/ergo.py`)
- Video lunghi (`longform_auto.py`): scrittore dopo Claude e prima di GLM/Groq; revisore dei fatti e critico della
  retention (in quel ruolo resta un modello diverso da Gemini, che scrive per primo).
- Short (`auto_short.backup_llm`): primo dei ripieghi dopo Claude, prima di GLM e Groq.
- Regista delle animazioni (`director.creative_pass`) e autoriparazione (`tools/self_heal.py`).
Ogni risposta passa dagli stessi controlli di prima (fact check, script check). Chiave rifiutata (401/403): Ergo
viene saltato per il resto della run. Senza `ERGO_API_KEY` non cambia nulla.
