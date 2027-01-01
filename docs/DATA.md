# The data

Built from 16 files of CFPB's [Consumer Complaint Database Narratives Archive](https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/),
May 2018 to April 2026. `uv run dvc repro` downloads them (1.2 GB), checks their hashes and builds every set. It takes
about four minutes after the download and about 4 GB of disk. `dvc.lock` holds the hash of each result, and
`reports/data.json` the counts.

The canary workflow does the same rebuild on GitHub and stops if any hash differs. The first time, two files did: same
rows, but laid out by the number of processor cores. The files are now written the same way on every computer.

Complaint text is not committed. `gold/complaints.csv` lists the ids of the 500 complaints chosen for
labeling. The first 200 in random order are labeled by an AI: 105 are risky, and 4 do not say which product they are
about. No person has checked the labels. `docs/GATE.md` says how they were made.

## The sets

| Set | Size | What it is for | How it is chosen |
| --- | --- | --- | --- |
| Pool | 397,292 | Training, now and later | January 2019 to April 2026, up to 600 a month for each product, at most 3 a month with the same opening words |
| Gold | 500 | 200 of them labeled by an AI: do risky complaints reach a person? | 55 or 56 for each product, half from 2021 and half from 2022 to 2025 |
| Held out | 44,665 | Checks for each product | Up to 250 a quarter for each product, one of each group of copies a quarter, CFPB's labels |
| Replay | 156,000 | Live traffic | 3,000 a month from January 2022 to April 2026, in the real mix, copies included |

A complaint and all its near copies are always on one side: 85% of these groups may be trained on, 15% only tested on.
The replay is a plain sample, so it has both, as real traffic would.

Two complaints are near copies when they open with the same 20 words or share most of their five-word runs. Masks and
numbers don't count. Copies of copies join the same group, and the largest group, letters that quote the Fair Credit
Reporting Act, has 600,167 complaints.

The pool limits copies of each letter, not of each group. The largest group is 29% of real credit reporting traffic, and
counted as one letter it was only 2.5% of the training rows. `docs/MODEL.md` has the comparison.

## Things to know before reading any result

- **Consumers pick the product themselves**, and some pick wrong. On the 200 labeled complaints, the AI
  and the consumer picked the same product for 87%.
- **Mass letters:** 56% of the 2025 complaints are in a group of 20 or more near copies, up from 10% in 2019.
- **January 2025:** money transfer complaints go from 1,247 in December to 41,767, then back to 4,747 in February.
- **January 2026:** credit reporting complaints with text drop from 38,933 to 927 in a month, while the number of rows
  without text stays high. That looks like a change in what CFPB published, not in what people complained about. Drift
  numbers are therefore given up to December 2025, and 2026 is shown apart.
- **Renamed products:** CFPB changed its product names in August 2023. `triage/data/products.py` maps all of them to
  nine stable ones and stops on a name it does not know.
