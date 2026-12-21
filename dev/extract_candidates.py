#!/usr/bin/env python3
"""Extrait des candidats bidix (kab-eng) déjà reconnus par kab.automorf.bin et eng.automorf.bin
à partir du split de mining uniquement (train[:25000] de taqbaylit/tatoeba-en-kab).
"""
import argparse, math, re, subprocess, unicodedata
from collections import Counter, defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

FORBIDDEN_CHARS = set("γγεε˚°ʷ")
BLACKLIST = {"yemken", "yega", "yegga", "tegga", "giɣ", "timeṭṭutan"}
POS_KEEP = {"vblex", "n", "adj", "adv"}
STOP_EN = {"be", "do", "have", "the", "a", "an", "to", "of", "in", "on", "for", "and", "or", "is", "are", "was", "were", "not"}
STOP_KAB = {"ur", "ad", "ara", "d", "n", "i", "ɣef", "deg", "seg", "s", "dɣa", "maca"}

LU_RE = re.compile(r"\^[^/]+/([^$]+)\$")
TAG_RE = re.compile(r"^([^<]+)((?:<[^>]+>)+)$")

def clean_ok(s: str) -> bool:
    if unicodedata.normalize("NFC", s) != s:
        return False
    if any(ch in FORBIDDEN_CHARS for ch in s):
        return False
    if s.lower() in BLACKLIST:
        return False
    return True

def load_existing_bidix(dix_path: Path):
    tree = ET.parse(dix_path)
    root = tree.getroot()
    kab_seen, eng_seen = set(), set()
    for e in root.iter("e"):
        p = e.find("p")
        if p is None:
            continue
        l, r = p.find("l"), p.find("r")
        if l is None or r is None:
            continue
        l_txt = (l.text or "").strip()
        r_txt = (r.text or "").strip()
        l_pos = [s.get("n") for s in l.findall("s")]
        r_pos = [s.get("n") for s in r.findall("s")]
        if l_txt and l_pos:
            kab_seen.add((l_txt.lower(), l_pos[0]))
        if r_txt and r_pos:
            eng_seen.add((r_txt.lower(), r_pos[0]))
    return kab_seen, eng_seen

