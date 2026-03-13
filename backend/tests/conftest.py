from __future__ import annotations

import os


# Keep module imports stable in test runs by seeding required runtime settings.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db")
os.environ.setdefault("JWT_SECRET", "test-jwt-secret")
os.environ.setdefault("FMP_API_KEY", "test-fmp-key")
os.environ.setdefault("FRED_API_KEY", "test-fred-key")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
