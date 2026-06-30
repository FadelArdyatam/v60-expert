"""
engine.py
=========
Mesin inferensi Forward Chaining (data-driven / penalaran maju).

Cara kerja:
1. Working memory (WM) diisi fakta awal = gejala rasa yang dipilih.
2. Mesin men-scan seluruh rule; rule yang antesendennya cocok di-"fire":
   konsekuennya ditambahkan ke WM (status) atau ke daftar saran (koreksi).
3. Fakta baru memungkinkan rule lain ikut menyala -> diulang per iterasi sampai
   tidak ada rule baru yang menyala (titik tetap).

Diagnosis dikelompokkan per KATEGORI status (ekstraksi & kekuatan). Untuk tiap
kategori, status dengan prioritas terkecil yang dipilih sebagai konklusi.

Engine generik: tidak tahu apa pun soal kopi, hanya menalar atas struktur Rule.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from knowledge_base import Rule, Status, ParamCondition


# --------------------------------------------------------------------------- #
# Hasil inferensi
# --------------------------------------------------------------------------- #
@dataclass
class Diagnosa:
    kategori: str
    status_id: str
    label: str
    deskripsi: str


@dataclass
class InferenceResult:
    diagnosa: List[Diagnosa] = field(default_factory=list)   # per kategori
    saran: List[str] = field(default_factory=list)
    working_memory: List[str] = field(default_factory=list)
    fired_rules: List[str] = field(default_factory=list)
    trace: List[str] = field(default_factory=list)

    @property
    def konklusif(self) -> bool:
        return len(self.diagnosa) > 0


# --------------------------------------------------------------------------- #
# Evaluasi kondisi parameter
# --------------------------------------------------------------------------- #
def _eval_param(cond: ParamCondition, params: Dict[str, Any]) -> bool:
    val = params.get(cond.param)
    if val is None:
        return False
    op = cond.op
    if op == "eq":
        return val == cond.value
    if op == "lt":
        return val < cond.value
    if op == "gt":
        return val > cond.value
    if op == "le":
        return val <= cond.value
    if op == "ge":
        return val >= cond.value
    raise ValueError(f"Operator parameter tidak dikenal: {op}")


# --------------------------------------------------------------------------- #
# Mesin inferensi
# --------------------------------------------------------------------------- #
class ForwardChainingEngine:
    def __init__(
        self,
        rules: List[Rule],
        status_index: Dict[str, Status],
        max_iterations: int = 20,
    ):
        self.rules = rules
        self.status_index = status_index
        self.max_iterations = max_iterations

    def _antecedent_met(self, rule: Rule, wm: set, params: Dict[str, Any]) -> bool:
        if not all(f in wm for f in rule.must):                 # AND
            return False
        if any(f in wm for f in rule.must_not):                 # NOT
            return False
        for grup in rule.any_of:                                # OR per grup
            if not any(f in wm for f in grup):
                return False
        if not all(_eval_param(c, params) for c in rule.params):
            return False
        return True

    def infer(
        self,
        facts: List[str],
        params: Optional[Dict[str, Any]] = None,
    ) -> InferenceResult:
        params = params or {}
        wm: set = set(facts)
        saran: List[str] = []
        fired: List[str] = []
        trace: List[str] = []

        trace.append(f"Working memory awal: [{', '.join(sorted(wm)) or 'kosong'}]")
        if any(v is not None for v in params.values()):
            isi = ", ".join(f"{k}={v}" for k, v in params.items() if v is not None)
            trace.append(f"Parameter seduh: [{isi}]")

        iterasi, berubah = 0, True
        while berubah and iterasi < self.max_iterations:
            berubah = False
            iterasi += 1
            trace.append(f"--- Iterasi {iterasi}: scan rule ---")
            for rule in self.rules:
                if rule.consequent_type == "status" and rule.consequent in wm:
                    continue
                if rule.consequent_type == "saran" and rule.consequent in saran:
                    continue
                if self._antecedent_met(rule, wm, params):
                    fired.append(rule.id)
                    if rule.consequent_type == "status":
                        wm.add(rule.consequent)
                        trace.append(f"  [FIRE] {rule.id}: {rule.deskripsi}")
                        trace.append(f"         -> fakta baru: {rule.consequent}")
                    else:
                        saran.append(rule.consequent)
                        trace.append(f"  [FIRE] {rule.id}: {rule.deskripsi}")
                        trace.append(f"         -> rekomendasi ditambahkan")
                    berubah = True
            if not berubah:
                trace.append("  (tidak ada rule baru menyala -> berhenti)")

        # Pilih status terbaik per kategori (prioritas terkecil menang).
        per_kategori: Dict[str, Status] = {}
        for fact in wm:
            st = self.status_index.get(fact)
            if st is None:
                continue
            cur = per_kategori.get(st.kategori)
            if cur is None or st.prioritas < cur.prioritas:
                per_kategori[st.kategori] = st

        # Urutkan kategori: ekstraksi dulu, lalu kekuatan, lalu lainnya.
        urutan_kat = {"ekstraksi": 0, "kekuatan": 1}
        diagnosa = [
            Diagnosa(st.kategori, st.id, st.label, st.deskripsi)
            for st in sorted(per_kategori.values(),
                             key=lambda s: urutan_kat.get(s.kategori, 9))
        ]

        if diagnosa:
            ringkas = "; ".join(f"{d.kategori}={d.status_id}" for d in diagnosa)
            trace.append(f"Konklusi per kategori: {ringkas}")
        else:
            trace.append("Hasil: tidak ada status yang bisa disimpulkan.")

        return InferenceResult(
            diagnosa=diagnosa,
            saran=saran,
            working_memory=sorted(wm),
            fired_rules=fired,
            trace=trace,
        )
