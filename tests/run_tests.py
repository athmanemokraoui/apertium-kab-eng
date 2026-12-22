#!/usr/bin/env python3
import subprocess, sys, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CASES = [
    # (mode, input, expected_exact)
    ("eng-kab", "He is small", "mecṭuḥ"),
    ("eng-kab", "She is small", "mecṭuḥet"),
    ("eng-kab", "It is easy", "shel"),
    ("eng-kab", "It is heavy", "ẓẓay"),
    ("eng-kab", "I am short", "wezzileɣ"),
    ("eng-kab", "They are famous", "mucaɛit"),
    ("eng-kab", "small", "mecṭuḥ"),
    ("eng-kab", "easy", "shel"),
    ("eng-kab", "famous", "mucaɛ"),
    ("eng-kab", "I do not know", "Ur ssineɣ ara"),
    ("eng-kab", "Do you know?", "tessneḍ?"),
    ("eng-kab", "Do you live here?", "tzeddɣeḍ da?"),
    ("eng-kab", "How far do you live from here?", "Acḥal i yebɛed wanda tzeddɣeḍ ɣef da?"),
    ("kab-eng", "Ur yečči ara", "did not eat"),
    ("kab-eng", "Ur ẓriɣ ara", "did not see"),
    ("kab-eng", "Ur ad iruḥ ara", "will not go"),
    ("kab-eng", "baba d yemma", "father and mother"),
    ("kab-eng", "Ili-kem", "Be"),
    ("kab-eng", "Ili-ken", "Be"),
    ("kab-eng", "Tom", "Tom"),
    ("kab-eng", "Mary", "Mary"),
    ("kab-eng", "Boston", "Boston"),
    ("kab-eng", "ulac", "no"),
    ("kab-eng", "yiwet", "one"),
    ("kab-eng", "acimi", "why"),
    ("eng-kab", "Without us, you wouldn't have known.", "Lemmer mačči d nekkni, tili ur teẓriḍ ara."),
    ("eng-kab", "You wouldn't have known.", "Tili ur teẓriḍ ara."),
    ("eng-kab", "He is a doctor.", "D ṭṭbib."),
    ("eng-kab", "There is a book on the table.", "Din yili adlis ɣef ṭṭabla."),
]

failed = 0
for mode, inp, exp in CASES:
    r = subprocess.run(
        ["apertium", "-d", ROOT, mode],
        input=inp, text=True, capture_output=True, check=True
    )
    got = r.stdout.strip()
    if got != exp or any(c in got for c in ("*", "@", "#")):
        print(f"FAIL [{mode}] {inp!r} -> {got!r} (expected {exp!r})")
        failed += 1

print(f"apertium-kab-eng tests: {len(CASES) - failed}/{len(CASES)} PASSED")
sys.exit(1 if failed else 0)
