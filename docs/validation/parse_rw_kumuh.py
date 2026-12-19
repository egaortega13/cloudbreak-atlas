"""Slum RW list (Pergub DKI 33/2024, Lampiran I) -> kelurahan counts, for the M1.5 sanity check.

Source PDF: https://peraturan.bpk.go.id/Details/310942/pergub-prov-dki-jakarta-no-33-tahun-2024
(revokes Pergub 90/2018). Text of pages 17-22 extracted with pypdf, then:
    python -I parse_rw_kumuh.py annex.txt data/lake/static/kelurahan.parquet out.csv
Checks itself against the printed per-kota "Jumlah" subtotals (all five kota match).
"""

import re
import sys

import pandas as pd


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", text.lower())).strip()


def parse(lines: list[str], names: dict[str, str]) -> tuple[dict[str, int], list[int]]:
    """RW count per kelurahan key, and the printed subtotals."""
    counts: dict[str, int] = {}
    subtotals: list[int] = []
    current: str | None = None
    block: list[str] = []
    prev: list[str] = []  # name fragments on lines before the one with "RW"
    after_break = False

    def flush() -> None:
        if current is not None and block:
            text = " ".join(block)
            start = text.find("RW")
            counts[current] = counts.get(current, 0) + len(re.findall(r"\d+", text[start:]))

    for raw in lines:
        line = raw.strip()
        if after_break and re.fullmatch(r"\d+", line):
            after_break = False  # printed page number
            continue
        after_break = line.startswith("---") or (after_break and not line)
        if not line or line.startswith("---"):
            continue
        if line.startswith("Jumlah"):
            subtotals.append(sum(int(x) for x in re.findall(r"(\d+)\s*RW", line)))
            flush()
            current, block = None, []  # next kota; Kepulauan Seribu is outside the AOI
            continue
        pre = norm(line.split("RW")[0])
        if "RW" not in line:
            if pre and not re.fullmatch(r"[\d ,dan]+", pre):
                prev = (prev + [pre])[-2:]
            else:
                block.append(line)  # "4, dan" continuing an RW list
            continue
        hit = None
        for cand in (pre, " ".join(prev[-1:] + [pre]), " ".join(prev[-2:] + [pre])):
            words = cand.split()
            hit = next(
                ("".join(words[k:]) for k in range(len(words)) if "".join(words[k:]) in names), None
            )
            if hit:
                break
        prev = []
        if hit:
            flush()
            current, block = hit, [line[line.find("RW") :]]
        else:
            block.append(line)
    flush()
    return counts, subtotals


def main(annex: str, kel_parquet: str, out: str) -> None:
    text = open(annex, encoding="utf-8").read().splitlines()
    text = text[: next(i for i, line in enumerate(text) if "Jumlah Total" in line)]
    kel = pd.read_parquet(kel_parquet, columns=["code", "name", "kabkota"])
    kel = kel[kel.kabkota.str.startswith("Kota Jakarta")]
    names = {norm(n).replace(" ", ""): c for c, n in zip(kel.code, kel.name, strict=True)}
    counts, subtotals = parse(text, names)
    df = kel.set_index("code").loc[[names[k] for k in counts]].reset_index()
    df["rw_kumuh"] = list(counts.values())
    print("kelurahan", len(df), "RW", df.rw_kumuh.sum(), "printed subtotals", subtotals)
    print(df.groupby("kabkota").rw_kumuh.sum())
    df.sort_values("code").to_csv(out, index=False)


if __name__ == "__main__":
    main(*sys.argv[1:4])
