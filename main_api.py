"""
SmartFinance AI — FastAPI Server (Enhanced v2)
Port: 8001

Perubahan dari v1:
  - API key authentication (header X-API-Key)
  - Rate limiting per IP (in-memory, 60 req/menit)
  - Input validation ketat (range, logika bisnis)
  - financial_label diintegrasikan ke semua endpoint rekomendasi
  - Endpoint baru: GET /cache/stats, DELETE /cache
  - Logging terstruktur
  - CORS dikonfigurasi lebih aman

Jalankan:
  uvicorn main_api:app --reload --port 8001

Dokumentasi API: http://localhost:8001/docs
"""

import os
import sys
import time
import logging
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security.api_key import APIKeyHeader
from pydantic import BaseModel, Field, field_validator, model_validator

sys.path.append(os.path.dirname(__file__))

from ai_flow_design import determine_financial_health, get_summary_prompt
from recommendation_engine import (
    AIRecommendationEngine,
    UserFinancialContext,
    CategorySummary,
    build_context_from_dict,
)

load_dotenv()

# ── Logging ────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("smartfinance.api")

# ── Config ─────────────────────────────────────────────────────────────────
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*").split(",")
API_KEY = os.getenv("SMARTFINANCE_API_KEY", "")           # kosong = auth nonaktif (dev mode)
RATE_LIMIT = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))

VALID_FINANCIAL_LABELS = {"Boros", "Normal", "Hemat", ""}
VALID_MONTHS = {
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
}
VALID_CATEGORIES = {
    "makanan_minuman", "transportasi", "hiburan", "belanja_online",
    "tagihan_utilitas", "kesehatan", "pendidikan", "tabungan_investasi", "lainnya",
}

# ── Rate Limiter (in-memory per IP) ────────────────────────────────────────
_rate_store: dict[str, list[float]] = defaultdict(list)


def check_rate_limit(request: Request) -> None:
    """Izinkan maks RATE_LIMIT request per menit per IP."""
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    window = 60.0

    timestamps = _rate_store[ip]
    # Hapus request di luar window
    _rate_store[ip] = [t for t in timestamps if now - t < window]

    if len(_rate_store[ip]) >= RATE_LIMIT:
        logger.warning(f"Rate limit hit: {ip}")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Terlalu banyak request. Batas: {RATE_LIMIT} request/menit.",
            headers={"Retry-After": "60"},
        )
    _rate_store[ip].append(now)


# ── API Key Auth ───────────────────────────────────────────────────────────
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def verify_api_key(api_key: Optional[str] = Depends(api_key_header)) -> None:
    """Verifikasi API key. Jika SMARTFINANCE_API_KEY tidak di-set, auth dinonaktifkan (dev mode)."""
    if not API_KEY:
        return  # Dev mode — tidak perlu auth
    if api_key != API_KEY:
        logger.warning("Unauthorized request — API key tidak valid")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key tidak valid. Set header X-API-Key.",
        )


# ── Lifespan ────────────────────────────────────────────────────────────────
engine: Optional[AIRecommendationEngine] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global engine
    try:
        engine = AIRecommendationEngine()
        logger.info("AI Engine siap")
    except ValueError as e:
        logger.error(f"AI Engine gagal diinisialisasi: {e}")
    yield
    engine = None
    logger.info("AI Engine shutdown")


# ── App ────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="SmartFinance AI — Recommendation API v2",
    description=(
        "API rekomendasi keuangan personal berbasis AI untuk SmartFinance.\n\n"
        "**Auth**: Set header `X-API-Key` jika `SMARTFINANCE_API_KEY` di-set di `.env`.\n\n"
        "Coding Camp 2026 DBS Foundation — Team CC26-PSU170"
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)


# ── Pydantic Models ─────────────────────────────────────────────────────────
class CategorySummaryRequest(BaseModel):
    model_config = {
        "json_schema_extra": {
            "example": {
                "category": "makanan_minuman",
                "total_amount": 2000000,
                "transaction_count": 25,
                "top_transactions": "GoFood Rp 300.000, GrabFood Rp 250.000",
                "percentage_of_income": 40.0,
            }
        }
    }

    category: str
    total_amount: float = Field(..., ge=0, description="Total pengeluaran kategori (≥0)")
    transaction_count: int = Field(..., ge=0, description="Jumlah transaksi (≥0)")
    top_transactions: str = Field(..., min_length=1, max_length=500)
    percentage_of_income: float = Field(..., ge=0, le=200, description="Persentase dari pemasukan (0–200%)")

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str) -> str:
        if v not in VALID_CATEGORIES:
            raise ValueError(
                f"Kategori '{v}' tidak valid. Pilih dari: {sorted(VALID_CATEGORIES)}"
            )
        return v


