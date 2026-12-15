"""Notifications, reports, complaints and unparsed lines: notification, report,
complaint, unparsed_line (LUY-011)

Revision ID: d78b90f2b4bb
Revises: 9c6c4cc0847b
Create Date: 2026-12-15 18:21:49.279552
"""

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision = "d78b90f2b4bb"
down_revision = "9c6c4cc0847b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "complaint",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("outage_id", sa.Integer(), nullable=True),
        sa.Column(
            "addressee",
            sa.Enum(
                "ena",
                "veolia-jur",
                "gazprom-armenia",
                "psrc",
                name="addressee",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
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
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "draft",
                "sent",
                "answered",
                name="complaintstatus",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("trim(body) <> ''", name=op.f("ck_complaint_body_not_blank")),
        sa.CheckConstraint("length(body) <= 5000", name=op.f("ck_complaint_body_length")),
        sa.ForeignKeyConstraint(
            ["outage_id"],
            ["outage.id"],
            name=op.f("fk_complaint_outage_id_outage"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_account.id"],
            name=op.f("fk_complaint_user_id_user_account"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_complaint")),
    )
    with op.batch_alter_table("complaint", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_complaint_outage_id"), ["outage_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_complaint_user_id"), ["user_id"], unique=False)

    op.create_table(
        "unparsed_line",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("outage_id", sa.Integer(), nullable=True),
        sa.Column(
            "reason",
            sa.Enum(
                "malformed",
                "unknown-settlement",
                "unknown-street",
                "ambiguous-street",
                "unreadable-houses",
                name="unparsedreason",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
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
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "substr(source_url, 1, 8) = 'https://' OR substr(source_url, 1, 7) = 'http://'",
            name=op.f("ck_unparsed_line_source_url_http"),
        ),
        sa.CheckConstraint(
            "trim(raw_text) <> ''", name=op.f("ck_unparsed_line_raw_text_not_blank")
        ),
        sa.CheckConstraint(
            "length(content_hash) = 64", name=op.f("ck_unparsed_line_content_hash_length")
        ),
        sa.CheckConstraint(
            "length(raw_text) <= 2000", name=op.f("ck_unparsed_line_raw_text_length")
        ),
        sa.ForeignKeyConstraint(
            ["outage_id"],
            ["outage.id"],
            name=op.f("fk_unparsed_line_outage_id_outage"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_unparsed_line")),
        sa.UniqueConstraint("content_hash", name=op.f("uq_unparsed_line_content_hash")),
    )
    with op.batch_alter_table("unparsed_line", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_unparsed_line_created_at"),
            ["created_at"],
            unique=False,
            sqlite_where=sa.text("resolved_at IS NULL"),
            postgresql_where=sa.text("resolved_at IS NULL"),
        )
        batch_op.create_index(batch_op.f("ix_unparsed_line_outage_id"), ["outage_id"], unique=False)

    op.create_table(
        "report",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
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
                "outage",
                "restored",
                name="reportkind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("city_id", sa.Integer(), nullable=False),
        sa.Column("street_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["city_id"], ["city.id"], name=op.f("fk_report_city_id_city")),
        sa.ForeignKeyConstraint(
            ["street_id"], ["street.id"], name=op.f("fk_report_street_id_street")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_account.id"],
            name=op.f("fk_report_user_id_user_account"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report")),
    )
    with op.batch_alter_table("report", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_report_city_id_created_at"), ["city_id", "created_at"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_report_created_at"), ["created_at"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_report_street_id_created_at"), ["street_id", "created_at"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_report_user_id_created_at"), ["user_id", "created_at"], unique=False
        )

    op.create_table(
        "notification",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("place_id", sa.Integer(), nullable=False),
        sa.Column("outage_id", sa.Integer(), nullable=False),
        sa.Column(
            "channel",
            sa.Enum(
                "telegram",
                "email",
                name="channel",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "slot",
            sa.Enum(
                "evening",
                "morning",
                "instant",
                "back-on",
                name="slot",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "sent_at IS NULL OR failed_at IS NULL", name=op.f("ck_notification_sent_or_failed")
        ),
        sa.ForeignKeyConstraint(
            ["outage_id"],
            ["outage.id"],
            name=op.f("fk_notification_outage_id_outage"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["place_id"],
            ["place.id"],
            name=op.f("fk_notification_place_id_place"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification")),
        sa.UniqueConstraint(
            "place_id",
            "outage_id",
            "channel",
            "slot",
            "starts_at",
            name=op.f("uq_notification_place_id_outage_id_channel_slot_starts_at"),
        ),
    )
    with op.batch_alter_table("notification", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_notification_created_at"),
            ["created_at"],
            unique=False,
            sqlite_where=sa.text("sent_at IS NULL AND failed_at IS NULL"),
            postgresql_where=sa.text("sent_at IS NULL AND failed_at IS NULL"),
        )
        batch_op.create_index(batch_op.f("ix_notification_outage_id"), ["outage_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("notification", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_notification_outage_id"))
        batch_op.drop_index(
            batch_op.f("ix_notification_created_at"),
            sqlite_where=sa.text("sent_at IS NULL AND failed_at IS NULL"),
            postgresql_where=sa.text("sent_at IS NULL AND failed_at IS NULL"),
        )

    op.drop_table("notification")
    with op.batch_alter_table("report", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_report_user_id_created_at"))
        batch_op.drop_index(batch_op.f("ix_report_street_id_created_at"))
        batch_op.drop_index(batch_op.f("ix_report_created_at"))
        batch_op.drop_index(batch_op.f("ix_report_city_id_created_at"))

    op.drop_table("report")
    with op.batch_alter_table("unparsed_line", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_unparsed_line_outage_id"))
        batch_op.drop_index(
            batch_op.f("ix_unparsed_line_created_at"),
            sqlite_where=sa.text("resolved_at IS NULL"),
            postgresql_where=sa.text("resolved_at IS NULL"),
        )

    op.drop_table("unparsed_line")
    with op.batch_alter_table("complaint", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_complaint_user_id"))
        batch_op.drop_index(batch_op.f("ix_complaint_outage_id"))

    op.drop_table("complaint")
