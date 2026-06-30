"""
knowledge_base.py
=================
Basis pengetahuan sistem pakar analisis kualitas ekstraksi kopi (V60 / pour over).

Model diagnosis 2 sumbu (mengikuti logika SCA Brewing Control Chart):
  - Sumbu EKSTRAKSI : under_berat - under - ideal - over - over_berat - uneven
                      (ditentukan oleh keseimbangan asam/pahit/manis & cacat rasa)
  - Sumbu KEKUATAN  : lemah - seimbang - kuat
                      (ditentukan oleh body/konsentrasi; memicu saran rasio/dosis)

Kedua sumbu independen: satu seduhan bisa "under-extraction" sekaligus
"konsentrasi lemah", dan keduanya butuh koreksi yang berbeda.

Catatan desain:
- Rule disimpan sebagai DATA (dataclass), bukan kode -> bisa dipindah ke database
  tanpa mengubah mesin inferensi.
- Logika: must (AND), must_not (NOT), any_of (OR per grup), params (parameter seduh).
"""

from dataclasses import dataclass, field
from typing import List, Union


# --------------------------------------------------------------------------- #
# Struktur data
# --------------------------------------------------------------------------- #
@dataclass
class Gejala:
    id: str
    nama: str
    kelompok: str = ""          # pengelompokan untuk tampilan frontend


@dataclass
class Status:
    id: str
    label: str
    deskripsi: str
    kategori: str               # 'ekstraksi' | 'kekuatan'
    prioritas: int              # makin kecil makin diprioritaskan dlm kategori


@dataclass
class ParamCondition:
    param: str                  # 'grind' | 'temp' | 'time'
    op: str                     # 'eq' | 'lt' | 'gt' | 'le' | 'ge'
    value: Union[str, int, float]


@dataclass
class Rule:
    id: str
    deskripsi: str
    stage: int                  # 1 = diagnosis, 2 = koreksi
    consequent_type: str        # 'status' | 'saran'
    consequent: str
    must: List[str] = field(default_factory=list)
    must_not: List[str] = field(default_factory=list)
    any_of: List[List[str]] = field(default_factory=list)
    params: List[ParamCondition] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# GEJALA (fakta masukan) — 22 karakter rasa
# --------------------------------------------------------------------------- #
GEJALA: List[Gejala] = [
    # keasaman
    Gejala("asam_tajam",      "Asam tajam / menyengat",            "Keasaman"),
    Gejala("asam_cuka",       "Asam seperti cuka (sangat asam)",   "Keasaman"),
    Gejala("asam_seimbang",   "Asam seimbang / menyenangkan",      "Keasaman"),
    # kepahitan
    Gejala("pahit",           "Pahit",                             "Kepahitan"),
    Gejala("pahit_gosong",    "Pahit gosong / hangus",             "Kepahitan"),
    # rasa manis
    Gejala("manis",           "Manis terasa",                      "Manis"),
    Gejala("hambar",          "Hambar / kurang manis",             "Manis"),
    # body & kekuatan
    Gejala("encer",           "Encer / seperti air",               "Body"),
    Gejala("teh",             "Seperti teh (sangat tipis)",        "Body"),
    Gejala("body_penuh",      "Body penuh / berisi",               "Body"),
    Gejala("body_berat",      "Body berat / terlalu pekat",        "Body"),
    # tekstur
    Gejala("sepat",           "Sepat / kering di mulut",           "Tekstur"),
    # cacat rasa
    Gejala("grassy",          "Grassy / langu (sayur mentah)",     "Cacat rasa"),
    Gejala("ashy",            "Ashy / berasap",                    "Cacat rasa"),
    Gejala("hollow",          "Hollow / kosong di tengah",         "Cacat rasa"),
    Gejala("metallic",        "Metalik",                           "Cacat rasa"),
    Gejala("murky",           "Keruh / tidak jernih",              "Cacat rasa"),
    # aftertaste
    Gejala("finish_pendek",   "Finish pendek / cepat hilang",      "Aftertaste"),
    Gejala("clean_finish",    "Finish bersih",                     "Aftertaste"),
    Gejala("aftertaste_pahit","Aftertaste pahit berkepanjangan",   "Aftertaste"),
    Gejala("aftertaste_kering","Aftertaste kering / astringent",   "Aftertaste"),
    # lain
    Gejala("asin",            "Asin",                              "Lain-lain"),
]


