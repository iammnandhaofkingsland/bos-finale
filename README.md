# BOS: Bharat VoiceOS

**A shop owner says one sentence. BOS keeps the books.**
Sales, credit (udhaar), stock, dues, UPI payments and the monthly GST return, by voice, in eight Indian languages
and the way people really mix them. Built for the Scaler × Wispr Flow *India Runs on Voice* hackathon
(theme: Livelihoods and small business).

```
"Ramesh ko 2 kilo cheeni 100 rupaye udhaar diya"
  → understands: sale · Sugar 2 kg · ₹100 · on credit · customer Ramesh Kumar
  → books it:    sale recorded, stock 24 → 22 kg, Ramesh's khata +₹100
  → answers, spoken in Hindi: "Ramesh Kumar को 2 किलो चीनी ₹100 उधार में दर्ज। अब कुल ₹3,700 बाकी है।"
```

## Start it (one command, no keys)

You need Docker Desktop (Windows or Mac) or Docker Engine with Compose (Linux).

```bash
git clone <this repository>
cd bos
docker compose up --build
```

Open **http://localhost:8080** and tap **Explore the demo**. The first start downloads and builds for a few
minutes; after that it starts in seconds. The app opens on port **8080** (`ports: "8080:8080"` in
`docker-compose.yml`). Postgres and Redis run inside Docker with no ports of their own, so nothing clashes with
databases already on your machine.

**No secret keys are needed.** Every feature works without them:

| Without a key | With a key (optional, in `.env`, see `.env.example`) |
|---|---|
| Understanding by the built-in rules engine for all eight scripts | `ANTHROPIC_API_KEY`: Claude for unusual sentences |
| Voice in: Wispr Flow, or the browser's own speech recognition (Chrome, Edge) | `SARVAM_API_KEY`: server speech for browsers without it |
| Replies spoken by the browser's voices | `GOOGLE_TTS_API_KEY` / `SARVAM_API_KEY`: voices for every language |
| Sign-in code shown on screen (no SMS) | `TWOFACTOR_API_KEY`: real SMS codes |
| GST filing in practice mode (code 575757, nothing reaches the portal) | `GST_PROVIDER=gsp` + GSP keys: real filing |

To stop: `Ctrl+C`, then `docker compose down` (add `-v` to wipe the demo data).

## Try these (type them, or press the microphone and say them)

| Say | BOS does |
|---|---|
| `sold 2 kg sugar for 100` | Sale, stock down, today's sales up by ₹100 |
| `Ramesh ko 2 kilo cheeni 100 rupaye udhaar diya` | Credit sale on Ramesh's khata |
| `bought 20 kg rice from Sharma Traders for 900` | Stock in, purchase, supplier dues |
| `Ramesh paid 500` | Payment against his dues |
| `sold 4 biscuits 10 rupees each and 2 tea 50` | Each item at its own price: ₹90 |
| `Ramesh returned 1 kg sugar 50` | Return: sales, stock and dues go back |
| `इस महीने GST कितना है?` | GST for the month, answered in Hindi |
| `undo` | Reverses the last entry |

On Home, **Demos for mentors** plays seven real events in the demo shop: GST filing, UPI payment from a bank SMS,
UPI payment from a merchant app (verified by the bank SMS), a customer clearing dues by UPI, several items with
prices, a return, and a question in your language.

## What is inside

| | |
|---|---|
| Voice in | Wispr Flow, the browser or phone recogniser, or Sarvam on the server |
| Understanding | Offline rules engine for English, हिन्दी, ಕನ್ನಡ, தமிழ், తెలుగు, മലയാളം, मराठी, বাংলা and code-mixing; Claude when a key is set |
| Agents (LangGraph) | Voice → Resolver → Guardrail → Ledger → Inventory → Collections → Analytics, plus Orders, Production, Logistics |
| Books | Sales, purchases, expenses, khata (credit) per customer and supplier, stock with movements, returns, undo, hash-chained audit log |
| UPI | Reads bank SMS and merchant-app (PhonePe, Paytm, GPay) alerts, matches them, counts each payment once |
| GST | GSTR-1, GSTR-3B and CMP-08 built from every sale each month; checks; owner approval; filing with the portal's OTP |
| Safety | Holds large or unclear entries for a yes, never asks for the GST password, never pays tax, demos never touch a real shop |
| Stack | FastAPI, LangGraph, PostgreSQL, Redis, vanilla JS web app, Flutter Android/iOS shell, Docker, Cloud Run |

## For developers

```bash
python bos.py setup      # local Python environment and database (no Docker)
python bos.py test       # 446 automatic tests
python bos.py run        # http://localhost:8080
```

`backend/` API, agents, understanding, GST, payments, web app · `mobile/` Flutter app · `infra/gcp/` Cloud Run scripts ·
`tools/` language strings and checks · `CHANGES.md` what changed and when.

Fonts: Hanken Grotesk and Anek, SIL Open Font License.
