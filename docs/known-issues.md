# Known issues

Things we know are not right yet. None of them lets a wrong record into Haven without you
seeing it first, but you should know about them.

## Reading photos and scans

- **Dates are the weakest part.** A handwritten log with the year written once at the top,
  or a table whose dates sit in an unusual place, can come back with no date. Haven flags
  these ("No year on the page; check the date") and waits for you.
- **"Previous result" columns** are often skipped: the latest value is saved and the earlier
  one is not. Nothing wrong is saved, but add the earlier result by hand if you want it.
- **Extra ticks.** Haven flags some correct items out of caution, most often a correct date
  taken from a table header. In our last test 12 of 68 correct items asked for a tick.
- **Handwriting** is read by the main helper from the picture and is less reliable than
  print. Compare every line.
- **The table reader needs macOS 26 or later.** On older systems Haven reads pages the
  earlier way, which is more likely to mix up multi-date tables.
- **A pause is not a stop.** "Hold for five days, then restart" can be read as stopped.
  Haven flags every medicine it thinks was stopped or paused; check it.
- **Procedures and past operations** can be listed as conditions. Every condition read from
  a picture is flagged for you to confirm.

- **Needless flags on correct lines.** Units Haven does not recognise ("mg/dL (calc)",
  "% of total Hgb") and a few correct values can be flagged for a check.
- **A value can be stored with its unit inside it** ("9.1 x10^3/uL"), so it carries no
  in-range mark. Use Fix to separate them.
- **A child's page filed under an adult** is judged against the adult's range and flagged.
  File it under the child.

- **A name can be missed on a turned or unusual page.** Haven then asks who the page is for
  ("This page names someone born December 1, 1990") or, rarely, does not ask at all. Check
  the person at the top of the review before keeping anything.
- **"Same?" keeps the fuller record.** When you confirm two records are the same, the one
  with the more specific name and the earlier start date is kept, which may not be the one
  you typed.

## Answers

- **Speed.** On a 64 GB Mac your own records appear at once, the first words of the
  explanation after about 5 seconds, and a finished answer after about 25 seconds.
  The first answer after a pause takes longer while the helper starts.
- **A file attached in chat** is read carefully before the answer, which takes about a
  minute for a scan (the notice may say half a minute). You can send without waiting.
- **A page attached in chat that names someone else** is described as that person's page
  with no advice. If the name is printed surname first it may read oddly ("On Kearney's
  page").
- **An emergency answer** can show an empty "What your records show" heading under the
  card.
- **Small Macs** (under 24 GB) use a smaller helper that makes more mistakes with numbers
  and wording; the second look catches many but not all.
- **Sometimes too cautious about when to get care**, for example "today" for ordinary morning sickness in early pregnancy.
- **The second look can object to an older result** shown beside a page you attached, as if the two disagreed.

## Other

- **One Mac, one vault.** There is no sync between Macs. Use an encrypted backup to move.
- **Apple Health** comes in as an export file, not a live connection.
- **English only**, United States reference ranges and medicine labels.
- **The medicine "together" check** shows what FDA labels say about each other. It is not a
  complete interaction checker; a pharmacist is.
