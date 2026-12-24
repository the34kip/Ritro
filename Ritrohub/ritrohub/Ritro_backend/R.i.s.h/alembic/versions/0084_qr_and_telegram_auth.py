"""Telegram phone links + QR sign-in requests + OTP delivery channel.

Creates ``telegram_phone_links`` and ``login_qr_requests`` and adds ``channel`` to
``phone_otps``. Inspect-guarded like 0083 so it is safe on an existing database.
Single head before this: 0083_launcher_licenses.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0084_qr_and_telegram_auth"
down_revision = "0083_launcher_licenses"
branch_labels = None
depends_on = None


def _has_table(bind, name: str) -> bool:
    try:
        return inspect(bind).has_table(name)
    except Exception:
        return False


def _has_column(bind, table: str, column: str) -> bool:
    try:
        return any(c.get("name") == column for c in inspect(bind).get_columns(table))
    except Exception:
        return False


def _has_index(bind, table: str, name: str) -> bool:
    try:
        return any(row.get("name") == name for row in inspect(bind).get_indexes(table))
    except Exception:
        return False


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_table(bind, "telegram_phone_links"):
        op.create_table(
            "telegram_phone_links",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("phone", sa.String(20), nullable=False),
            sa.Column("chat_id", sa.String(32), nullable=False),
            sa.Column("telegram_user_id", sa.String(32), nullable=False, server_default=""),
            sa.Column("username", sa.String(64), nullable=False, server_default=""),
            sa.Column("first_name", sa.String(128), nullable=False, server_default=""),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    for name, cols, unique in (
        ("ix_telegram_phone_links_phone", ["phone"], True),
        ("ix_telegram_phone_links_chat_id", ["chat_id"], True),
        ("ix_telegram_phone_links_user", ["user_id"], False),
    ):
        if not _has_index(bind, "telegram_phone_links", name):
            op.create_index(name, "telegram_phone_links", cols, unique=unique)

    if not _has_table(bind, "login_qr_requests"):
        op.create_table(
            "login_qr_requests",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("token_hash", sa.String(64), nullable=False),
            sa.Column("poll_hash", sa.String(64), nullable=False),
            sa.Column("purpose", sa.String(12), nullable=False, server_default="site"),
            sa.Column("status", sa.String(12), nullable=False, server_default="pending"),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
            sa.Column("chat_id", sa.String(32), nullable=False, server_default=""),
            sa.Column("client_label", sa.String(80), nullable=False, server_default=""),
            sa.Column("origin", sa.String(12), nullable=False, server_default=""),
            sa.Column("ip", sa.String(64), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        )
    for name, cols, unique in (
        ("ix_login_qr_requests_token_hash", ["token_hash"], True),
        ("ix_login_qr_requests_poll_hash", ["poll_hash"], False),
        ("ix_login_qr_requests_status", ["status"], False),
        ("ix_login_qr_requests_user_id", ["user_id"], False),
        ("ix_login_qr_requests_created_at", ["created_at"], False),
        ("ix_login_qr_requests_expires_at", ["expires_at"], False),
        ("ix_login_qr_token_status", ["token_hash", "status"], False),
    ):
        if not _has_index(bind, "login_qr_requests", name):
            op.create_index(name, "login_qr_requests", cols, unique=unique)

    if _has_table(bind, "phone_otps") and not _has_column(bind, "phone_otps", "channel"):
        op.add_column("phone_otps", sa.Column("channel", sa.String(12), nullable=False, server_default="sms"))


def downgrade() -> None:
    bind = op.get_bind()
    if _has_table(bind, "login_qr_requests"):
        op.drop_table("login_qr_requests")
    if _has_table(bind, "telegram_phone_links"):
        op.drop_table("telegram_phone_links")
