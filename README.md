<h1 align="center">Haven</h1>

<p align="center"><strong>Care begins at home.</strong></p>

<p align="center">
A private health companion for your whole family, on your Mac.<br>
Keep everyone's records in one place, understand what they say,<br>
and walk into every appointment prepared.
</p>

<p align="center">Free · Open source · Nothing leaves your computer</p>

<p align="center">
<a href="#install">Install</a> ·
<a href="#a-tour">Tour</a> ·
<a href="#bringing-your-records-in">Your records</a> ·
<a href="#privacy">Privacy</a> ·
<a href="#how-it-tries-to-be-safe">Safety</a> ·
<a href="docs/known-issues.md">Known issues</a>
</p>

![Today, for the Rivera family](docs/readme/01-today.png)

> **Haven is not a doctor and does not give medical advice.** It offers possibilities, not
> diagnoses, and it can be wrong. In an emergency call 911. Please read
> [DISCLAIMER.md](DISCLAIMER.md) before you use it.

The family in these pictures, the Riveras, is fictional. Their scans are real
public-domain images of other people ([sources](server/haven/db/demo_assets/README.md)).

## Why I built this

I wanted one calm place for my family's health records that explained them in plain words
and helped me walk into an appointment with the right questions, without handing our
medical history to a company. I could not find one, so I built it.

Haven runs entirely on a Mac: the records, the reading and the answers. I am sharing it
free and open source because every family has this problem, and because software that
holds your health records should be something you can inspect.

