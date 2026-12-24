"""Launcher social tables under Alembic instead of create_all (EOS security pass).

Creates ``launcher_friends``, ``launcher_presence``, ``launcher_chat``,
``launcher_invites``, ``launcher_parties``, ``launcher_party_members`` and
``launcher_lan``. Each table is guarded with ``inspect.has_table`` so the migration is
safe on an existing database (where the old lazy ``create_all`` already made the tables),
on a fresh database, and when run twice. The single head before this was
``0081_listing_price``.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0082_launcher_social"
down_revision = "0081_listing_price"
branch_labels = None
depends_on = None


def _has_table(bind, name: str) -> bool:
    try:
        return inspect(bind).has_table(name)
    except Exception:
        return False


def _has_index(bind, table: str, name: str) -> bool:
    try:
        return any(row.get("name") == name for row in inspect(bind).get_indexes(table))
    except Exception:
        return False


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_table(bind, "launcher_friends"):
        op.create_table(
            "launcher_friends",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("requester_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("addressee_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("status", sa.String(16), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("requester_id", "addressee_id", name="uq_launcher_friend_pair"),
        )
        op.create_index("ix_launcher_friends_requester_id", "launcher_friends", ["requester_id"])
        op.create_index("ix_launcher_friends_addressee_id", "launcher_friends", ["addressee_id"])
    else:
        if not _has_index(bind, "launcher_friends", "ix_launcher_friends_requester_id"):
            op.create_index("ix_launcher_friends_requester_id", "launcher_friends", ["requester_id"])
        if not _has_index(bind, "launcher_friends", "ix_launcher_friends_addressee_id"):
            op.create_index("ix_launcher_friends_addressee_id", "launcher_friends", ["addressee_id"])

    if not _has_table(bind, "launcher_presence"):
        op.create_table(
            "launcher_presence",
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("status", sa.String(16), nullable=False),
            sa.Column("game_title", sa.String(160), nullable=False),
            sa.Column("appid", sa.Integer(), nullable=False),
            sa.Column("slug", sa.String(160), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )

    if not _has_table(bind, "launcher_chat"):
        op.create_table(
            "launcher_chat",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("sender_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("recipient_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_launcher_chat_sender_id", "launcher_chat", ["sender_id"])
        op.create_index("ix_launcher_chat_recipient_id", "launcher_chat", ["recipient_id"])
    else:
        if not _has_index(bind, "launcher_chat", "ix_launcher_chat_sender_id"):
            op.create_index("ix_launcher_chat_sender_id", "launcher_chat", ["sender_id"])
        if not _has_index(bind, "launcher_chat", "ix_launcher_chat_recipient_id"):
            op.create_index("ix_launcher_chat_recipient_id", "launcher_chat", ["recipient_id"])

    if not _has_table(bind, "launcher_invites"):
        op.create_table(
            "launcher_invites",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("from_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("to_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("listing_id", sa.Integer(), nullable=False),
            sa.Column("appid", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("room_code", sa.String(12), nullable=False),
            sa.Column("status", sa.String(16), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_launcher_invites_from_user_id", "launcher_invites", ["from_user_id"])
        op.create_index("ix_launcher_invites_to_user_id", "launcher_invites", ["to_user_id"])
    else:
        if not _has_index(bind, "launcher_invites", "ix_launcher_invites_from_user_id"):
            op.create_index("ix_launcher_invites_from_user_id", "launcher_invites", ["from_user_id"])
        if not _has_index(bind, "launcher_invites", "ix_launcher_invites_to_user_id"):
            op.create_index("ix_launcher_invites_to_user_id", "launcher_invites", ["to_user_id"])

    if not _has_table(bind, "launcher_parties"):
        op.create_table(
            "launcher_parties",
            sa.Column("code", sa.String(12), primary_key=True),
            sa.Column("host_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("appid", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("listing_id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )

    if not _has_table(bind, "launcher_party_members"):
        op.create_table(
            "launcher_party_members",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("party_code", sa.String(12), sa.ForeignKey("launcher_parties.code", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("party_code", "user_id", name="uq_launcher_party_member"),
        )
        op.create_index("ix_launcher_party_members_party_code", "launcher_party_members", ["party_code"])
    else:
        if not _has_index(bind, "launcher_party_members", "ix_launcher_party_members_party_code"):
            op.create_index("ix_launcher_party_members_party_code", "launcher_party_members", ["party_code"])

    if not _has_table(bind, "launcher_lan"):
        op.create_table(
            "launcher_lan",
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("network_id", sa.String(32), nullable=False),
            sa.Column("ip", sa.String(64), nullable=False),
            sa.Column("cidr", sa.String(64), nullable=False),
            sa.Column("broadcast", sa.String(64), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    for table in (
        "launcher_party_members",
        "launcher_parties",
        "launcher_invites",
        "launcher_chat",
        "launcher_presence",
        "launcher_friends",
        "launcher_lan",
    ):
        if _has_table(bind, table):
            op.drop_table(table)