class FinancialContextRequest(BaseModel):
    model_config = {
        "json_schema_extra": {
            "example": {
                "user_id": "USR001",
                "month": "Juni",
                "year": 2025,
                "total_income": 5000000,
                "total_expense": 4300000,
                "financial_label": "Normal",
                "categories": [],
            }
        }
    }

    user_id: str = Field(..., min_length=1, max_length=50)
    month: str
    year: int = Field(..., ge=2020, le=2100)
    total_income: float = Field(..., gt=0, description="Pemasukan harus lebih dari 0")
    total_expense: float = Field(..., ge=0, description="Pengeluaran tidak boleh negatif")
    financial_label: str = Field(
        default="",
        description="Label dari model ML klasifikasi: 'Boros', 'Normal', 'Hemat', atau kosong",
    )
    categories: list[CategorySummaryRequest] = Field(default_factory=list)

    @field_validator("month")
    @classmethod
    def validate_month(cls, v: str) -> str:
        if v not in VALID_MONTHS:
            raise ValueError(f"Bulan '{v}' tidak valid. Gunakan nama bulan Indonesia.")
        return v

    @field_validator("financial_label")
    @classmethod
    def validate_label(cls, v: str) -> str:
        if v not in VALID_FINANCIAL_LABELS:
            raise ValueError(
                f"financial_label '{v}' tidak valid. Gunakan: 'Boros', 'Normal', 'Hemat', atau kosong."
            )
        return v

    @model_validator(mode="after")
    def validate_expense_not_exceed_income_too_much(self) -> "FinancialContextRequest":
        # Izinkan defisit maks 2x income (kasus ekstrem)
        if self.total_expense > self.total_income * 2:
            raise ValueError(
                "total_expense melebihi 2x total_income. Periksa kembali data input."
            )
        return self


class CategoryRecommendationRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=50)
    total_income: float = Field(..., gt=0)
    financial_label: str = Field(default="")
    category: CategorySummaryRequest

    @field_validator("financial_label")
    @classmethod
    def validate_label(cls, v: str) -> str:
        if v not in VALID_FINANCIAL_LABELS:
            raise ValueError(f"financial_label tidak valid: {v}")
        return v


class SummaryRecommendationRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=50)
    month: str
    year: int = Field(..., ge=2020, le=2100)
    total_income: float = Field(..., gt=0)
    total_expense: float = Field(..., ge=0)
    top_category_name: str
    top_category_amount: float = Field(..., ge=0)
    bottom_category_name: str
    bottom_category_amount: float = Field(..., ge=0)
    financial_label: str = Field(default="")

    @field_validator("month")
    @classmethod
    def validate_month(cls, v: str) -> str:
        if v not in VALID_MONTHS:
            raise ValueError(f"Bulan '{v}' tidak valid.")
        return v

    @field_validator("financial_label")
    @classmethod
    def validate_label(cls, v: str) -> str:
        if v not in VALID_FINANCIAL_LABELS:
            raise ValueError(f"financial_label tidak valid: {v}")
        return v


# ── Response Models ─────────────────────────────────────────────────────────
class RecommendationResponse(BaseModel):
    user_id: str
    month: str
    year: int
    financial_label: str
    financial_health: str
    savings_pct: float
    summary_recommendation: str
    category_recommendations: dict[str, str]
    generated_at: str


class SingleRecommendationResponse(BaseModel):
    user_id: str
    category: str
    financial_label: str
    recommendation: str
    generated_at: str


class SummaryRecommendationResponse(BaseModel):
    user_id: str
    month: str
    year: int
    financial_label: str
    financial_health: str
    savings_pct: float
    recommendation: str
    generated_at: str


class HealthResponse(BaseModel):
    status: str
    ai_engine_ready: bool
    auth_enabled: bool
    rate_limit_per_minute: int
    timestamp: str
    version: str


class CacheStatsResponse(BaseModel):
    size: int
    max_size: int
    hits: int
    misses: int
    hit_rate: float


# ── Dependency shortcut ────────────────────────────────────────────────────
def get_engine() -> AIRecommendationEngine:
    if not engine:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI Engine belum siap. Periksa konfigurasi GROQ_API_KEY.",
        )
    return engine


