"""
SmartFinance AI — Recommendation Engine (Enhanced v2)
Perubahan dari v1:
  - Integrasi financial_label (Boros/Normal/Hemat) dari model ML ke prompt
  - Simple in-memory LRU cache untuk mengurangi panggilan API duplikat
  - Retry dengan exponential backoff
  - Logging terstruktur (menggantikan print)
"""

import os
import sys
import json
import time
import hashlib
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional
from functools import lru_cache

from dotenv import load_dotenv
from groq import Groq

sys.path.append(os.path.dirname(__file__))
from ai_flow_design import (
    get_prompt,
    get_summary_prompt,
    determine_financial_health,
    determine_financial_label_from_savings,
)

load_dotenv()

# ── Logging setup ──────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("smartfinance.engine")

MODEL = "llama-3.3-70b-versatile"
CACHE_MAX_SIZE = 256  # jumlah entri cache maksimum (in-memory)


# ── Dataclasses ────────────────────────────────────────────────────────────
@dataclass
class CategorySummary:
    category: str
    total_amount: float
    transaction_count: int
    top_transactions: str
    percentage_of_income: float


@dataclass
class UserFinancialContext:
    user_id: str
    month: str
    year: int
    total_income: float
    total_expense: float
    categories: list[CategorySummary] = field(default_factory=list)
    financial_label: str = ""   # NEW: diisi dari model ML klasifikasi

    @property
    def savings(self) -> float:
        return self.total_income - self.total_expense

    @property
    def savings_pct(self) -> float:
        return (self.savings / self.total_income * 100) if self.total_income > 0 else 0.0

    @property
    def top_category(self) -> Optional[CategorySummary]:
        return max(self.categories, key=lambda c: c.total_amount) if self.categories else None

    @property
    def bottom_category(self) -> Optional[CategorySummary]:
        return min(self.categories, key=lambda c: c.total_amount) if self.categories else None


@dataclass
class RecommendationResult:
    user_id: str
    month: str
    year: int
    financial_label: str
    summary_recommendation: str
    category_recommendations: dict[str, str]
    financial_health: str
    savings_pct: float
    generated_at: str


# ── Simple In-Memory Cache ─────────────────────────────────────────────────
class SimpleCache:
    """
    Cache LRU sederhana untuk response LLM.
    Key = hash dari prompt, Value = response string.
    Thread-safe untuk penggunaan single-worker.
    """

    def __init__(self, max_size: int = CACHE_MAX_SIZE):
        self._cache: dict[str, str] = {}
        self._order: list[str] = []
        self.max_size = max_size
        self.hits = 0
        self.misses = 0

    def _make_key(self, prompt: str) -> str:
        return hashlib.sha256(prompt.encode()).hexdigest()[:16]

    def get(self, prompt: str) -> Optional[str]:
        key = self._make_key(prompt)
        if key in self._cache:
            # Move to end (most recently used)
            self._order.remove(key)
            self._order.append(key)
            self.hits += 1
            logger.debug(f"Cache HIT (key={key})")
            return self._cache[key]
        self.misses += 1
        return None

    def set(self, prompt: str, response: str) -> None:
        key = self._make_key(prompt)
        if key in self._cache:
            self._order.remove(key)
        elif len(self._cache) >= self.max_size:
            # Evict LRU
            evict_key = self._order.pop(0)
            del self._cache[evict_key]
            logger.debug(f"Cache evicted key={evict_key}")
        self._cache[key] = response
        self._order.append(key)

    def stats(self) -> dict:
        total = self.hits + self.misses
        return {
            "size": len(self._cache),
            "max_size": self.max_size,
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": round(self.hits / total * 100, 1) if total > 0 else 0,
        }

    def clear(self) -> None:
        self._cache.clear()
        self._order.clear()
        self.hits = 0
        self.misses = 0


