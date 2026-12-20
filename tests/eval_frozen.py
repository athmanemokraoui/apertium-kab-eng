#!/usr/bin/env python3
import os, re, subprocess
from collections import Counter
import sacrebleu

RE_STAR = re.compile(r"\*[\w\u00c0-\u024f\u1e00-\u1eff\-]+")
RE_AT = re.compile(r"@[\w\u00c0-\u024f\u1e00-\u1eff\-]+")
RE_HASH = re.compile(r"#[A-Za-z\u00c0-\u024f\u1e00-\u1eff][\w\u00c0-\u024f\u1e00-\u1eff\-]*")

def load_pairs(path="tests/frozen_test.tsv"):
    en, kab = [], []
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 2:
                en.append(parts[0])
                kab.append(parts[1])
    return en, kab

def eval_dir(mode, srcs, refs):
    proc = subprocess.run(
        ["apertium", "-d", ".", mode],
        input="\n".join(srcs),
        text=True,
        capture_output=True,
        check=True,
    )
    hyps = proc.stdout.splitlines()
    if len(hyps) != len(refs):
        hyps = (hyps + [""] * len(refs))[:len(refs)]
    joined = "\n".join(hyps)
    stars = len(RE_STAR.findall(joined))
    ats = len(RE_AT.findall(joined))
    hashes = Counter(m.lstrip("#") for m in RE_HASH.findall(joined))
    n_hash = sum(hashes.values())
    ter = sacrebleu.corpus_ter(hyps, [refs]).score
    chrf = sacrebleu.corpus_chrf(hyps, [refs], word_order=2).score
    bleu = sacrebleu.corpus_bleu(hyps, [refs]).score
    return {
        "mode": mode, "stars": stars, "ats": ats, "hashes": n_hash,
        "ter": ter, "chrf": chrf, "bleu": bleu, "top_hash": dict(hashes.most_common(12)),
    }

def main():
    en, kab = load_pairs()
    r_ek = eval_dir("eng-kab", en, kab)
    r_ke = eval_dir("kab-eng", kab, en)
    lines = ["## Benchmark gelé (5 000 paires, SEED=42)", ""]
    lines.append("| Direction | `*` | `@` | `#` | TER | chrF++ | BLEU |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for r in (r_ek, r_ke):
        lines.append(f"| `{r['mode']}` | {r['stars']} | {r['ats']} | {r['hashes']} | {r['ter']:.2f}% | {r['chrf']:.2f} | {r['bleu']:.2f} |")
    lines.append("")
    lines.append(f"Top 12 `#` (`eng-kab`) : `{r_ek['top_hash']}`")
    report = "\n".join(lines)
    print(report)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(report + "\n")

if __name__ == "__main__":
    main()