# ── Endpoints ──────────────────────────────────────────────────────────────
@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Monitoring"],
    summary="Cek status API",
)
async def health_check():
    return HealthResponse(
        status="ok",
        ai_engine_ready=engine is not None,
        auth_enabled=bool(API_KEY),
        rate_limit_per_minute=RATE_LIMIT,
        timestamp=datetime.now().isoformat(),
        version="2.0.0",
    )


@app.get(
    "/cache/stats",
    response_model=CacheStatsResponse,
    tags=["Monitoring"],
    summary="Statistik cache LLM",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
)
async def cache_stats(eng: AIRecommendationEngine = Depends(get_engine)):
    return eng.get_cache_stats()


@app.delete(
    "/cache",
    tags=["Monitoring"],
    summary="Bersihkan cache LLM",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
)
async def clear_cache(eng: AIRecommendationEngine = Depends(get_engine)):
    eng.clear_cache()
    return {"message": "Cache berhasil dibersihkan", "timestamp": datetime.now().isoformat()}


@app.post(
    "/recommendations",
    response_model=RecommendationResponse,
    tags=["Rekomendasi"],
    summary="Rekomendasi lengkap semua kategori + ringkasan",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
)
async def get_full_recommendations(
    request: FinancialContextRequest,
    eng: AIRecommendationEngine = Depends(get_engine),
):
    """
    Rekomendasi keuangan lengkap per pengguna.

    Field `financial_label` (opsional) dapat diisi dengan output dari endpoint
    `/classify` di port 8002 untuk rekomendasi yang lebih personal.
    """
    context = build_context_from_dict(request.model_dump())
    try:
        result = eng.process_user(context)
        return RecommendationResponse(
            user_id=result.user_id,
            month=result.month,
            year=result.year,
            financial_label=result.financial_label,
            financial_health=result.financial_health,
            savings_pct=result.savings_pct,
            summary_recommendation=result.summary_recommendation,
            category_recommendations=result.category_recommendations,
            generated_at=result.generated_at,
        )
    except Exception as e:
        logger.error(f"Error saat memproses rekomendasi: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post(
    "/recommendations/category",
    response_model=SingleRecommendationResponse,
    tags=["Rekomendasi"],
    summary="Rekomendasi untuk satu kategori",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
)
async def get_category_recommendation(
    request: CategoryRecommendationRequest,
    eng: AIRecommendationEngine = Depends(get_engine),
):
    """Rekomendasi untuk satu kategori — dipanggil saat pengguna klik detail kategori."""
    dummy_context = UserFinancialContext(
        user_id=request.user_id,
        month="",
        year=0,
        total_income=request.total_income,
        total_expense=0,
        financial_label=request.financial_label,
    )
    cat = CategorySummary(**request.category.model_dump())
    try:
        recommendation = eng.generate_category_recommendation(dummy_context, cat)
        return SingleRecommendationResponse(
            user_id=request.user_id,
            category=request.category.category,
            financial_label=request.financial_label,
            recommendation=recommendation,
            generated_at=datetime.now().isoformat(),
        )
    except Exception as e:
        logger.error(f"Error kategori: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post(
    "/recommendations/summary",
    response_model=SummaryRecommendationResponse,
    tags=["Rekomendasi"],
    summary="Ringkasan rekomendasi bulanan untuk dashboard",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)],
)
async def get_summary_recommendation(
    request: SummaryRecommendationRequest,
    eng: AIRecommendationEngine = Depends(get_engine),
):
    """Ringkasan rekomendasi — ditampilkan di halaman utama dashboard."""
    savings = request.total_income - request.total_expense
    savings_pct = (savings / request.total_income * 100) if request.total_income > 0 else 0

    summary_context = {
        "month": request.month,
        "year": request.year,
        "total_income": request.total_income,
        "total_expense": request.total_expense,
        "savings": savings,
        "savings_pct": savings_pct,
        "top_category": request.top_category_name,
        "top_category_amount": request.top_category_amount,
        "bottom_category": request.bottom_category_name,
        "bottom_category_amount": request.bottom_category_amount,
        "financial_health": determine_financial_health(savings_pct),
    }
    prompt = get_summary_prompt(summary_context, financial_label=request.financial_label)
    try:
        recommendation = eng._call_groq(prompt)
        return SummaryRecommendationResponse(
            user_id=request.user_id,
            month=request.month,
            year=request.year,
            financial_label=request.financial_label,
            financial_health=determine_financial_health(savings_pct),
            savings_pct=round(savings_pct, 1),
            recommendation=recommendation,
            generated_at=datetime.now().isoformat(),
        )
    except Exception as e:
        logger.error(f"Error summary: {e}")
        raise HTTPException(status_code=500, detail=str(e))
