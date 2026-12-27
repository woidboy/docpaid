# Docpaid

Keep track of medical bills for the whole family and of what Beihilfe and
private health insurance (PKV) have reimbursed. Written with GTK 4 and
libadwaita for GNOME, for desktops and Linux phones.

The app is made for German civil servants (Beamte) and their families, whose
medical costs are split between the Beihilfe and a private health insurance,
so the user interface is in German.

![Bill with reimbursements and Selbstbehalt](data/screenshots/rechnung.png)

## Features

- Several persons, each with their own Beihilfe and PKV shares
- Bills with doctor, category, bill date, due date and payment date
- Submissions and reimbursements per insurer; the amounts to expect are
  calculated from the person's shares
- Amounts the PKV counts against the yearly deductible (Selbstbehalt) instead
  of paying them out. A bill counts as settled when everything paid out plus
  everything counted against the Selbstbehalt covers it, so it also works when
  the Beihilfe pays less and the PKV covers the rest
- Selbstbehalt overview per person and calendar year: how much has been used
  and how much is left
- Close a bill by hand when part of it will not be reimbursed at all; the
  rest is recorded as paid by yourself instead of staying open
- Status per bill: offen, eingereicht, bezahlt, erstattet, abgeschlossen,
  überfällig
- Overview with totals: reimbursed, counted against the Selbstbehalt, not
  reimbursed and still open, plus overdue bills
- All data is stored locally in an SQLite database; export and import it for
  backups or to move it to another device

## How to use it

The names in quotes are the labels in the (German) user interface.

1. **Add the persons** under "Personen": name, the Beihilfe and PKV shares
   (e.g. 50 % / 50 %, or 80 % / 20 % for children) and the yearly
   Selbstbehalt from the PKV contract.
2. **Add a bill** under "Rechnungen" with doctor, amount, bill date and,
   if known, due date and payment date.
3. **Record every submission** on the bill's page with "Erstattung
   hinzufügen": who you sent it to (Beihilfe or PKV), when, and later when
   and how much was paid. The dialog shows the amount to expect from the
   person's share. Add one entry per submission, so later steps are
   separate entries:
   - The Beihilfe pays less than its share: send the Beihilfebescheid to the
     PKV and record that as another PKV entry.
   - The PKV does not pay out but counts an amount against the Selbstbehalt:
     enter it in "Auf Selbstbehalt angerechnet" (only shown for the PKV) and
     leave the paid amount empty.
   - A later back payment, e.g. after an objection, is just another entry.
4. **Close a bill by hand** if the rest will not be paid by anyone: on the
   bill's page, "Erstattung abschließen" records the rest as "Selbst
   getragen". "Wieder öffnen" undoes it.

The status of a bill follows from its payment date and entries. A bill is
*covered* when reimbursements plus amounts counted against the Selbstbehalt
reach the bill amount; one cent of rounding difference per insurer is
accepted.

| Situation | Status |
| --- | --- |
| Closed by hand | Abgeschlossen |
| Covered and the bill is paid | Abgeschlossen |
| Covered, the bill is not paid yet | Erstattet |
| Not covered, the bill is paid | Bezahlt |
| Submitted to both Beihilfe and PKV | Eingereicht |
| Otherwise | Offen |

Bills past their due date that are not paid are marked as overdue.

Example: a bill of 200 € for a person with 50 % / 50 %. The Beihilfe pays
80 €, the PKV pays its 100 €, then counts the remaining 20 € against the
Selbstbehalt after receiving the Beihilfebescheid. The bill is covered
(80 + 100 + 20 = 200 €) and the person's Selbstbehalt for that year grows
by 20 €.

## Build and run with Flatpak

```sh
flatpak install flathub org.gnome.Sdk//51 org.gnome.Platform//51
flatpak-builder --user --install --force-clean _build build-aux/flatpak/io.github.woidboy.Docpaid.yml
flatpak run io.github.woidboy.Docpaid
```

To build an aarch64 bundle for a phone on an x86_64 machine, install
`qemu-user-static` and add `--arch=aarch64`. Then make a single-file bundle:

```sh
flatpak-builder --arch=aarch64 --repo=repo --force-clean _build-arm build-aux/flatpak/io.github.woidboy.Docpaid.yml
flatpak build-bundle --arch=aarch64 --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
  repo docpaid-aarch64.flatpak io.github.woidboy.Docpaid
```

The GitHub Actions workflow in `.github/workflows/flatpak.yml` builds an
x86_64 bundle for PCs and an aarch64 bundle for phones on every pushed branch,
each on a GitHub runner of that architecture, and uploads them as artifacts.

To publish a release, set the version in `meson.build` and the metainfo, then
push a tag: `git tag v0.1.0 && git push origin v0.1.0`. The workflow builds
both bundles and creates the GitHub release with them attached.

## Where the data is stored

The database is `docpaid/rechnungen.db` below `$XDG_DATA_HOME`:

- Flatpak: `~/.var/app/io.github.woidboy.Docpaid/data/docpaid/rechnungen.db`
- Native install: `~/.local/share/docpaid/rechnungen.db`

To back up your data, use **Daten exportieren…** in the main menu. It saves a
complete copy of the database to a file of your choice, also while the app is
open. **Daten importieren…** replaces all data with such a file, for example
to move your data to another device. The app checks the file first, asks
before replacing anything and keeps a copy of the replaced data next to the
database (`rechnungen-vor-import-<date>.db`). Backups made with an older
version of Docpaid are upgraded on import.

## Develop without Flatpak

Requires Python 3, PyGObject, GTK 4 and libadwaita 1.5 or newer.

```sh
meson setup _build --prefix="$PWD/_install"
meson install -C _build
XDG_DATA_DIRS="$PWD/_install/share:$XDG_DATA_DIRS" _install/bin/docpaid
```

Tests for the settlement rules and database upgrades (no GTK needed):
`python3 -m pytest tests`. `meson test -C _build` validates the desktop and
metainfo files.

## Layout

| File | Purpose |
| --- | --- |
| `src/docpaid/__init__.py` | App ID, name and website, in one place |
| `src/docpaid/database.py` | SQLite storage, settlement rules, Selbstbehalt, statistics |
| `src/docpaid/windows/` | Main window with the view switcher |
| `src/docpaid/views/` | Dashboard, persons, bill list and bill details |
| `src/docpaid/dialogs/` | Dialogs for persons, bills and reimbursements |
| `data/` | Desktop file, metainfo, icons and screenshots |
| `build-aux/flatpak/` | Flatpak manifest (GNOME 51 runtime) |
| `tests/` | Tests for the database layer |

## Planned

- After adding a bill, open it right away to enter the submissions
- Enter the submission to Beihilfe and PKV in one step
- Replace icons that are missing in the icon theme or do not fit
- Deleting a person or bill also deletes its bills and reimbursements
- No crash when adding a bill before any person exists
- Hide the overdue section on the overview when it is empty
- Attach the scanned bill (PDF or photo)
- Filter bills by status and period
- Export lists as CSV or PDF

## Credits

Docpaid was developed with the help of [Claude](https://claude.ai/), an AI
assistant by [Anthropic](https://www.anthropic.com/): from the Meson build,
the Flatpak packaging and the icon to the settlement rules, the Selbstbehalt
tracking, closing bills by hand and the export and import of all data.

## License

GPL-3.0-or-later. See [COPYING](COPYING).
