# How Haven keeps your family's records private

Haven keeps everything on your Mac. This page explains what is protected, how, and where
the protection stops. It describes Haven version 0.1. Design decisions D44 to D54 in
`docs/architecture.md` have the technical detail.

## Where your records live

Everything is in one folder: `~/Library/Application Support/Haven/`.

| In the folder | What it is | Encrypted by Haven |
|---|---|---|
| `haven.db` | Every record, family member, conversation, visit and setting | Yes |
| `files/` | The original documents and photos you added | Yes |
| `previews/` | The pictures Haven makes so you can view documents | Yes |
| `run/` | Short-lived working files while Haven is open (see below) | No |
| `models/` | The downloaded AI models (no family data) | No |
| `logs/` | Diagnostic messages from the app | No |
| `app/`, `venv/`, `bin/`, `runtime/`, `tools/`, `cache/` | Haven itself | No (no family data) |

The folder can only be opened by your macOS user (permissions `0700`; files inside are
`0600`). It is marked so Spotlight does not index it. It is outside iCloud Drive, so it is
not uploaded anywhere.

## What is encrypted, and how

- **The database** uses SQLCipher 4: AES-256 encryption of every page, with a check that
  detects tampering. Without the key, `haven.db` looks like random bytes.
- **Documents and previews** are each encrypted with AES-256-GCM in 64 KB pieces, using a
  key derived from the vault key (HKDF-SHA256). The pieces are numbered and the last one is
  marked, so a file that was cut short or changed fails to open instead of showing wrong
  content. Stored file names are a keyed hash, so the folder does not reveal which documents
  you have.
- **The key** is 256 random bits, made on this Mac the first time Haven starts. It is
  never derived from a password and never leaves the Mac, except inside your Keychain.

Settings shows whether the vault is encrypted and whether FileVault is on. We recommend
turning FileVault on as well (System Settings → Privacy & Security → FileVault). It
protects the whole disk, including the parts Haven does not encrypt.

If the Keychain cannot be used the first time Haven starts, the vault starts unencrypted.
Settings says so. Haven encrypts it automatically the next time it starts with the
Keychain available.

## Where the key lives

The key is stored in your **login Keychain** as a password item named "Haven vault key".
Haven stores and reads it with Apple's `security` tool. The key is passed to that tool
privately, so it never appears in the list of running programs.

What this means:

- Anyone who can use your macOS account while you are logged in can ask the Keychain for
  the key. macOS may ask them to approve that.
- Your login Keychain is protected by your Mac password. Someone who has your Mac password
  can unlock it.
- If the Keychain item is deleted, the vault cannot be opened again. Keep a backup (below).
  Haven will say plainly that the key is missing and offer to restore or start again.

Developer copies of Haven that use a different folder keep the key in a `vault.key` file
next to the database instead. That is fine for testing. It is not a secret from anyone who
has the whole folder.

## While Haven is open

Some work needs a plain copy for a moment:

- When part of Haven (for example, reading a photo for an answer) needs a document as a
  file, Haven decrypts a copy into `run/plain/`. The copy is readable only by your user.
  It is deleted when Haven quits, and again the next time Haven starts in case Haven was
  forced to stop.
- While a backup is being made or restored, a working copy sits in `run/` and is deleted
  as soon as the backup is sent or restored.
- Documents you open in Haven are decrypted in memory and sent straight to the window.

Haven's own server only listens on this Mac (`127.0.0.1`), on a different port each time.
Every request needs a secret token made when Haven starts, so other devices on your
network and web pages in your browser cannot read your records. The AI models run the same
way, on this Mac only, each with its own secret. Haven sends no analytics. The only network
use is downloading models when you ask, and checking for updates when you ask.

## Profile passcodes

You can give any family member's profile a passcode. It is a **soft lock** for keeping
casual eyes out, for example so a teenager's records are not on show to the whole
household.

What it does:

- While a profile is locked, Haven will not show that person's records, documents,
  results, conversations or visits, and leaves them out of answers about the whole family.
  Their name and picture still appear in the family list. Documents being added for them
  are not listed while their profile is locked.
- An emergency warning is never held back by a lock. If you describe an emergency about a
  locked person, Haven still shows what to do and who to call, without opening their
  records.