def analyze_lines(cmd: list[str], lines: list[str]) -> list[list[tuple[str, str]]]:
    """Retourne pour chaque ligne l'ensemble dédupliqué de (lem, pos) non ambigus ou premiers."""
    clean_lines = [re.sub(r"[\^\$\[\]\\<>]", " ", l) for l in lines]
    if isinstance(cmd, str):
        p = subprocess.run(cmd, shell=True, input="\n".join(clean_lines) + "\n", capture_output=True, text=True)
    else:
        p = subprocess.run(cmd, input="\n".join(clean_lines) + "\n", capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"Échec {cmd} (rc={p.returncode}): {p.stderr[:500]}")
    out = []
    for line in p.stdout.splitlines():
        feats = set()
        for m in LU_RE.finditer(line):
            alts = m.group(1).split("/")
            # Ne garder que les analyses dont le POS est dans POS_KEEP
            parsed = []
            for a in alts:
                if a.startswith("*"):
                    continue
                tm = TAG_RE.match(a)
                if not tm:
                    continue
                lem, tagstr = tm.group(1), tm.group(2)
                tags = re.findall(r"<([^>]+)>", tagstr)
                if not tags or tags[0] not in POS_KEEP:
                    continue
                # Ignorer lemmes trop courts ou numériques/ponctuation
                if len(lem) < 2 or not any(c.isalpha() for c in lem):
                    continue
                gen = ""
                if tags[0] == "n":
                    if "m" in tags[1:3]:
                        gen = "m"
                    elif "f" in tags[1:3]:
                        gen = "f"
                parsed.append((lem.lower(), tags[0], gen))
            uniq = set(parsed)
            if len(uniq) == 1:
                feats.add(next(iter(uniq)))
        out.append(list(feats))
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="/content/apertium-kab-eng")
    ap.add_argument("--kab-bin", default="/content/apertium-kab/kab.automorf.bin")
    ap.add_argument("--eng-bin", default="/usr/share/apertium/apertium-eng/eng.automorf.bin")
    ap.add_argument("--limit", type=int, default=25000)
    ap.add_argument("--min-count", type=int, default=3)
    ap.add_argument("--min-dice", type=float, default=0.30)
    ap.add_argument("--out", default="/tmp/bidix_candidates.tsv")
    args = ap.parse_args()

    from datasets import load_dataset
    ds = load_dataset("taqbaylit/tatoeba-en-kab", split=f"train[:{args.limit}]")
    cols = ds.column_names
    print("Colonnes du dataset :", cols)
    if "translation" in cols:
        en_lines = [unicodedata.normalize("NFC", str(x["translation"]["en"]).replace("\n", " ").strip()) for x in ds]
        kab_lines = [unicodedata.normalize("NFC", str(x["translation"]["kab"]).replace("\n", " ").strip()) for x in ds]
    else:
        en_col = next(c for c in cols if c.lower() in ("en", "eng", "english", "src", "source"))
        kab_col = next(c for c in cols if c.lower() in ("kab", "kabyle", "tgt", "target"))
        en_lines = [unicodedata.normalize("NFC", str(x[en_col]).replace("\n", " ").strip()) for x in ds]
        kab_lines = [unicodedata.normalize("NFC", str(x[kab_col]).replace("\n", " ").strip()) for x in ds]

    # Vérification stricte de la clé des colonnes (fallback si noms différents)
    kab_existing, eng_existing = load_existing_bidix(Path(args.repo) / "apertium-kab-eng.kab-eng.dix")
    print(f"Split mining : {len(en_lines)} paires | bidix existant : {len(kab_existing)} kab / {len(eng_existing)} eng")

    kab_feats = analyze_lines(["apertium", "-d", "/content/apertium-kab", "kab-morph"], kab_lines)
    eng_feats = analyze_lines(f"apertium-destxt | lt-proc -w {args.eng_bin}", en_lines)

    fk = Counter()
    fe = Counter()
    cooc = Counter()
    examples = {}

    for idx, (kf, ef) in enumerate(zip(kab_feats, eng_feats)):
        kf_f = [x for x in kf if clean_ok(x[0]) and x[0] not in STOP_KAB]
        ef_f = [x for x in ef if clean_ok(x[0]) and x[0] not in STOP_EN]
        for k in kf_f:
            fk[k] += 1
        for e in ef_f:
            fe[e] += 1
        # Uniquement paires de même POS absentes du bidix des deux côtés (ou au moins d'un côté)
        for k in kf_f:
            if (k[0], k[1]) in kab_existing:
                continue
            for e in ef_f:
                if e[1] != k[1]:
                    continue
                if (e[0], e[1]) in eng_existing:
                    continue
                pair = (k, e)
                cooc[pair] += 1
                if pair not in examples:
                    examples[pair] = (en_lines[idx], kab_lines[idx])

    cands = []
    for (k, e), c in cooc.items():
        if c < args.min_count:
            continue
        dice = (2.0 * c) / (fk[k] + fe[e])
        if dice < args.min_dice:
            continue
        # Pour les noms kabyles, exiger un genre vérifié m ou f
        if k[1] == "n" and k[2] not in ("m", "f"):
            continue
        cands.append((dice, c, k[0], k[1], k[2], e[0], e[1], examples[(k, e)][0], examples[(k, e)][1]))

    cands.sort(key=lambda x: (-x[1] * x[0], -x[0], -x[1]))

    out_path = Path(args.out)
    with out_path.open("w", encoding="utf-8") as f:
        f.write("dice\tcount\tkab_lem\tpos\tkab_gen\teng_lem\teng_pos\texample_en\texample_kab\n")
        for row in cands:
            f.write(f"{row[0]:.3f}\t{row[1]}\t{row[2]}\t{row[3]}\t{row[4]}\t{row[5]}\t{row[6]}\t{row[7]}\t{row[8]}\n")

    print(f"Candidats haute confiance écrits dans {out_path} : {len(cands)}")
    print("\n=== Top 40 candidats (score Dice >= {:.2f}, count >= {}) ===".format(args.min_dice, args.min_count))
    for i, row in enumerate(cands[:40], 1):
        dice, c, kl, pos, kg, el, _, ex_en, ex_kab = row
        g = f"<{kg}>" if kg else ""
        print(f"{i:2d}. [{dice:.2f} | n={c:3d}] {kl}<{pos}>{g}  <->  {el}<{pos}>  ||  {ex_en[:45]}  /  {ex_kab[:45]}")

if __name__ == "__main__":
    main()
