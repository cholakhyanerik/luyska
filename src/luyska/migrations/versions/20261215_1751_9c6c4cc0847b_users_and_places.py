"""Users and places: user_account, place (LUY-010)

Revision ID: 9c6c4cc0847b
Revises: 331601cc93f7
Create Date: 2026-12-15 17:51:58.129849
"""

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision = "9c6c4cc0847b"
down_revision = "331601cc93f7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_account",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("telegram_id", sa.BigInteger(), nullable=True),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column(
            "language",
            sa.Enum(
                "hy",
                "ru",
                "en",
                name="language",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "plan",
            sa.Enum(
                "free",
                "business",
                name="plan",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("trim(email) <> ''", name=op.f("ck_user_account_email_not_blank")),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_user_account_email_lower_case")),
        sa.CheckConstraint("telegram_id > 0", name=op.f("ck_user_account_telegram_id_positive")),
        sa.CheckConstraint(
            "telegram_id IS NOT NULL OR email IS NOT NULL", name=op.f("ck_user_account_has_sign_in")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_account")),
        sa.UniqueConstraint("email", name=op.f("uq_user_account_email")),
        sa.UniqueConstraint("telegram_id", name=op.f("uq_user_account_telegram_id")),
    )
    op.create_table(
        "place",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=24), nullable=True),
        sa.Column("city_id", sa.Integer(), nullable=False),
        sa.Column("district_id", sa.Integer(), nullable=True),
        sa.Column("street_id", sa.Integer(), nullable=True),
        sa.Column("house", sa.String(length=20), nullable=True),
        sa.Column("power", sa.Boolean(), nullable=False),
        sa.Column("water", sa.Boolean(), nullable=False),
        sa.Column("gas", sa.Boolean(), nullable=False),
        sa.Column("evening", sa.Boolean(), nullable=False),
        sa.Column("morning", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "house IS NULL OR street_id IS NOT NULL", name=op.f("ck_place_house_needs_street")
        ),
        sa.CheckConstraint("power OR water OR gas", name=op.f("ck_place_follows_a_utility")),
        sa.ForeignKeyConstraint(["city_id"], ["city.id"], name=op.f("fk_place_city_id_city")),
        sa.ForeignKeyConstraint(
            ["district_id"], ["district.id"], name=op.f("fk_place_district_id_district")
        ),
        sa.ForeignKeyConstraint(
            ["street_id"], ["street.id"], name=op.f("fk_place_street_id_street")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_account.id"],
            name=op.f("fk_place_user_id_user_account"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_place")),
    )
    with op.batch_alter_table("place", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_place_city_id"), ["city_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_place_district_id"), ["district_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_place_street_id"), ["street_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_place_user_id"), ["user_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("place", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_place_user_id"))
        batch_op.drop_index(batch_op.f("ix_place_street_id"))
        batch_op.drop_index(batch_op.f("ix_place_district_id"))
        batch_op.drop_index(batch_op.f("ix_place_city_id"))

    op.drop_table("place")
    op.drop_table("user_account")
