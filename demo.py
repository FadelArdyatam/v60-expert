"""
demo.py — uji engine tanpa API. Jalankan: python demo.py
"""

from knowledge_base import RULES, STATUS_INDEX
from engine import ForwardChainingEngine

engine = ForwardChainingEngine(RULES, STATUS_INDEX)


def jalankan(judul, facts, params=None):
    print("=" * 66)
    print(f"SKENARIO: {judul}")
    print("=" * 66)
    h = engine.infer(facts, params or {})

    print("\n[ JEJAK PENALARAN ]")
    for baris in h.trace:
        print("  " + baris)

    print("\n[ HASIL ]")
    if h.diagnosa:
        for d in h.diagnosa:
            print(f"  ({d.kategori}) {d.label}")
    else:
        print("  tidak konklusif")
    if h.saran:
        print("  Saran:")
        for s in h.saran:
            print(f"    - {s}")
    print(f"  Rule fire: {', '.join(h.fired_rules) or '-'}")
    print()


if __name__ == "__main__":
    jalankan("Under-extraction + konsentrasi lemah",
             ["asam_tajam", "hambar", "finish_pendek", "encer"],
             {"grind": "kasar", "temp": 88, "time": 100})

    jalankan("Over-extraction berat (gosong) + body berat",
             ["pahit_gosong", "sepat", "body_berat"],
             {"grind": "halus", "temp": 96})

    jalankan("Ideal + konsentrasi seimbang",
             ["manis", "asam_seimbang", "clean_finish", "body_penuh"])

    jalankan("Uneven / channeling",
             ["asam_tajam", "pahit", "hollow"])

    jalankan("Under berat (asam cuka, langu)",
             ["asam_cuka", "grassy", "hambar"],
             {"grind": "kasar", "temp": 89})