# --------------------------------------------------------------------------- #
# STATUS (konklusi) — 2 kategori
# --------------------------------------------------------------------------- #
STATUS: List[Status] = [
    # ---- sumbu EKSTRAKSI ----
    Status("ekstr_uneven", "Ekstraksi Tidak Merata (Channeling)",
        "Asam dan pahit muncul bersamaan / ada rasa hollow: air menerobos jalur "
        "tertentu sehingga sebagian bubuk under dan sebagian over.",
        "ekstraksi", 0),
    Status("ekstr_over_berat", "Over-Extraction Berat (Gosong)",
        "Yield sangat tinggi disertai rasa gosong/ashy. Senyawa pahit dan "
        "astringent terekstrak berlebihan, sering akibat gilingan terlalu halus "
        "dikombinasi suhu terlalu tinggi.",
        "ekstraksi", 1),
    Status("ekstr_under_berat", "Under-Extraction Berat",
        "Yield sangat rendah: asam seperti cuka, langu/grassy, hambar. Ekstraksi "
        "berhenti jauh sebelum senyawa manis sempat larut.",
        "ekstraksi", 2),
    Status("ekstr_over", "Over-Extraction",
        "Yield terlalu tinggi (>22%). Rasa didominasi pahit, sepat, dan "
        "aftertaste mengganggu.",
        "ekstraksi", 3),
    Status("ekstr_under", "Under-Extraction",
        "Yield terlalu rendah (<18%). Asam tajam mendominasi, kurang manis, "
        "finish pendek.",
        "ekstraksi", 4),
    Status("ekstr_ideal", "Ekstraksi Seimbang",
        "Yield ideal (~18-22%). Keasaman menyenangkan, manis terasa, finish "
        "bersih. Resep dapat dipertahankan.",
        "ekstraksi", 5),

    # ---- sumbu KEKUATAN ----
    Status("kuat_kuat", "Konsentrasi Terlalu Kuat",
        "Body terlalu pekat/berat (TDS tinggi). Umumnya akibat rasio terlalu "
        "rapat (dosis kebanyakan) atau gilingan terlalu halus.",
        "kekuatan", 0),
    Status("kuat_lemah", "Konsentrasi Lemah",
        "Body tipis/encer (TDS rendah). Umumnya akibat rasio terlalu encer "
        "(air kebanyakan) atau dosis kopi kurang.",
        "kekuatan", 1),
    Status("kuat_seimbang", "Konsentrasi Seimbang",
        "Body terasa berisi dan pas. Rasio dan dosis sudah baik.",
        "kekuatan", 2),
]


# --------------------------------------------------------------------------- #
# RULES — 38 kaidah
# --------------------------------------------------------------------------- #
RULES: List[Rule] = []


def _r(id, deskripsi, ct, cons, stage=1, must=None, must_not=None,
       any_of=None, params=None):
    RULES.append(Rule(
        id=id, deskripsi=deskripsi, stage=stage,
        consequent_type=ct, consequent=cons,
        must=must or [], must_not=must_not or [],
        any_of=any_of or [], params=params or [],
    ))


# ===== Tahap 1a: diagnosis sumbu EKSTRAKSI =====
_r("R1", "asam_tajam AND (hambar OR finish_pendek) AND NOT pahit/cuka -> UNDER",
   "status", "ekstr_under",
   must=["asam_tajam"], must_not=["pahit", "asam_cuka"],
   any_of=[["hambar", "finish_pendek"]])

_r("R2", "asin AND (finish_pendek OR asam_tajam) AND NOT pahit -> UNDER",
   "status", "ekstr_under",
   must=["asin"], must_not=["pahit"],
   any_of=[["finish_pendek", "asam_tajam"]])

_r("R3", "asam_cuka AND NOT pahit -> UNDER BERAT",
   "status", "ekstr_under_berat",
   must=["asam_cuka"], must_not=["pahit"])

_r("R4", "asam_tajam AND grassy AND hambar AND NOT pahit -> UNDER BERAT",
   "status", "ekstr_under_berat",
   must=["asam_tajam", "grassy", "hambar"], must_not=["pahit"])

_r("R5", "pahit AND (sepat OR aftertaste_pahit) AND NOT asam_tajam/gosong -> OVER",
   "status", "ekstr_over",
   must=["pahit"], must_not=["asam_tajam", "pahit_gosong"],
   any_of=[["sepat", "aftertaste_pahit"]])

_r("R6", "aftertaste_kering AND sepat AND NOT asam_tajam/gosong -> OVER",
   "status", "ekstr_over",
   must=["aftertaste_kering", "sepat"], must_not=["asam_tajam", "pahit_gosong"])

_r("R7", "pahit_gosong AND NOT asam_tajam -> OVER BERAT",
   "status", "ekstr_over_berat",
   must=["pahit_gosong"], must_not=["asam_tajam"])

_r("R8", "ashy AND pahit AND NOT asam_tajam -> OVER BERAT",
   "status", "ekstr_over_berat",
   must=["ashy", "pahit"], must_not=["asam_tajam"])

