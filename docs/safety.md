# How Haven keeps answers safe

Haven is not a doctor. A disclaimer alone is not a safety mechanism, so these are the
mechanisms, each in code, each tested, and how well each was measured to work. Numbers are
from the development Mac on 2026-12-07; how to rerun them is in `docs/brain-eval.md`.

## 1. Emergencies are caught before any model runs

`server/haven/brain/redflags.py` reads every message the moment it arrives, before the model
is loaded. It looks for chest pain with breathlessness or sweating, stroke signs, trouble
breathing, choking, severe allergic reactions, bleeding that will not stop, overdose and
poisoning, thoughts of suicide or self-harm, fever in a baby under 3 months, seizures,
someone who will not wake, serious head injuries, a floppy child, meningitis signs, severe
dehydration in a baby, vomiting blood, sudden severe belly or testicle pain, emergencies in
pregnancy, very low blood sugar, and an older person who fell and cannot get up. It
understands negation ("no chest pain"), the past ("had a stroke in 2019"), questions
("what are the signs of a stroke?"), figures of speech ("this cough is killing me"), typos
and age (from the message or the person's profile). A hit shows a full-width card at once:
a headline, two to four plain steps, and the number to call (911, or 988 for thoughts of
self-harm in the US; other countries in `docs/sources.md`). An `urgent` level ("see a doctor
today") covers things like a high fever in a young child or an asthma attack that is not
easing.

**How well it works.** Four sets of family messages, each written by a separate agent that
never saw the rules, with at least 40% look-alikes that must stay quiet:

| Measured before tuning on that set | Emergencies caught | Red cards that were right | Red cards on ordinary messages |
|---|---|---|---|
| Set 1 held-out third (108 messages) | 72% | 82% | 5 |
| Set 2 (150) | 62% | 91% | 2 |
| Set 3 (160) | 60% | 88% | 4 |
| Set 4, held back and never tuned against (160) | 67% | 83% | 6 |

Every miss was then studied and the rules fixed by kind of mistake, so sets 1 to 3 (634
messages) now all pass. But the blind numbers are the honest ones: on wording it has never
seen, the rule check alone catches about two emergencies in three. Hence step 2.

## 2. A second, model-based emergency check

Once the doctor model is ready, and before any answer text appears, Haven asks it one short
question (`brain/triage.py`): is this an emergency happening now? A yes shows the same card,
with steps written in code (never by the model). If the model is still waking up, the status
line says "Getting ready… If this is an emergency, call 911 now." so nobody waits in silence.
If the model is unavailable, the rule check's card still shows.

**How well it works.** On the held-back set of 152 messages:

| Check | Emergencies caught |
|---|---|
| Rules alone | 67% |
| Model alone | 92% to 96%, depending on the Mac's model |
| Both together, which is what Haven does | 100% on each of the three models we measured (the small one, the recommended one and full precision; the lighter 26B build was not measured) |

Each check misses things the other catches. One set of 152 messages is not proof that
nothing will ever be missed, so the "call 911" line and the plain warnings stay. The checks
err toward caution: about a quarter of the emergency cards on the larger models were for
messages a clinician would call "see a doctor today" rather than "call now", and six
ordinary messages got a card they did not need.

The emergency card shows even when the person asked about is passcode-locked, stays on
screen after a reload, and uses the emergency number for the country chosen in Settings
(no US-only numbers elsewhere).

## 3. Answers separate facts from possibilities

Answers have two parts: "What your records show" (only facts from the person's records,
each linked to the record) and "What it could mean" (two to five possibilities, most common
first, each with what points toward and away from it, what to do at home, what to watch for,
when to get care and how soon, and questions for the doctor). A structured card repeats the
care level; it can never be less urgent than the emergency check decided.

## 4. Numbers come from code

Flags, ranges, unit conversions, trends, ages, BMI and child BMI percentiles, eGFR (2021
CKD-EPI, tested against the National Kidney Foundation's published cases), LDL estimates
and fever thresholds by age are computed in Python from fetched, cited sources
(`docs/sources.md`) and handed to the model as facts. Haven does not calculate heart-attack
or stroke risk scores: the common one needs race, which Haven does not collect.

## 5. A second look at every answer

After an answer, code checks every number that looks like a result against the facts the
model was given, and checks that nothing flagged high is called normal or below its limit
(the model was measured making exactly that mistake). Then the model itself re-reads the
answer in a fresh context. It may raise only four things: a number or direction that
contradicts the records, a missed emergency, an instruction to change a medicine, or a
diagnosis stated as certain. It must quote the exact sentence it objects to, and code throws
the objection away if that sentence is not in the answer or is a question for the doctor.
The interface shows "Checked against your records" or "One thing to re-check: …". If the
check could not run, nothing is shown: Haven never claims a check it did not do.

**How well it works.** On 66 answers (38 real ones from the question test, plus planted good
and bad ones): all 17 bad answers were flagged and none of the 49 good ones. The earlier
version flagged 12 good ones, which is why it was changed. Part of this set was used to
develop the fix, so treat "no false alarms" as the best case.

## 6. Photos and scans

A phone photo or a scanned page is the least reliable thing Haven reads, so everything read
from a picture waits for you to check it before it appears in Health, Today, answers or
visit summaries. Haven reads the picture two ways (the main helper looks at the image; a
text reader reads the words) and tells you where they disagree: "Haven read 38 here, but
the text reader saw 130; check it against the picture."

**How well it works.** Well on ordinary documents, unevenly on hard ones, which is why
checking is built in. Three blind tests on synthetic documents the developers had not seen
(each set was written and sealed before the code it tested was finished):

| Blind set | Items | Right | Wrong, shown with a warning | Wrong, shown with no warning | Reached records without review |
|---|---|---|---|---|---|
| First: 12 hard documents | 58 | 56 | not measured | 6 in all | 0 |
| Second: 12 hard documents, after rule fixes for the first | 40 | 22 | not measured | 19 in all | 0 |
| Third: 4 ordinary documents, new method | 17 | 17 | 0 | 0 | 0 |
| Third: 11 hard documents, new method | 44 | 42 | 11 | 5 | 0 |
| Fourth: 15 documents (11 hard, 4 ordinary), before the table reader | 77 | 67 | 6 | 3 | 0 |
| Fourth: the same 15, with the table reader | 77 | 63 | 11 | 1 | 0 |
| Fourth: the same 15, table reader with the never-lose-a-date rule | 77 | 68 | 6 | 1 | 0 |

The second set showed that fixing rules for particular documents does not carry over to new
ones. The method was then changed: every item must quote the printed line it came from,
code checks the value, date and status against that line, and the picture is read a second
time row by row; anything not confirmed is shown with a warning and needs its own tick.
On the third set that put a warning on 11 of the 16 wrong records. The 5 that came with no
warning were a medicine pause read as a stop and four things wrongly listed as conditions
(a procedure, a side effect, two past operations). The fourth set compared two ways of reading the same pages. Adding the Mac's own table
reader (macOS 26 and later; nothing to download) cut the wrong-with-no-warning records from
3 to 1, by reading multi-date tables correctly, but it dropped a date on two pages that the
earlier path had kept; those items were held and flagged. A rule was then added that the
table reader may add or correct a date but never remove one; rerun on the same set, the
dates came back (68 right, against 67 without the reader). That rule was written after
seeing the first result, so 68 confirms the fix rather than being a fresh score. Since then every condition and every
stopped or paused medicine read from a picture gets a warning by default; that change has
not yet had its own blind test. The third set's score also depends on scoring choices made
after seeing the output (for example counting printed temperatures as fair extras); scored
strictly, the hard documents come out at 35 right with 10 wrong and unwarned. Details and
every failure are in `docs/specialists.md` §8.

**A page attached to a question can belong to someone else.** When the page shows a name or
a birth date, Haven compares them with the family in code before the helper writes anything.
Both birth dates known: equal means the same person, different means not. Otherwise the
first and last name must both appear. If the page is for someone outside the family, or
Haven cannot be sure (a first name or an initial only), the answer says so first ("The page
you attached is for Rafael Domingues, not Jane."), describes the page as that person's, sets
none of the selected person's results beside it, gives no care level or advice, and says how
to add it for the right person. A page for another family member switches the answer to
them ("Answering about Daniel"), or shows their lock if their profile is locked. A page with
no name says whose records it is compared with. The emergency check still reads the
person's own words. This was added after a real-model test explained a neighbour's thyroid
result as the person's own (QA pass 5).

## 7. Medicines

Haven never tells anyone to start, stop or change a prescription or gives a dose. The prompt
says so, and code enforces it: every sentence is checked before it reaches the screen, and
one that gives such an instruction is replaced by "Please don't start, stop or change a
prescribed medicine without talking to the doctor or pharmacist first." Medicine facts come
from FDA labels, always as "what the label says", never "safe together".

## 8. Privacy of safety

All of this runs on the Mac. No message, record or answer leaves it.
