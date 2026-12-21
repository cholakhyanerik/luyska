"""The app's own commands: `uv run flask --app luyska <command>`. Thin: each calls a service and
prints its result on stdout (logs go to stderr)."""

import click
from flask import Flask
from flask.cli import with_appcontext

from luyska.addresses.seed import SeedError, seed_addresses
from luyska.extensions import db

__all__ = ["register_commands"]


@click.command("seed-addresses")
@with_appcontext
def seed_addresses_command() -> None:
    """Load cities, districts, streets and street aliases into the database.

    Safe to repeat: run it after `flask db upgrade` in every release. Rows that left the
    directory stay and are listed.
    """
    try:
        synced = seed_addresses(db.session)
    except SeedError as error:
        raise click.ClickException(str(error)) from error
    db.session.commit()
    for table in synced:
        click.echo(
            f"{table.table}: {table.total} in the directory, {table.added} added,"
            f" {table.changed} changed, {table.removed} removed"
        )
        for place in table.left:
            click.echo(f"  no longer in the directory, kept: {place}")


@click.command("parse-outages")
@click.option(
    "--force-close",
    type=click.IntRange(min=0),
    default=0,
    metavar="COUNT",
    allow_from_autoenv=False,  # never FLASK_PARSE_OUTAGES_FORCE_CLOSE: set once, it stays
    help="After checking ENA's page: let up to COUNT emergency outages it no longer lists end at"
    " once (the count a refused close logged).",
)
@click.option(
    "--force-withdraw",
    type=click.IntRange(min=0),
    default=0,
    metavar="COUNT",
    allow_from_autoenv=False,  # never FLASK_PARSE_OUTAGES_FORCE_WITHDRAW: set once, it stays
    help="After checking ENA's page: let up to COUNT coming planned outages it no longer lists"
    " be withdrawn at once (the count a refused withdrawal logged).",
)
@with_appcontext
def parse_outages_command(force_close: int, force_withdraw: int) -> None:
    """Fetch ENA's outage page and store its emergency log and planned announcement.

    Each part commits on its own; a part that fails is logged and the other still runs. Exits 1
    when a part failed, 0 when another run held the lock. Run it every 30 minutes (cron).
    """
    # Imported here: the parsers take 0.2 s to import, which every web worker would pay.
    from luyska.parsers.ena.job import run_ena
    from luyska.parsers.fetch import Fetcher

    with Fetcher() as fetcher:
        parts = run_ena(db.session, fetcher, force_close=force_close, force_withdraw=force_withdraw)
    for part in parts:
        click.echo(part.summary())
    if failed := [part.name for part in parts if part.failed]:
        raise click.ClickException(f"failed: {', '.join(failed)}")


def register_commands(app: Flask) -> None:
    app.cli.add_command(seed_addresses_command)
    app.cli.add_command(parse_outages_command)