_r("R9", "manis AND asam_seimbang AND clean_finish -> IDEAL",
   "status", "ekstr_ideal",
   must=["manis", "asam_seimbang", "clean_finish"])

_r("R10", "manis AND body_penuh AND clean_finish AND NOT pahit/asam_tajam -> IDEAL",
   "status", "ekstr_ideal",
   must=["manis", "body_penuh", "clean_finish"], must_not=["pahit", "asam_tajam"])

_r("R11", "asam_tajam AND pahit (bersamaan) -> UNEVEN",
   "status", "ekstr_uneven",
   must=["asam_tajam", "pahit"])

_r("R12", "hollow AND (asam_tajam OR pahit) -> UNEVEN",
   "status", "ekstr_uneven",
   must=["hollow"], any_of=[["asam_tajam", "pahit"]])

_r("R13", "murky AND hollow -> UNEVEN",
   "status", "ekstr_uneven",
   must=["murky", "hollow"])

# ===== Tahap 1b: diagnosis sumbu KEKUATAN =====
_r("R14", "encer AND NOT body_berat -> LEMAH",
   "status", "kuat_lemah",
   must=["encer"], must_not=["body_berat"])

_r("R15", "teh -> LEMAH",
   "status", "kuat_lemah",
   must=["teh"])

_r("R16", "body_berat AND NOT encer -> KUAT",
   "status", "kuat_kuat",
   must=["body_berat"], must_not=["encer"])

_r("R17", "body_penuh AND NOT encer AND NOT body_berat -> SEIMBANG",
   "status", "kuat_seimbang",
   must=["body_penuh"], must_not=["encer", "body_berat"])

# ===== Tahap 2: koreksi (chaining dari status + parameter) =====
# -- UNDER (ringan) ; ditahan jika sudah UNDER BERAT atau UNEVEN --
_r("R18", "UNDER AND grind=kasar -> haluskan gilingan",
   "saran",
   "Haluskan ukuran gilingan 2-3 klik agar laju aliran melambat dan yield naik.",
   stage=2, must=["ekstr_under"], must_not=["ekstr_under_berat", "ekstr_uneven"],
   params=[ParamCondition("grind", "eq", "kasar")])

_r("R19", "UNDER AND suhu<92 -> naikkan suhu",
   "saran",
   "Naikkan suhu air ke 92-96 C; suhu rendah menahan ekstraksi.",
   stage=2, must=["ekstr_under"], must_not=["ekstr_under_berat", "ekstr_uneven"],
   params=[ParamCondition("temp", "lt", 92)])

_r("R20", "UNDER AND waktu<120 -> perpanjang waktu",
   "saran",
   "Perpanjang waktu seduh ke 2:30-3:00 (tuang lebih pelan atau tambah pulse).",
   stage=2, must=["ekstr_under"], must_not=["ekstr_under_berat", "ekstr_uneven"],
   params=[ParamCondition("time", "lt", 120)])

_r("R21", "UNDER (umum) -> cek rasio & bloom",
   "saran",
   "Pastikan rasio mulai 1:15-1:16 dan seluruh bubuk basah merata saat bloom "
   "(30-45 detik).",
   stage=2, must=["ekstr_under"], must_not=["ekstr_under_berat", "ekstr_uneven"])

# -- UNDER BERAT ; ditahan jika UNEVEN --
_r("R22", "UNDER BERAT AND grind=kasar -> haluskan agresif",
   "saran",
   "Haluskan gilingan secara agresif (4-5 klik); under berat umumnya karena "
   "gilingan jauh terlalu kasar.",
   stage=2, must=["ekstr_under_berat"], must_not=["ekstr_uneven"],
   params=[ParamCondition("grind", "eq", "kasar")])

_r("R23", "UNDER BERAT AND suhu<90 -> naikkan suhu signifikan",
   "saran",
   "Naikkan suhu signifikan ke 94-96 C.",
   stage=2, must=["ekstr_under_berat"], must_not=["ekstr_uneven"],
   params=[ParamCondition("temp", "lt", 90)])

_r("R24", "UNDER BERAT (umum) -> cek biji & sangrai",
   "saran",
   "Periksa kesegaran biji dan tingkat sangrai; rasa asam-cuka/langu bisa juga "
   "berasal dari biji yang under-developed saat roasting, bukan hanya seduhan.",
   stage=2, must=["ekstr_under_berat"], must_not=["ekstr_uneven"])

