"""
main.py
=======
REST API sistem pakar analisis kualitas ekstraksi kopi (Forward Chaining).

Menjalankan:
    pip install -r requirements.txt
    python database.py          # buat & seed DB (sekali saja)
    uvicorn main:app --reload

Dokumentasi interaktif (Swagger): http://127.0.0.1:8000/docs
"""

from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, APIRouter
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import database as db
from engine import ForwardChainingEngine

ENGINE: Optional[ForwardChainingEngine] = None

# Jalankan migration & seed saat modul pertama kali diload (cold start Vercel)
try:
    db.init_db()
    if not db.is_seeded():
        db.seed_db()
except Exception as _e:
    print(f"[WARN] DB init on startup failed: {_e}")


def build_engine() -> ForwardChainingEngine:
    rules = db.load_rules()
    status_index = {s.id: s for s in db.load_status()}
    return ForwardChainingEngine(rules, status_index)


def get_engine() -> ForwardChainingEngine:
    global ENGINE
    if ENGINE is None:
        ENGINE = build_engine()
    return ENGINE

app = FastAPI(
    title="Sistem Pakar Analisis Kualitas Ekstraksi Kopi",
    description="Forward Chaining, diagnosis 2 sumbu (ekstraksi & kekuatan) untuk V60.",
    version="2.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

api = APIRouter(prefix="/api")

app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)


# ---- skema ----
class ParamsIn(BaseModel):
    grind: Optional[str] = Field(None, description="kasar | sedang | halus")
    temp: Optional[float] = Field(None, description="Suhu air (C)")
    time: Optional[float] = Field(None, description="Waktu total seduh (detik)")


class DiagnosaRequest(BaseModel):
    gejala: List[str] = Field(..., description="Daftar id gejala rasa")
    params: ParamsIn = ParamsIn()

    model_config = {
        "json_schema_extra": {
            "example": {
                "gejala": ["asam_tajam", "hambar", "finish_pendek", "encer"],
                "params": {"grind": "kasar", "temp": 88, "time": 100},
            }
        }
    }


class DiagnosaItem(BaseModel):
    kategori: str
    status_id: str
    label: str
    deskripsi: str


class DiagnosaResponse(BaseModel):
    diagnosa: List[DiagnosaItem]
    konklusif: bool
    saran: List[str]
    fired_rules: List[str]
    working_memory: List[str]
    trace: List[str]
    riwayat_id: int


# ---- endpoint ----
@app.get("/", tags=["frontend"])
def serve_ui():
    return FileResponse("index.html", media_type="text/html")

@api.get("/", tags=["meta"])
def root():
    return {"nama": "Sistem Pakar Ekstraksi Kopi", "metode": "Forward Chaining",
            "versi": "2.0.0", "dokumentasi": "/api/docs"}


@api.get("/gejala", tags=["basis pengetahuan"])
def list_gejala():
    return [{"id": g.id, "nama": g.nama, "kelompok": g.kelompok}
            for g in db.load_gejala()]


@api.get("/status", tags=["basis pengetahuan"])
def list_status():
    return [{"id": s.id, "label": s.label, "deskripsi": s.deskripsi,
             "kategori": s.kategori, "prioritas": s.prioritas}
            for s in db.load_status()]


@api.get("/rules", tags=["basis pengetahuan"])
def list_rules():
    return db.load_rules_raw()


@api.post("/diagnosa", response_model=DiagnosaResponse, tags=["konsultasi"])
def diagnosa(req: DiagnosaRequest):
    eng = get_engine()
    if eng is None:
        raise HTTPException(503, "Engine belum siap.")
    if not req.gejala:
        raise HTTPException(400, "Minimal pilih satu gejala.")

    params: Dict[str, Any] = req.params.model_dump()
    hasil = eng.infer(req.gejala, params)

    diag = [{"kategori": d.kategori, "status_id": d.status_id,
             "label": d.label, "deskripsi": d.deskripsi} for d in hasil.diagnosa]

    rid = db.save_riwayat(
        gejala=req.gejala,
        params={k: v for k, v in params.items() if v is not None},
        diagnosa=[{"kategori": d["kategori"], "status_id": d["status_id"],
                   "label": d["label"]} for d in diag],
        saran=hasil.saran,
        fired_rules=hasil.fired_rules,
    )

    return DiagnosaResponse(
        diagnosa=diag,
        konklusif=hasil.konklusif,
        saran=hasil.saran,
        fired_rules=hasil.fired_rules,
        working_memory=hasil.working_memory,
        trace=hasil.trace,
        riwayat_id=rid,
    )


@api.get("/riwayat", tags=["konsultasi"])
def riwayat(limit: int = 50):
    return db.get_riwayat(limit)


@api.delete("/riwayat", tags=["konsultasi"])
def hapus_riwayat():
    db.clear_riwayat()
    return {"pesan": "Riwayat dikosongkan."}


@api.post("/admin/reseed", tags=["admin"])
def reseed():
    global ENGINE
    db.seed_db(force=True)
    ENGINE = build_engine()
    return {"pesan": "Basis pengetahuan di-reseed.", "jumlah_rule": len(db.load_rules())}


app.include_router(api)
