"""Complete the food category catalog without deleting historical categories.

Revision ID: 0002
Revises: 0001
"""

from datetime import datetime, timezone
from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

REQUIRED_CATEGORIES = (
    'Cooked meals', 'Rice', 'Bread', 'Fruits', 'Vegetables',
    'Packaged food', 'Bakery', 'Dairy', 'Beverages', 'Other',
)


def upgrade():
    categories = sa.table(
        'food_categories', sa.column('id', sa.String()),
        sa.column('name', sa.String()), sa.column('is_active', sa.Boolean()),
        sa.column('created_at', sa.DateTime(timezone=True)),
    )
    connection = op.get_bind()
    existing = set(connection.execute(sa.select(categories.c.name)).scalars())
    missing = [
        {'id': str(uuid4()), 'name': name, 'is_active': True,
         'created_at': datetime.now(timezone.utc)}
        for name in REQUIRED_CATEGORIES if name not in existing
    ]
    if missing:
        op.bulk_insert(categories, missing)
    # Preserve names referenced by existing donations while replacing combined
    # seed categories with the requested specific discovery choices.
    connection.execute(
        categories.update().where(
            categories.c.name.in_(('Fruits and vegetables', 'Grains and pulses'))
        ).values(is_active=False)
    )


def downgrade():
    # Data-only additive migration: removing catalog rows could orphan donations
    # created after upgrade. Retain data when rolling back application code.
    pass
