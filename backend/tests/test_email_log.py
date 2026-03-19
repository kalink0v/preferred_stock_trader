"""
Tests for Phase 1, Step 1.3: EmailLog model and admin email-log endpoints.

Covers:
  - EmailLog model has all expected columns and indexes
  - EmailLog is registered in the models __init__.py
  - Admin endpoint Pydantic response schemas have correct fields
  - Alembic migration file is syntactically valid
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from models.email_log import EmailLog
from database import Base


class TestEmailLogModel:
    """Verify the EmailLog ORM model is correctly defined."""

    def test_model_has_expected_columns(self) -> None:
        columns = {c.name for c in EmailLog.__table__.columns}
        expected = {
            "id",
            "user_id",
            "email_type",
            "event_id",
            "subject",
            "provider_message_id",
            "status",
            "error_message",
            "created_at",
        }
        assert expected == columns

    def test_table_name(self) -> None:
        assert EmailLog.__tablename__ == "email_logs"

    def test_primary_key_is_id(self) -> None:
        pk_cols = [c.name for c in EmailLog.__table__.primary_key.columns]
        assert pk_cols == ["id"]

    def test_id_is_autoincrement(self) -> None:
        col = EmailLog.__table__.columns["id"]
        assert col.autoincrement is True or col.autoincrement == "auto"

    def test_user_id_is_not_nullable(self) -> None:
        col = EmailLog.__table__.columns["user_id"]
        assert col.nullable is False

    def test_email_type_has_max_length_30(self) -> None:
        col = EmailLog.__table__.columns["email_type"]
        assert col.type.length == 30

    def test_event_id_is_nullable(self) -> None:
        col = EmailLog.__table__.columns["event_id"]
        assert col.nullable is True

    def test_status_not_nullable(self) -> None:
        col = EmailLog.__table__.columns["status"]
        assert col.nullable is False

    def test_error_message_is_nullable(self) -> None:
        col = EmailLog.__table__.columns["error_message"]
        assert col.nullable is True

    def test_created_at_has_server_default(self) -> None:
        col = EmailLog.__table__.columns["created_at"]
        assert col.server_default is not None

    def test_indexes_exist(self) -> None:
        index_names = {idx.name for idx in EmailLog.__table__.indexes}
        assert "ix_email_logs_dedup" in index_names
        assert "ix_email_logs_user_date" in index_names
        assert "ix_email_logs_status" in index_names

    def test_dedup_index_columns(self) -> None:
        dedup_idx = next(
            idx for idx in EmailLog.__table__.indexes if idx.name == "ix_email_logs_dedup"
        )
        col_names = [c.name for c in dedup_idx.columns]
        assert col_names == ["user_id", "email_type", "event_id"]


class TestEmailLogRegisteredInModels:
    """Verify EmailLog is importable from the models package."""

    def test_importable_from_models_package(self) -> None:
        from models import EmailLog as ImportedEmailLog
        assert ImportedEmailLog is EmailLog

    def test_in_all_exports(self) -> None:
        import models
        assert "EmailLog" in models.__all__

    def test_registered_in_base_metadata(self) -> None:
        assert "email_logs" in Base.metadata.tables


class TestAdminEmailLogResponseSchemas:
    """Verify the Pydantic response models for admin email-log endpoints."""

    def test_email_log_item_schema_has_fields(self) -> None:
        from routers.admin import EmailLogItem
        expected_fields = {
            "id", "user_id", "email_type", "event_id", "subject",
            "provider_message_id", "status", "error_message", "created_at",
        }
        assert expected_fields == set(EmailLogItem.model_fields.keys())

    def test_email_log_list_response_schema(self) -> None:
        from routers.admin import EmailLogListResponse
        expected_fields = {"items", "total", "page", "page_size"}
        assert expected_fields == set(EmailLogListResponse.model_fields.keys())

    def test_email_log_stats_response_schema(self) -> None:
        from routers.admin import EmailLogStatsResponse
        expected_fields = {"total_sent", "total_failed", "total_skipped", "by_type"}
        assert expected_fields == set(EmailLogStatsResponse.model_fields.keys())

    def test_email_log_item_can_be_instantiated(self) -> None:
        from routers.admin import EmailLogItem
        item = EmailLogItem(
            id=1,
            user_id=42,
            email_type="welcome",
            event_id=None,
            subject="Welcome!",
            provider_message_id="msg_abc",
            status="sent",
            error_message=None,
            created_at="2026-03-19T10:00:00+00:00",
        )
        assert item.id == 1
        assert item.email_type == "welcome"
        assert item.status == "sent"

    def test_email_log_stats_can_be_instantiated(self) -> None:
        from routers.admin import EmailLogStatsResponse
        stats = EmailLogStatsResponse(
            total_sent=100,
            total_failed=5,
            total_skipped=10,
            by_type={"welcome": 50, "news_alert": 45, "sec_alert": 10, "price_alert": 10},
        )
        assert stats.total_sent == 100
        assert stats.by_type["welcome"] == 50


class TestAlembicMigrationFile:
    """Verify the email_logs migration file is syntactically valid."""

    def _load_migration(self):
        """Load the migration file directly as a module via importlib.util."""
        import importlib.util
        from pathlib import Path

        migration_path = (
            Path(__file__).resolve().parent.parent
            / "alembic"
            / "versions"
            / "a1b2c3d4e5f6_add_email_logs_table.py"
        )
        spec = importlib.util.spec_from_file_location("email_logs_migration", migration_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_migration_file_exists_and_parses(self) -> None:
        mod = self._load_migration()
        assert hasattr(mod, "upgrade")
        assert hasattr(mod, "downgrade")
        assert mod.revision == "a1b2c3d4e5f6"
        assert mod.down_revision == "4578bc2be12d"

    def test_migration_has_callable_upgrade_and_downgrade(self) -> None:
        mod = self._load_migration()
        assert callable(mod.upgrade)
        assert callable(mod.downgrade)
