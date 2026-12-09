"""Download the original photos of the cases, so you can look at them yourself. The photos are not in this
repository (their licence is in README.md here); the cases only keep the numbers.

    python fetch_photos.py out_folder            # every case
    python fetch_photos.py out_folder cord-006   # one case

Uses only the Python standard library and the public Hugging Face datasets-server.
"""
import json
import pathlib
import sys
import urllib.parse
import urllib.request

DATASETS = {"cord": "naver-clova-ix/cord-v2", "sroie": "jsdnrs/ICDAR2019-SROIE"}
CASES = pathlib.Path(__file__).parent / "cases"


def fetch(case_id, out):
    kind, row = case_id.split("-")[0], int(case_id.split("-")[1])
    url = ("https://datasets-server.huggingface.co/rows?dataset=" + urllib.parse.quote(DATASETS[kind], safe="")
           + f"&config=default&split=test&offset={row}&length=1")
    with urllib.request.urlopen(url, timeout=60) as r:
        got = json.load(r)["rows"][0]
    assert got["row_idx"] == row
    with urllib.request.urlopen(got["row"]["image"]["src"], timeout=60) as r:
        data = r.read()
    path = out / f"{kind}-{row:03d}.jpg"
    path.write_bytes(data)
    print(path, len(data) // 1024, "KB")


if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    ids = sys.argv[2:] or sorted({p.stem.replace("-blurred", "") for p in CASES.glob("*.json")})
    for case_id in ids:
        fetch(case_id.replace("-blurred", ""), out)
