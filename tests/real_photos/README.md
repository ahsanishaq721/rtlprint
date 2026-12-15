# Real receipt photos: how `check_totals` was tested on them

`check_totals` checks the numbers that an AI read from a photo of a paper receipt. Made-up photos are
easy, so it was also tried on **25 real receipt photos from the internet**, six of them made worse on
purpose (blurred, small, faded, noisy, tilted, strong JPEG compression).

The photos are **not** in this repository. Only the numbers are: one file per receipt in
[`cases/`](cases). The tests run offline, with no photos.

## What is in a case file

| Key | Meaning |
|---|---|
| `reading` | What Claude Code read from the photo, written down **before** looking at the dataset's answer. `null` = could not read. |
| `truth` | The dataset's own numbers for the same receipt (total, subtotal, VAT, paid, change, item prices). |
| `printed_text_check` | SROIE only: each number of the reading, found as a printed word in the dataset's text. |
| `expect` | What `check_totals` answered, line by line (ok / note / mismatch / missing) and the numbers it worked out for unreadable values. |
| `degrade` | Blurred cases only: the settings used by [`degrade.py`](degrade.py). |
| `why` | Cases that needed a code fix or end with a real MISMATCH: what happened. |

## Where the photos come from

| Dataset | Receipts | Cases | Licence |
|---|---|---|---|
| [CORD-v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2) (`test` split), Indonesian phone photos | rupiah, no decimals | 17 | CC BY 4.0 |
| [SROIE 2019](https://huggingface.co/datasets/jsdnrs/ICDAR2019-SROIE) (`test` split), Malaysian scans | ringgit, 6% GST | 8 | CC BY 4.0, as listed on this Hugging Face copy (a third party's upload of the ICDAR 2019 data; its card was read on 9 Dec 2026) |

- CORD: Park et al., *CORD: A Consolidated Receipt Dataset for Post-OCR Parsing*, Workshop on Document
  Intelligence at NeurIPS 2019.
- SROIE: Huang et al., *ICDAR2019 Competition on Scanned Receipt OCR and Information Extraction*, ICDAR 2019.

The numbers and item names in `cases/` come from these receipts. All credit to the dataset authors.
To look at a photo yourself: `python fetch_photos.py out_folder cord-006` (standard library only).
To make a blurred one: `python degrade.py photo.jpg worse.jpg --seed 15 --blur 2.2 --scale 0.5 --fade 0.6`.

## What was found

1. **Every number read matches the truth.** 25 readings, no misread digit (two readings
   got a key added later, `service` and `vat_rate`, see `why` in those cases). What was not readable
   (a blurred total, a faded paid amount, an unclear VAT line) was written as `null`, not guessed.
2. **`check_totals` was missing things that real receipts do.** Real photos showed false alarms, and the
   code was fixed (each fix has unit tests in `tests/test_totals.py`):
   whole-amount currencies (`decimals: 0`), a service charge, a discount, a rounding line, a unit price
   that is before VAT while the amount is after it, receipts with no VAT at all, and a dot used as a
   thousands mark (`43.636` means 43636).
3. **For an unreadable number, the tool worked out the right one.** The candidate it offered for the
   total, a paid amount, a VAT line and a rounding line equalled the truth (see
   `test_what_the_tool_works_out_for_an_unreadable_number_equals_the_truth`). It is only a candidate: the
   skill still tells the AI to ask the owner.
4. **One digit wrong is caught.** On the 19 receipts that add up completely, 131 single-digit changes
   and 503 blurred-digit confusions (6 read as 8, 3 as 8, 1 as 7 ...) were tried on every number that
   can be cross-checked. None passed silently. Left out of the count: two changes that happen to fit the
   sums (`COINCIDENCE` in the test), and changes of one unit.
5. **One real MISMATCH stays, and it is right.** `cord-033` works its VAT out on the amounts before a
   discount. The tool says it does not add up, names the line, and says the receipt may follow a rule of its own.
   Its other hint, `vat_on_service`, does not fit this receipt (the discount is the cause, not the service
   line). It never changes a number to make a receipt fit.

## What this does NOT prove

- **The same session read the photos and compared them.** This is the reading of one model, once. It
  shows the tool works on real numbers; it does not measure how often any model misreads a photo.
- **Only Indonesian and Malaysian receipts.** No Arabic or Saudi real photo is here, and no receipt
  with Arabic digits on it. The Arabic-digit and Arabic-text paths are tested with made-up numbers only.
- **Not printed on paper.** These are photos and scans on a screen, not a thermal print that has aged.
- **Some changes cannot be seen by arithmetic**, and the tests say so: a quantity when no unit price is
  printed, a paid amount when change is not printed, and a very small change in the
  VAT or the total. Tills round, so the check allows one unit (one cent, one rupiah) on a receipt of 1 or 2
  lines, two on 3 or 4 lines, and so on. Also two quantities swapped between items with the same price
  when the line totals are filled in from quantity times price (`tests/test_totals.py`, "swapped").
- The truth belongs to the datasets and can have small mistakes (one item name has a typo in it). Only
  numbers are compared, and every number matched.
