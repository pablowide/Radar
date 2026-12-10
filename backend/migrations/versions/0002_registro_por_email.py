"""Registro por email con dominio permitido y verificación.

Revision ID: 0002_registro_por_email
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002_registro_por_email"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users") as b:
        b.add_column(sa.Column("email", sa.String(200), nullable=True))
        b.add_column(sa.Column("full_name", sa.String(200), nullable=True))
        b.add_column(sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.false()))
        b.add_column(sa.Column("password_changed_at", sa.DateTime(), nullable=True))
        b.create_unique_constraint("uq_users_email", ["email"])


def downgrade():
    with op.batch_alter_table("users") as b:
        b.drop_constraint("uq_users_email", type_="unique")
        b.drop_column("password_changed_at")
        b.drop_column("email_verified")
        b.drop_column("full_name")
        b.drop_column("email")
