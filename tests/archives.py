"""Small archive files that look like CFPB's."""

import csv
import io
import zipfile

COLUMNS = [
    "Date received", "Product", "Sub-product", "Issue", "Sub-issue", "Consumer complaint narrative", "Company",
    "Complaint ID",
]  # fmt: skip


def archive(path, *rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(COLUMNS)
    writer.writerows(rows)
    with zipfile.ZipFile(path, "w") as file:
        file.writestr("export.csv", out.getvalue())
    return path