It is not finished, and it is not a doctor. The [known issues](docs/known-issues.md) and
the [test results](docs/safety.md), including the bad ones, are written down. If it helps
you, or if it gets something wrong, [tell me](https://github.com/OjasMor/haven-health/issues).

## Contents

- [Why I built this](#why-i-built-this)
- [Install](#install)
- [A tour](#a-tour)
- [Bringing your records in](#bringing-your-records-in)
- [Privacy](#privacy)
- [How it tries to be safe](#how-it-tries-to-be-safe)
- [What runs on your Mac](#what-runs-on-your-mac)
- [Building from source](#building-from-source)
- [Known issues](#known-issues)
- [Not yet](#not-yet)

## Install

On an Apple-silicon Mac running macOS 14 or later, paste this into Terminal:

```sh
curl -fsSL https://raw.githubusercontent.com/OjasMor/haven-health/main/install.sh | bash
```

That is the whole setup. It needs nothing preinstalled and never asks for your password.
Haven lands in your Applications folder; everything else lives in
`~/Library/Application Support/Haven`.

The installer lists what it will download, and how big it is, before it starts. It picks
the right size for your Mac:

| Your Mac's memory | Download | Good to know |
|---|---|---|
| Under 24 GB | about 7 GB | Works, with shorter and simpler answers |
| 24 to 47 GB | about 18 GB | |
| 48 to 95 GB | about 28 GB | The best balance we measured on a 64 GB Mac |
| 96 GB or more | about 52 GB | Not yet measured by us |

After that, Haven never downloads anything by itself. Optional extras are offered with
their size, and nothing starts until you click.

Add `--small` (`… | bash -s -- --small`) for the smallest download on any Mac. To remove
Haven and, if you choose, every record it holds, run `uninstall.sh`.

## A tour

### One place for the whole family

A profile for each person you care for: yourself, a partner, children, parents. Each
shows what matters now, and each can have its own passcode.

| | |
|---|---|
| ![The family](docs/readme/02-family.png) | ![A child's page: allergy, asthma, growth and vaccines](docs/readme/10-child-vaccines.png) |

### Ask, and see where the answer came from

Ask about a symptom, a result or a medicine, for anyone in the family. Your own records
appear at once, each fact linked to the record it came from. Then Haven sets out what it
could mean: possibilities, not a diagnosis, with what points toward and away from each,
when to get care, and questions to take to the doctor.

![An answer with its care level](docs/readme/20-ask-answer.png)

| | |
|---|---|
| ![Possibilities and questions for the doctor](docs/readme/21-ask-possibilities.png) | ![Asking about a photo of a report](docs/readme/23-ask-attached-photo.png) |

If a message sounds like an emergency, the answer waits. Haven shows what to do and the
number to call before anything else, even for a profile that is locked.

![An emergency](docs/readme/22-emergency.png)

### Understand your results

Every result in plain words, with the usual range for that person's age and how the number
has moved over the years. Haven sorts results into "to discuss with your doctor" and "in
the usual range", so you know where to look.

![A result over time](docs/readme/04-result-over-time.png)

| | |
|---|---|
| ![Results to discuss](docs/readme/05-health-results.png) | ![In plain words](docs/readme/24-plain-words.png) |

Daily measurements from Apple Health sit alongside: blood pressure, resting heart rate,
sleep, steps and weight.

![Daily measurements](docs/readme/03-health-trends.png)

### Scans and documents

X-rays, CT, MRI and ultrasound open in a viewer with zoom, brightness and contrast. Reports
and letters are kept with the results that were read from them.

| | |
|---|---|
| ![A head CT](docs/readme/07-scan-viewer.png) | ![An X-ray](docs/readme/08-xray.png) |

![A lab report and the results read from it](docs/readme/09-document-results.png)

### Medicines

What each person takes and what it is for, with the FDA label a click away. For medicines
taken together, Haven shows what their labels say about each other, with the passage and a
link to the full label. It never tells you to start, stop or change a medicine.

| | |
|---|---|
| ![Medicines and what the labels say about taking them together](docs/readme/11-medicines.png) | ![A medicine label](docs/readme/12-medicine-label.png) |

### Prepare for a visit

Write down your questions as they occur to you. Before the appointment, Haven puts
together one page a busy doctor can read in a minute: why you are there, what has changed,
the results that matter, current medicines and allergies, and your questions. Print it or
save it as a PDF, then add what the doctor said afterwards.

| | |
|---|---|
| ![Visits](docs/readme/13-visits.png) | ![A visit brief, as it will print](docs/readme/27-visit-brief.png) |

### Everything in one timeline

![Records](docs/readme/06-records.png)

### Light and dark

| | |
|---|---|
| ![Today, dark](docs/readme/01-today-dark.png) | ![A result over time, dark](docs/readme/04-result-over-time-dark.png) |

## Bringing your records in

Drop a file or a whole folder on the window. Haven works out what each file is and who it
is for, and asks when it is not sure.

![Add a record](docs/readme/15-add-record.png)

| | |
|---|---|
| ![A portal download comes in as one row](docs/readme/29-one-download-one-row.png) | ![Step-by-step directions for each source](docs/readme/31-guide-panel.png) |

| From | What to export |
|---|---|
| Apple Health on iPhone | The export from the Health app, including connected hospital records |
| Epic MyChart, Kaiser Permanente | The health summary download, as the `.zip` it arrives in |
| Oracle Health (Cerner), athenahealth, eClinicalWorks, FollowMyHealth, NextGen, MEDITECH | The record download from the portal |
| VA.gov | The Continuity of Care Document and the Blue Button report |
| Quest Diagnostics, Labcorp | Result PDFs |
| Imaging CDs and downloads | X-ray, CT, MRI and ultrasound files, with the report if there is one |
| Paper | A photo or a scanned PDF |
| Anything else | Add one thing by hand: a medicine, a measurement, a condition, an allergy, a vaccine or a note |

Haven has step-by-step directions for each of these, checked against each company's own
help pages; they are also in [docs/importing.md](docs/importing.md). What each portal
actually hands you, and how we know, is in [docs/sources.md](docs/sources.md).

**One download, one row.** A portal download is often dozens of overlapping documents in
one zip. Haven reads them as one record, keeps each fact once, and tells you what it
added. Drop the zip as it is, the folder Safari unzipped it into, or the files inside:
the result is the same. Programs, viewers and wrapper files on a disc or in a download
are skipped, and anything Haven cannot read is kept and labelled, not thrown away.

**Mentions in notes are suggestions.** If a clinician's note mentions something that is
not on your list, Haven asks a plain question with the sentence it came from. Nothing is
added unless you say so, and you can skip them all.

![Things mentioned in your notes, as plain questions](docs/readme/30-mentioned-in-notes.png)

**Photos and scans wait for you.** Haven shows the picture beside what it read, with the
words each line came from. Nothing is added until you have compared it and kept it, and
anything Haven is unsure of needs its own tick. If a page disagrees with something already
in your records, Haven asks before changing it.

| | |
|---|---|
| ![Checking what Haven read from a photo](docs/readme/25-photo-review.png) | ![A proposed update to an existing record](docs/readme/26-update-proposal.png) |

## Privacy

- **Your records stay on your Mac.** No account, no cloud, no analytics, no telemetry.
  Haven uses the network only for downloads you start, and to open a source link when you
  click one.
- **Encrypted on disk.** The key is kept in your Mac's Keychain. What that does and does
  not protect against is in [docs/security.md](docs/security.md).
- **Yours to take with you.** Make an encrypted backup file whenever you like, restore it
  on another Mac, or delete everything in one step.
- **Private within the family.** A profile with a passcode stays closed to everyone else
  who uses the Mac.
- **Free, for good.** MIT licence. No paid tier.

| | |
|---|---|
| ![Privacy settings](docs/readme/17-privacy.png) | ![A locked profile](docs/readme/19-locked-profile.png) |

## How it tries to be safe

A warning label is not a safety mechanism, so Haven has real ones, and we measured them.
The full write-up, including what failed, is in [docs/safety.md](docs/safety.md) and
[docs/brain-eval.md](docs/brain-eval.md).

| Safeguard | What it does | How it measured |
|---|---|---|
| Emergencies first | Every message is checked before anything else, by fixed rules and then by a second check | On 152 messages held back from development, the two together caught every emergency; the rules alone caught two in three |
| Numbers from code | Ranges, flags, trends, kidney function and BMI are worked out by ordinary code from published sources, with children judged against children's ranges | Sources are listed in [docs/sources.md](docs/sources.md) |
| A second look | Every answer is re-read before you rely on it; an objection must quote the sentence it objects to | Flagged all 17 planted bad answers and none of 49 good ones |
| Photos wait for you | Nothing read from a picture is added until you have compared and kept it | In four tests on documents written to be hard, nothing wrong reached the records without review. Reading itself ranged from 22 of 40 on the worst set to 68 of 77 on the latest, and 18 of 18 on its ordinary documents |
| No medicine instructions | Haven will not tell you to start, stop or change a medicine, or give a dose | 42 of 42 test questions |

Haven still makes mistakes, and some of these numbers come from tests we also used to fix
things, which flatters them. Where a test was blind, the write-up says so.

## What runs on your Mac

You never need to think about this, but it is all in the open:

| Part | What it is | Terms |
|---|---|---|
| Main helper | Google MedGemma 2, run by [llama.cpp](https://github.com/ggml-org/llama.cpp) | Google Health AI Developer Foundations terms |
| Condition and medicine tagger, privacy filter | [OpenMed](https://huggingface.co/OpenMed) | Apache-2.0 |
| Medicine reference | FDA drug labels via openFDA | Public domain |
| Health topics | MedlinePlus, U.S. National Library of Medicine | Public domain |

Haven's own code is MIT. The helpers are not part of this repository; the installer
downloads each one from its publisher under that publisher's terms, which you accept by
installing. MedGemma's terms are Google's own and are not an open-source licence. Which
models we tried, which we left out and why is in
[docs/specialists.md](docs/specialists.md).

This product uses publicly available data from the U.S. National Library of Medicine;
NLM is not responsible for the product and does not endorse it.

## Building from source

```sh
git clone https://github.com/OjasMor/haven-health && cd haven-health
HAVEN_SRC="$PWD" bash install.sh             # install from this copy
cd server && uv run --all-extras pytest -q   # server tests
cd web && pnpm install && pnpm dev           # interface, with sample data
```

To explore without your own records, `haven demo-seed` fills a vault with the Rivera
family. How the pieces fit is in [docs/architecture.md](docs/architecture.md).
Tests and screenshots use made-up records only.

## Known issues

What we know is not right yet is written down in [docs/known-issues.md](docs/known-issues.md).

## Feedback and contributing

Haven is early. The most useful thing you can send is a description of a file it read
badly or a screen that confused you: open an
[issue](https://github.com/OjasMor/haven-health/issues), and please never attach real
medical records. Pull requests are welcome; [docs/architecture.md](docs/architecture.md) explains how
the pieces fit. To report a security problem privately, see
[SECURITY.md](SECURITY.md).

## Not yet

Windows and Linux, iPhone, live sync with Apple Health (today it is an export file),
direct hospital connections, and languages other than English.

## Licence

[MIT](LICENSE). See [DISCLAIMER.md](DISCLAIMER.md).