# -- OVER (ringan) ; ditahan jika OVER BERAT atau UNEVEN --
_r("R25", "OVER AND grind=halus -> kasarkan gilingan",
   "saran",
   "Kasarkan ukuran gilingan 2-3 klik agar air mengalir lebih cepat.",
   stage=2, must=["ekstr_over"], must_not=["ekstr_over_berat", "ekstr_uneven"],
   params=[ParamCondition("grind", "eq", "halus")])

_r("R26", "OVER AND suhu>94 -> turunkan suhu",
   "saran",
   "Turunkan suhu air ke 90-93 C.",
   stage=2, must=["ekstr_over"], must_not=["ekstr_over_berat", "ekstr_uneven"],
   params=[ParamCondition("temp", "gt", 94)])

_r("R27", "OVER AND waktu>180 -> percepat ekstraksi",
   "saran",
   "Percepat total waktu seduh ke sekitar 2:30 (tuang lebih cepat / kurangi pulse).",
   stage=2, must=["ekstr_over"], must_not=["ekstr_over_berat", "ekstr_uneven"],
   params=[ParamCondition("time", "gt", 180)])

_r("R28", "OVER (umum) -> kurangi agitasi",
   "saran",
   "Kurangi agitasi: tuang lebih lembut dan hindari mengaduk bed berulang di akhir.",
   stage=2, must=["ekstr_over"], must_not=["ekstr_over_berat", "ekstr_uneven"])

# -- OVER BERAT ; ditahan jika UNEVEN --
_r("R29", "OVER BERAT AND grind=halus -> kasarkan agresif",
   "saran",
   "Kasarkan gilingan secara agresif (4-5 klik); over berat sering kombinasi "
   "gilingan terlalu halus + suhu terlalu tinggi.",
   stage=2, must=["ekstr_over_berat"], must_not=["ekstr_uneven"],
   params=[ParamCondition("grind", "eq", "halus")])

_r("R30", "OVER BERAT AND suhu>93 -> turunkan suhu lebih jauh",
   "saran",
   "Turunkan suhu ke 88-91 C; suhu tinggi mengekstrak senyawa gosong/ashy.",
   stage=2, must=["ekstr_over_berat"], must_not=["ekstr_uneven"],
   params=[ParamCondition("temp", "gt", 93)])

_r("R31", "OVER BERAT (umum) -> pangkas waktu kontak",
   "saran",
   "Pangkas total waktu kontak dan hentikan tuangan lebih awal; hindari "
   "over-pouring di akhir seduhan.",
   stage=2, must=["ekstr_over_berat"], must_not=["ekstr_uneven"])

# -- UNEVEN / channeling --
_r("R32", "UNEVEN -> WDT & ratakan bed",
   "saran",
   "Aduk bubuk kering (WDT) sebelum menyeduh dan ratakan permukaan bed agar air "
   "tidak mencari jalur sendiri.",
   stage=2, must=["ekstr_uneven"])

_r("R33", "UNEVEN -> teknik tuang",
   "saran",
   "Tuang melingkar konsisten dari tengah ke luar; jangan menuang langsung ke "
   "dinding filter.",
   stage=2, must=["ekstr_uneven"])

_r("R34", "UNEVEN -> cek konsistensi grinder",
   "saran",
   "Periksa konsistensi grinder; campuran fines dan boulder memicu channeling.",
   stage=2, must=["ekstr_uneven"])

# -- KEKUATAN: LEMAH --
_r("R35", "LEMAH -> rapatkan rasio / tambah dosis",
   "saran",
   "Naikkan konsentrasi: rapatkan rasio ke 1:15 (mis. dari 1:17) atau tambah "
   "dosis kopi.",
   stage=2, must=["kuat_lemah"])

_r("R36", "LEMAH AND grind=kasar -> haluskan sedikit",
   "saran",
   "Selain menambah dosis, haluskan gilingan sedikit untuk menaikkan kekuatan "
   "sekaligus ekstraksi.",
   stage=2, must=["kuat_lemah"],
   params=[ParamCondition("grind", "eq", "kasar")])

# -- KEKUATAN: KUAT --
_r("R37", "KUAT -> encerkan rasio / kurangi dosis",
   "saran",
   "Encerkan rasio ke 1:16-1:17 atau kurangi dosis kopi agar tidak terlalu pekat.",
   stage=2, must=["kuat_kuat"])

_r("R38", "KUAT AND grind=halus -> kasarkan sedikit",
   "saran",
   "Pertimbangkan kasarkan gilingan sedikit untuk menurunkan kepekatan sekaligus "
   "mencegah over-extraction.",
   stage=2, must=["kuat_kuat"],
   params=[ParamCondition("grind", "eq", "halus")])


# Indeks bantu
STATUS_INDEX = {s.id: s for s in STATUS}
GEJALA_INDEX = {g.id: g for g in GEJALA}
