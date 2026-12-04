"""Create the initial OJ's Connect schema.

Revision ID: 0001_initial_schema
Revises:
"""
from alembic import op

from app.database import Base
import app.models  # noqa: F401 - register model metadata

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind())


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
