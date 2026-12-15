"""Outages: outage, outage_target (LUY-009)

Revision ID: 331601cc93f7
Revises: 3e918574691e
Create Date: 2026-12-15 16:15:25.910308
"""

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision = "331601cc93f7"
down_revision = "3e918574691e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "outage",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "utility",
            sa.Enum(
                "power",
                "water",
                "gas",
                name="utility",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "kind",
            sa.Enum(
                "planned",
                "emergency",
                name="outagekind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_url", sa.String(length=2048), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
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
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("trim(raw_text) <> ''", name=op.f("ck_outage_raw_text_not_blank")),
        sa.CheckConstraint(
            "substr(source_url, 1, 8) = 'https://' OR substr(source_url, 1, 7) = 'http://'",
            name=op.f("ck_outage_source_url_http"),
        ),
        sa.CheckConstraint(
            "ends_at IS NULL OR ends_at > starts_at", name=op.f("ck_outage_ends_after_start")
        ),
        sa.CheckConstraint("length(content_hash) = 64", name=op.f("ck_outage_content_hash_length")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outage")),
        sa.UniqueConstraint("content_hash", name=op.f("uq_outage_content_hash")),
    )
    with op.batch_alter_table("outage", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_outage_ends_at"), ["ends_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_outage_starts_at"), ["starts_at"], unique=False)

    op.create_table(
        "outage_target",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("outage_id", sa.Integer(), nullable=False),
        sa.Column("city_id", sa.Integer(), nullable=False),
        sa.Column("district_id", sa.Integer(), nullable=True),
        sa.Column("street_id", sa.Integer(), nullable=True),
        sa.Column("house_from", sa.Integer(), nullable=True),
        sa.Column("house_to", sa.Integer(), nullable=True),
        sa.Column("house_text", sa.String(length=100), nullable=True),
        sa.Column("partial", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "(house_from IS NULL) = (house_to IS NULL)",
            name=op.f("ck_outage_target_house_range_complete"),
        ),
        sa.CheckConstraint(
            "house_from IS NULL OR (house_from >= 1 AND house_from <= house_to)",
            name=op.f("ck_outage_target_house_range_ordered"),
        ),
        sa.CheckConstraint(
            "(house_from IS NULL AND house_text IS NULL) OR street_id IS NOT NULL",
            name=op.f("ck_outage_target_houses_need_street"),
        ),
        sa.ForeignKeyConstraint(
            ["city_id"], ["city.id"], name=op.f("fk_outage_target_city_id_city")
        ),
        sa.ForeignKeyConstraint(
            ["district_id"], ["district.id"], name=op.f("fk_outage_target_district_id_district")
        ),
        sa.ForeignKeyConstraint(
            ["outage_id"],
            ["outage.id"],
            name=op.f("fk_outage_target_outage_id_outage"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["street_id"], ["street.id"], name=op.f("fk_outage_target_street_id_street")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outage_target")),
    )
    with op.batch_alter_table("outage_target", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_outage_target_city_id"), ["city_id"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_outage_target_district_id"), ["district_id"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_outage_target_outage_id"), ["outage_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_outage_target_street_id"), ["street_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("outage_target", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_outage_target_street_id"))
        batch_op.drop_index(batch_op.f("ix_outage_target_outage_id"))
        batch_op.drop_index(batch_op.f("ix_outage_target_district_id"))
        batch_op.drop_index(batch_op.f("ix_outage_target_city_id"))

    op.drop_table("outage_target")
    with op.batch_alter_table("outage", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_outage_starts_at"))
        batch_op.drop_index(batch_op.f("ix_outage_ends_at"))

    op.drop_table("outage")