- Unlocking lasts until Haven quits.
- After five wrong tries in a row, Haven makes you wait 30 seconds (the screen counts down).
- The passcode itself is never stored, only a slow one-way hash of it (scrypt).
- If a passcode is forgotten, it can be removed after confirming it is you with Touch ID
  or your Mac password.

What it does **not** do:

- It is **not separate encryption**. The locked person's records are encrypted with the
  same vault key as everyone else's.
- Anyone who can use your macOS account can remove a passcode with Touch ID or the Mac
  password.
- Someone with technical skill and access to your account could read the vault directly
  with the key from the Keychain. If a family member must be kept out completely, give
  them their own macOS user account.

## Backups

A backup, made from Settings, is one file, for example `Haven-backup-2026-12-07.havenbackup`.

- **It contains everything:** every record, document and preview, family members,
  conversations, visits, settings, your agreement to the terms, and the passcode hashes.
  It does **not** contain the AI models or the vault key.
- **It is protected by a passphrase you choose** (at least 8 characters). The passphrase
  is turned into a key with scrypt, and the backup is encrypted with AES-256-GCM. Haven
  does not store the passphrase anywhere.
- **It does not depend on this Mac.** Any Mac with Haven and the passphrase can restore it.
  This is what makes it a real backup if your Mac is lost.
- **If you forget the passphrase, nobody can open the backup**, including us.
- Without the passphrase, the file shows only that it is a Haven backup, the date in its
  name, and roughly how much is in it (from its size).

Restoring a backup replaces everything currently in Haven with the backup's contents.

**Health record exports are not encrypted.** Exporting one person's records for another
doctor or app (a FHIR file) writes them as plain JSON. Treat it like a printed copy of their records.
The same goes for visit briefs you print or save as PDF.

## Delete everything

"Delete everything" in Settings removes:

- the database, the original documents and the previews
- Haven's working files (`run/plain`, `run/transfer`, `run/imports`)
- the vault key from the Keychain (a new key is made for the fresh, empty Haven that is left)
- the downloaded AI models, if you choose that option

It leaves Haven itself installed. Because the old key is destroyed, anything left behind
on the disk from an encrypted vault cannot be read.

It does **not** remove copies Haven does not control:

- the files you originally dragged in (your Downloads folder, AirDrop, the iPhone export)
- backups and exports you made
- Time Machine copies of the Haven folder. These hold the encrypted vault. Older Time
  Machine copies of your login Keychain may still hold the old key, and are protected by
  your Mac password at the time.

## Threat model, in plain words

**Haven protects your records against:**

- Someone who gets a copy of the Haven folder without your Keychain. Examples: a stray
  copy on a USB drive, a disk image, a folder synced by another app by mistake, or a lost
  Time Machine drive whose Keychain they cannot unlock.
- Other people and devices on your network, and websites open in your browser. Haven only
  listens on this Mac and every request needs a secret made when Haven starts.
- Other user accounts on the same Mac. The folder is readable only by your user, and the
  database is encrypted on top of that.
- Family members casually browsing a profile with a passcode.
- Changes to stored records and documents. Tampering is detected when they are opened.
- Haven itself sending your data anywhere. There is no account, no cloud and no analytics.

**Haven does not protect against:**

- **Malware, or anyone, running as your macOS user while you are logged in.** Such a
  program can ask the Keychain for the key, read the short-lived copies in `run/plain/`
  while Haven is open, read Haven's memory, or take screenshots. Keep macOS up to date and
  only install software you trust.
- **Someone who knows your Mac password**, or who uses your Mac while it is unlocked.
- **A stolen Mac whose thief knows your Mac password.** Without FileVault, a thief also
  gets the parts Haven does not encrypt (models, logs, and any working copies left in
  `run/` if Haven was forced to stop). Turn on FileVault.
- **An administrator of this Mac.** An admin account can read any user's files and, with
  your password, your Keychain.
- **Copies you make yourself:** FHIR exports, printed or saved visit briefs, screenshots,
  and the original files you added.
- **Anyone who learns your backup passphrase** and has the backup file.
- **Mistakes in what the AI says.** Haven shows the records each answer was based on, so
  you can check, but it can be wrong. See the disclaimer.

## Reporting a problem

If you find a way to read Haven records that this page says should not be possible,
please report it privately before sharing it publicly: on the project's GitHub page, open
Security → Report a vulnerability. That reaches the maintainers without making it public.
