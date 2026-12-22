"""R1-lite: drop the tables of everything removed in the strip-down phase.

Forward-only, guarded and irreversible on purpose. This migration is written for a site
that is **not live yet** (RitroHub.ir has never been deployed): there is no production
data to preserve in the removed tables, so no table is recreated on downgrade and no
row is migrated anywhere.

Removed with this migration:

* the creator system — ``projects``, ``releases``, ``project_comments``, ``reports``,
  ``admin_game_assignments``, ``storage_jobs``
* the commerce layer — ``shop_items``, ``inventory_items``, ``market_listings``,
  ``market_trades``, ``trade_offers``, ``charms``, ``user_charms``,
  ``ritro_wallets``, ``ritro_ledger``, ``ritro_economy_settings``,
  ``ritro_economy_treasury``, ``ritro_gift_cards``, ``ritro_gift_card_orders``,
  ``ritro_gift_card_redemptions``, ``sales``, ``wallet_entries``, ``payout_requests``,
  ``ritro_support_orders``, ``donito_payment_verifications``,
  ``ritro_game_boost_orders``, ``sticker_catalog_items``
* the file-hosting/distribution pipeline — ``download_jobs``, ``catalog_source_releases``,
  ``catalog_sources``, ``catalog_games``, ``steam_catalog_games``,
  ``steam_catalog_sync_state``, ``steam_catalog_matches``, ``steam_catalog_p30day_state``
* the social/community leftovers — ``friendships``, ``presences``, ``social_messages``,
  ``game_follows``, ``community_servers``

Every statement is guarded: a table or column that does not exist is skipped, so the
migration runs cleanly both on an existing database and on a fresh install (where
``0001_initial`` already created only the current models and these tables never existed).

Kept: ``users`` (minus the charm column), ``sessions``, ``email_action_tokens``,
``phone_otps``, ``audit_log``, ``admin_email_allowlist``, ``support_tickets``,
``support_ticket_messages``, ``site_content_versions``, ``download_listings``,
``download_comments``, ``source_sites``, ``download_favourites``, ``download_views``.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0047_lite_stripdown"
down_revision = "0001_base"
branch_labels = None
depends_on = None

# Children before parents; the guards make the order forgiving either way.
REMOVED_TABLES = (
    "download_jobs",
    "catalog_source_releases",
    "releases",
    "project_comments",
    "reports",
    "admin_game_assignments",
    "storage_jobs",
    "projects",
    "catalog_sources",
    "catalog_games",
    "steam_catalog_matches",
    "steam_catalog_p30day_state",
    "steam_catalog_sync_state",
    "steam_catalog_games",
    "trade_offers",
    "market_trades",
    "market_listings",
    "inventory_items",
    "shop_items",
    "user_charms",
    "charms",
    "ritro_ledger",
    "ritro_wallets",
    "ritro_economy_settings",
    "ritro_economy_treasury",
    "ritro_gift_card_redemptions",
    "ritro_gift_card_orders",
    "ritro_gift_cards",
    "sales",
    "wallet_entries",
    "payout_requests",
    "ritro_support_orders",
    "donito_payment_verifications",
    "ritro_game_boost_orders",
    "sticker_catalog_items",
    "social_messages",
    "presences",
    "friendships",
    "game_follows",
    "community_servers",
)


def _tables(bind) -> set[str]:
    return set(inspect(bind).get_table_names())


def _columns(bind, table: str) -> set[str]:
    try:
        return {column["name"] for column in inspect(bind).get_columns(table)}
    except sa.exc.NoSuchTableError:
        return set()


def upgrade() -> None:
    bind = op.get_bind()
    postgres = bind.dialect.name == "postgresql"
    tables = _tables(bind)
    for name in REMOVED_TABLES:
        if name not in tables:
            continue
        # CASCADE only on PostgreSQL: it also drops a leftover constraint that pointed at
        # an already-removed table. SQLite (development only) has no such clause.
        suffix = " CASCADE" if postgres else ""
        op.execute(sa.text(f'DROP TABLE IF EXISTS "{name}"{suffix}'))

    # The charm column on users went with the commerce layer.
    if "users" in tables and "equipped_charm_ids" in _columns(bind, "users"):
        with op.batch_alter_table("users") as batch:
            batch.drop_column("equipped_charm_ids")


def downgrade() -> None:
    # Intentionally irreversible: the removed features are gone from the code base, so
    # recreating empty tables would only add dead schema. Restore a backup instead.
    pass
