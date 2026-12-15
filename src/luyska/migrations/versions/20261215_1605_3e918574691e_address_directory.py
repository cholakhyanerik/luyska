"""Address directory: city, district, street, street_alias, street_district (LUY-008)

Revision ID: 3e918574691e
Revises:
Create Date: 2026-12-15 16:05:40.576092
"""

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision = "3e918574691e"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "city",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "city",
                "village",
                name="settlementkind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "marz",
            sa.Enum(
                "yerevan",
                "aragatsotn",
                "ararat",
                "armavir",
                "gegharkunik",
                "kotayk",
                "lori",
                "shirak",
                "syunik",
                "tavush",
                "vayots-dzor",
                name="marz",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("name_hy", sa.String(length=200), nullable=False),
        sa.Column("name_ru", sa.String(length=200), nullable=True),
        sa.Column("name_en", sa.String(length=200), nullable=True),
        sa.Column("norm_hy", sa.String(length=200), nullable=False),
        sa.Column("norm_ru", sa.String(length=200), nullable=True),
        sa.Column("norm_en", sa.String(length=200), nullable=True),
        sa.CheckConstraint("norm_en <> ''", name=op.f("ck_city_norm_en_not_blank")),
        sa.CheckConstraint("norm_hy <> ''", name=op.f("ck_city_norm_hy_not_blank")),
        sa.CheckConstraint("norm_ru <> ''", name=op.f("ck_city_norm_ru_not_blank")),
        sa.CheckConstraint(
            "(name_en IS NULL) = (norm_en IS NULL)", name=op.f("ck_city_name_en_has_norm")
        ),
        sa.CheckConstraint(
            "(name_ru IS NULL) = (norm_ru IS NULL)", name=op.f("ck_city_name_ru_has_norm")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_city")),
        sa.UniqueConstraint("slug", name=op.f("uq_city_slug")),
    )
    with op.batch_alter_table("city", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_city_norm_en"), ["norm_en"], unique=False)
        batch_op.create_index(batch_op.f("ix_city_norm_hy"), ["norm_hy"], unique=False)
        batch_op.create_index(batch_op.f("ix_city_norm_ru"), ["norm_ru"], unique=False)

    op.create_table(
        "district",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("city_id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("name_hy", sa.String(length=200), nullable=False),
        sa.Column("name_ru", sa.String(length=200), nullable=True),
        sa.Column("name_en", sa.String(length=200), nullable=True),
        sa.Column("norm_hy", sa.String(length=200), nullable=False),
        sa.Column("norm_ru", sa.String(length=200), nullable=True),
        sa.Column("norm_en", sa.String(length=200), nullable=True),
        sa.CheckConstraint("norm_en <> ''", name=op.f("ck_district_norm_en_not_blank")),
        sa.CheckConstraint("norm_hy <> ''", name=op.f("ck_district_norm_hy_not_blank")),
        sa.CheckConstraint("norm_ru <> ''", name=op.f("ck_district_norm_ru_not_blank")),
        sa.CheckConstraint(
            "(name_en IS NULL) = (norm_en IS NULL)", name=op.f("ck_district_name_en_has_norm")
        ),
        sa.CheckConstraint(
            "(name_ru IS NULL) = (norm_ru IS NULL)", name=op.f("ck_district_name_ru_has_norm")
        ),
        sa.ForeignKeyConstraint(["city_id"], ["city.id"], name=op.f("fk_district_city_id_city")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_district")),
        sa.UniqueConstraint("city_id", "slug", name=op.f("uq_district_city_id_slug")),
    )
    with op.batch_alter_table("district", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_district_city_id_norm_en"), ["city_id", "norm_en"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_district_city_id_norm_hy"), ["city_id", "norm_hy"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_district_city_id_norm_ru"), ["city_id", "norm_ru"], unique=False
        )

    op.create_table(
        "street",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("city_id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("name_hy", sa.String(length=200), nullable=False),
        sa.Column("name_ru", sa.String(length=200), nullable=True),
        sa.Column("name_en", sa.String(length=200), nullable=True),
        sa.Column("norm_hy", sa.String(length=200), nullable=False),
        sa.Column("norm_ru", sa.String(length=200), nullable=True),
        sa.Column("norm_en", sa.String(length=200), nullable=True),
        sa.CheckConstraint("norm_en <> ''", name=op.f("ck_street_norm_en_not_blank")),
        sa.CheckConstraint("norm_hy <> ''", name=op.f("ck_street_norm_hy_not_blank")),
        sa.CheckConstraint("norm_ru <> ''", name=op.f("ck_street_norm_ru_not_blank")),
        sa.CheckConstraint(
            "(name_en IS NULL) = (norm_en IS NULL)", name=op.f("ck_street_name_en_has_norm")
        ),
        sa.CheckConstraint(
            "(name_ru IS NULL) = (norm_ru IS NULL)", name=op.f("ck_street_name_ru_has_norm")
        ),
        sa.ForeignKeyConstraint(["city_id"], ["city.id"], name=op.f("fk_street_city_id_city")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_street")),
        sa.UniqueConstraint("city_id", "slug", name=op.f("uq_street_city_id_slug")),
    )
    with op.batch_alter_table("street", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_street_city_id_norm_en"), ["city_id", "norm_en"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_street_city_id_norm_hy"), ["city_id", "norm_hy"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_street_city_id_norm_ru"), ["city_id", "norm_ru"], unique=False
        )

    op.create_table(
        "street_alias",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("street_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("norm", sa.String(length=200), nullable=False),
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
            "source",
            sa.Enum(
                "directory",
                "ena",
                "transliteration",
                "manual",
                name="aliassource",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.CheckConstraint("norm <> ''", name=op.f("ck_street_alias_norm_not_blank")),
        sa.ForeignKeyConstraint(
            ["street_id"],
            ["street.id"],
            name=op.f("fk_street_alias_street_id_street"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_street_alias")),
        sa.UniqueConstraint("street_id", "norm", name=op.f("uq_street_alias_street_id_norm")),
    )
    with op.batch_alter_table("street_alias", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_street_alias_norm"), ["norm"], unique=False)

    op.create_table(
        "street_district",
        sa.Column("street_id", sa.Integer(), nullable=False),
        sa.Column("district_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["district_id"],
            ["district.id"],
            name=op.f("fk_street_district_district_id_district"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["street_id"],
            ["street.id"],
            name=op.f("fk_street_district_street_id_street"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("street_id", "district_id", name=op.f("pk_street_district")),
    )
    with op.batch_alter_table("street_district", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_street_district_district_id"), ["district_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("street_district", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_street_district_district_id"))

    op.drop_table("street_district")
    with op.batch_alter_table("street_alias", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_street_alias_norm"))

    op.drop_table("street_alias")
    with op.batch_alter_table("street", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_street_city_id_norm_ru"))
        batch_op.drop_index(batch_op.f("ix_street_city_id_norm_hy"))
        batch_op.drop_index(batch_op.f("ix_street_city_id_norm_en"))

    op.drop_table("street")
    with op.batch_alter_table("district", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_district_city_id_norm_ru"))
        batch_op.drop_index(batch_op.f("ix_district_city_id_norm_hy"))
        batch_op.drop_index(batch_op.f("ix_district_city_id_norm_en"))

    op.drop_table("district")
    with op.batch_alter_table("city", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_city_norm_ru"))
        batch_op.drop_index(batch_op.f("ix_city_norm_hy"))
        batch_op.drop_index(batch_op.f("ix_city_norm_en"))

    op.drop_table("city")
