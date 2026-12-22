"""RitroHub fresh baseline: creates today's schema in one step.

The old R1 migrations (0001..0046) described a schema the lite project no longer has and
were never applied to a live database; they are out of the tree. Everything the site needs
comes from the models, so this baseline creates them once and the later guarded migrations
(0047..0061) find everything already in place on a fresh database.
"""
from alembic import op
from app.db.base import Base
import app.models  # noqa: F401

revision = "0001_base"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    pass
