#!/usr/bin/env python3
"""Applique dans apertium-kab-eng.kab-eng.dix les candidats vérifiés issus de
/tmp/bidix_candidates.tsv avec double-check round-trip kab.autogen.bin + eng.autogen.bin.
"""
import argparse, subprocess, unicodedata
from pathlib import Path
import xml.etree.ElementTree as ET

SKIP_KAB = {
    "tufat", "uffir", "tamaziɣt", "mass", "ɛecra", "azul",
    "taẓuri", "ccbaḥa", "tawla", "lbaṭaṭa",
}
SKIP_ENG = {"young man", "hello", "mr", "berber", "goodbye", "password", "ten"}

def gen_ok(bin_path: str, lu: str) -> bool:
    p = subprocess.run(
        ["lt-proc", "-g", bin_path],
        input=lu + "\n",
        capture_output=True, text=True,
    )
    out = p.stdout.strip()
    return bool(out) and not out.startswith("#") and not out.startswith("*")

def load_existing(dix_path: Path):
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
        lt = (l.text or "").strip().lower()
        rt = (r.text or "").strip().lower()
        lp = [s.get("n") for s in l.findall("s")]
        rp = [s.get("n") for s in r.findall("s")]
        if lt and lp:
            kab_seen.add((lt, lp[0]))
        if rt and rp:
            eng_seen.add((rt, rp[0]))
    return kab_seen, eng_seen

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tsv", default="/tmp/bidix_candidates.tsv")
    ap.add_argument("--repo", default="/content/apertium-kab-eng")
    ap.add_argument("--kab-gen", default="/content/apertium-kab/kab.autogen.bin")
    ap.add_argument("--eng-gen", default="/usr/share/apertium/apertium-eng/eng.autogen.bin")
    ap.add_argument("--min-dice", type=float, default=0.50)
    ap.add_argument("--min-count", type=int, default=3)
    ap.add_argument("--max-add", type=int, default=120)
    args = ap.parse_args()

    dix_path = Path(args.repo) / "apertium-kab-eng.kab-eng.dix"
    kab_seen, eng_seen = load_existing(dix_path)

    accepted = []
    rejected = []

    with open(args.tsv, encoding="utf-8") as f:
        header = f.readline()
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 7:
                continue
            dice = float(parts[0])
            cnt = int(parts[1])
            kl, pos, kg, el, epos = parts[2], parts[3], parts[4], parts[5], parts[6]

            if dice < args.min_dice or cnt < args.min_count:
                continue
            if kl in SKIP_KAB or el in SKIP_ENG:
                rejected.append((kl, el, "blacklist"))
                continue
            if " " in kl or " " in el:
                rejected.append((kl, el, "mwe"))
                continue
            if unicodedata.normalize("NFC", kl) != kl or unicodedata.normalize("NFC", el) != el:
                rejected.append((kl, el, "nfc"))
                continue
            if (kl, pos) in kab_seen or (el, epos) in eng_seen:
                continue
            if pos == "n":
                if kg not in ("m", "f"):
                    rejected.append((kl, el, "no-gender"))
                    continue
                if not gen_ok(args.kab_gen, f"^{kl}<n><{kg}><sg>$"):
                    rejected.append((kl, el, "kab-gen-fail"))
                    continue
                if not gen_ok(args.eng_gen, f"^{el}<n><sg>$"):
                    rejected.append((kl, el, "eng-gen-fail"))
                    continue
                accepted.append(("n", kl, kg, el, dice, cnt))
            elif pos == "vblex":
                if (kl, el) in {("rḍel", "borrow"), ("dɛu", "pray")}:
                    rejected.append((kl, el, "dedup-lower-dice"))
                    continue
                if not gen_ok(args.kab_gen, f"^{kl}<vblex><past><p3><sg><m>$"):
                    rejected.append((kl, el, "kab-gen-fail"))
                    continue
                if not gen_ok(args.eng_gen, f"^{el}<vblex><inf>$"):
                    rejected.append((kl, el, "eng-gen-fail"))
                    continue
                accepted.append(("vblex", kl, "", el, dice, cnt))
            else:
                continue
            kab_seen.add((kl, pos))
            eng_seen.add((el, epos))
            if len(accepted) >= args.max_add:
                break

    print(f"Candidats acceptés (round-trip OK) : {len(accepted)} | rejetés : {len(rejected)}")
    for pos, kl, kg, el, dice, cnt in accepted[:35]:
        g = f"<{kg}>" if kg else ""
        print(f"  + [{dice:.2f}|n={cnt:2d}] {kl}<{pos}>{g} <-> {el}<{pos}>")
    if len(accepted) > 35:
        print(f"  ... (+{len(accepted) - 35})")

    if not accepted:
        print("Rien à insérer.")
        return

    xml_entries = [
        (f'    <e><p><l>{kl}<s n="n"/><s n="{kg}"/></l><r>{el}<s n="n"/></r></p></e>'
         if pos == "n" else
         f'    <e><p><l>{kl}<s n="vblex"/></l><r>{el}<s n="vblex"/></r></p></e>')
        for pos, kl, kg, el, _, _ in accepted
    ]
    text = dix_path.read_text(encoding="utf-8")
    marker = "</section>"
    idx = text.rfind(marker)
    assert idx != -1, "</section> introuvable"
    new_text = text[:idx] + "\n    <!-- Batch auto-extrait (train[:25000], round-trip OK) -->\n" + "\n".join(xml_entries) + "\n" + text[idx:]
    ET.fromstring(new_text)
    dix_path.write_text(new_text, encoding="utf-8")
    print(f"Écrit dans {dix_path}")

if __name__ == "__main__":
    main()