# ── Main Engine ────────────────────────────────────────────────────────────
class AIRecommendationEngine:
    """Engine rekomendasi keuangan berbasis Groq API dengan caching dan label-aware prompting."""

    def __init__(self):
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise ValueError("GROQ_API_KEY tidak ditemukan di .env")
        self.client = Groq(api_key=api_key)
        self.model = MODEL
        self.cache = SimpleCache()
        logger.info(f"AI Engine diinisialisasi dengan model: {self.model}")

    def _call_groq(self, prompt: str, max_retries: int = 3) -> str:
        """
        Panggil Groq API dengan:
        - Cache check sebelum request
        - Retry exponential backoff
        - Logging setiap langkah
        """
        # Cek cache terlebih dahulu
        cached = self.cache.get(prompt)
        if cached:
            logger.info("Menggunakan respons dari cache")
            return cached

        for attempt in range(max_retries):
            try:
                logger.info(f"Memanggil Groq API (attempt {attempt + 1}/{max_retries})")
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.7,
                    max_tokens=512,
                )
                result = response.choices[0].message.content

                # Simpan ke cache
                self.cache.set(prompt, result)
                logger.info("Respons berhasil diterima dan di-cache")
                return result

            except Exception as e:
                wait = 2 ** attempt
                logger.warning(f"Groq API error (attempt {attempt + 1}): {e}. Retry in {wait}s")
                if attempt < max_retries - 1:
                    time.sleep(wait)

        logger.error("Semua retry gagal, mengembalikan pesan fallback")
        return "Rekomendasi tidak tersedia saat ini. Silakan coba lagi nanti."

    def generate_category_recommendation(
        self,
        context: UserFinancialContext,
        category: CategorySummary,
    ) -> str:
        """Generate rekomendasi untuk satu kategori, dengan label ML sebagai konteks."""
        prompt_context = {
            "total_income": context.total_income,
            "category_total": category.total_amount,
            "category_pct": category.percentage_of_income,
            "top_transactions": category.top_transactions,
        }
        # Gunakan financial_label dari context (dari model ML)
        financial_label = context.financial_label or determine_financial_label_from_savings(context.savings_pct)
        prompt = get_prompt(category.category, prompt_context, financial_label=financial_label)
        return self._call_groq(prompt)

    def generate_summary_recommendation(self, context: UserFinancialContext) -> str:
        """Generate ringkasan bulanan dengan label ML sebagai konteks."""
        top = context.top_category
        bottom = context.bottom_category

        summary_context = {
            "month": context.month,
            "year": context.year,
            "total_income": context.total_income,
            "total_expense": context.total_expense,
            "savings": context.savings,
            "savings_pct": context.savings_pct,
            "top_category": top.category.replace("_", " ").title() if top else "-",
            "top_category_amount": top.total_amount if top else 0,
            "bottom_category": bottom.category.replace("_", " ").title() if bottom else "-",
            "bottom_category_amount": bottom.total_amount if bottom else 0,
            "financial_health": determine_financial_health(context.savings_pct),
        }

        financial_label = context.financial_label or determine_financial_label_from_savings(context.savings_pct)
        prompt = get_summary_prompt(summary_context, financial_label=financial_label)
        return self._call_groq(prompt)

    def process_user(self, context: UserFinancialContext) -> RecommendationResult:
        """
        Proses lengkap untuk satu pengguna:
        1. Generate rekomendasi per kategori
        2. Generate ringkasan bulanan
        3. Return RecommendationResult
        """
        financial_label = context.financial_label or determine_financial_label_from_savings(context.savings_pct)
        logger.info(f"Memproses user {context.user_id} | Label: {financial_label} | Savings: {context.savings_pct:.1f}%")

        category_recommendations = {}
        for cat in context.categories:
            logger.info(f"  → Kategori: {cat.category}")
            rec = self.generate_category_recommendation(context, cat)
            category_recommendations[cat.category] = rec

        summary = self.generate_summary_recommendation(context)

        logger.info(f"Cache stats: {self.cache.stats()}")

        return RecommendationResult(
            user_id=context.user_id,
            month=context.month,
            year=context.year,
            financial_label=financial_label,
            summary_recommendation=summary,
            category_recommendations=category_recommendations,
            financial_health=determine_financial_health(context.savings_pct),
            savings_pct=round(context.savings_pct, 1),
            generated_at=datetime.now().isoformat(),
        )

    def get_cache_stats(self) -> dict:
        return self.cache.stats()

    def clear_cache(self) -> None:
        self.cache.clear()
        logger.info("Cache dibersihkan")


# ── Helper: build context dari dict (untuk integrasi FastAPI) ──────────────
def build_context_from_dict(data: dict) -> UserFinancialContext:
    """Konversi dict request menjadi UserFinancialContext."""
    categories = [
        CategorySummary(**cat) for cat in data.get("categories", [])
    ]
    return UserFinancialContext(
        user_id=data["user_id"],
        month=data["month"],
        year=data["year"],
        total_income=data["total_income"],
        total_expense=data["total_expense"],
        categories=categories,
        financial_label=data.get("financial_label", ""),  # NEW field
    )


if __name__ == "__main__":
    engine = AIRecommendationEngine()

    ctx = UserFinancialContext(
        user_id="TEST001",
        month="Mei",
        year=2026,
        total_income=6_000_000,
        total_expense=5_200_000,
        financial_label="Boros",
        categories=[
            CategorySummary(
                category="makanan_minuman",
                total_amount=2_500_000,
                transaction_count=30,
                top_transactions="GoFood Rp 400.000, GrabFood Rp 350.000, Kopi Kenangan Rp 200.000",
                percentage_of_income=41.7,
            ),
            CategorySummary(
                category="hiburan",
                total_amount=900_000,
                transaction_count=12,
                top_transactions="Netflix Rp 186.000, Bioskop Rp 250.000, Steam Rp 450.000",
                percentage_of_income=15.0,
            ),
        ],
    )

    result = engine.process_user(ctx)
    print(f"\n=== HASIL ===")
    print(f"Label     : {result.financial_label}")
    print(f"Kesehatan : {result.financial_health}")
    print(f"Tabungan  : {result.savings_pct:.1f}%")
    print(f"\nRingkasan:\n{result.summary_recommendation}")
    print(f"\nCache: {engine.get_cache_stats()}")
