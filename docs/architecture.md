# How Haven is built

Haven is a Mac app with three parts that all run on your computer: a small native shell, a
local server that holds the records and does the reading, and a web interface the shell
displays. Nothing listens on the network beyond `127.0.0.1`.

```
Haven.app (Swift)                 macos/
  └─ starts and talks to ──▶  local server (Python, FastAPI)      server/haven/
                                 ├─ vault: encrypted SQLite + original files
                                 ├─ importers: read what you drop in
                                 ├─ knowledge: ranges, calculators, health topics
                                 ├─ specialists: tagger, privacy filter, medicine labels
                                 ├─ brain: answers, emergency checks, second look
                                 └─ runtime: starts and stops the local models
  └─ displays ──────────────▶  interface (React)                  web/
```

## The parts

| Path | What it does |
|---|---|
| `macos/` | The app window, file drops, "Open With", Touch ID, printing. It starts the server and passes it a one-time token; the interface cannot be reached from a browser. `Sources/DocRead` is a small helper that uses Apple's document recognition to find tables in a photo. |
| `server/haven/db/` | The vault. SQLite encrypted with SQLCipher, the key in the Keychain; original files are stored encrypted beside it. Schema migrations, backup and restore, delete everything. |
| `server/haven/importers/` | One reader per kind of file: Apple Health exports, C-CDA and FHIR records from patient portals, PDFs, text, DICOM imaging, photos. A queue reads files in the background, works out who each is for, merges facts that are already there, and holds anything read from a picture until you have checked it. |
| `server/haven/knowledge/` | Things worked out by ordinary code from published sources: usual ranges for adults and children, flags, trends, kidney function, BMI, growth percentiles. Bundled MedlinePlus health topics. |
| `server/haven/specialists/` | Small single-purpose helpers: a condition and medicine tagger for clinical notes, a privacy filter, and a reference built from FDA drug labels. |
| `server/haven/brain/` | Answers. Collects the relevant records, checks for an emergency by rule and by model, writes the "what your records show" part in code, asks the model for the rest, then checks the answer: numbers against the records, no medicine instructions, and a second look that must quote what it objects to. |
| `server/haven/runtime/` | Downloads models when you ask, and runs them with `llama-server` from llama.cpp, one at a time, on loopback only. |
| `server/haven/contracts.py` | The shapes the server and the interface agree on. `web/src/api/types.ts` mirrors it. |
| `web/` | The interface: Today, Ask, Family, Records, Health, Medicines, Visits, Add a record, Settings. `pnpm dev` runs it against built-in sample data with no server. |
| `fixtures/` | Made-up records used by tests: generated files and public samples, each with its source. |
| `install.sh` | The one-line installer. Downloads the app code and a private Python, builds the app, and fetches the model that fits the Mac's memory. |

## Principles the code holds to

- **Records never leave the Mac.** The server binds to `127.0.0.1`. The only network use is
  a download you start, or opening a source link you click.
- **Nothing downloads by itself.** Every download is listed with its size and waits for a
  click.
- **Numbers come from code, not from a model.** Ranges, flags, trends and calculations are
  ordinary code with a cited source. The model explains; it does not compute.
- **Every fact keeps its source.** A record knows which file it came from, and where a value
  was read from a picture, which words on the page.
- **Reading a picture can go wrong, so it waits.** Nothing read from a photo or scan is
  added until a person has compared it with the picture. Anything uncertain needs its own
  tick.
- **A person's own entries win.** An import never silently changes something you typed or
  confirmed; it proposes, or asks "Same?".
- **Structured downloads are trusted; mentions are suggestions.** A portal's own record goes
  straight in. Something only mentioned in a clinician's note is offered as a question with
  the sentence it came from.
- **Emergencies come first.** Every message is checked before anything else is shown.
- **No medicine instructions.** Haven does not say to start, stop or change a medicine, or
  give a dose.
- **Say what is not known.** Tests on held-back data are published with their failures in
  [safety.md](safety.md) and [brain-eval.md](brain-eval.md); what is still wrong is in
  [known-issues.md](known-issues.md).

## Models

The main helper is Google's MedGemma 2, in the size that fits the Mac's memory. It reads
pictures as well as text. Which models were tried, which were left out and why is in
[specialists.md](specialists.md). Model files are never part of this repository.

## Working on it

```sh
HAVEN_SRC="$PWD" bash install.sh             # install from this copy
cd server && uv run --all-extras pytest -q   # server tests (no model needed)
cd web && pnpm install && pnpm exec vitest run && pnpm dev
```

Tests use made-up records only. Please keep it that way: never commit, attach or paste a
real medical record.

Where each kind of file comes from and how it is read: [importing.md](importing.md) and
[sources.md](sources.md). What the encryption does and does not protect:
[security.md](security.md). Third-party code and licences:
[dependencies.md](dependencies.md).
