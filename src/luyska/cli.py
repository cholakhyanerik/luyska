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


def register_commands(app: Flask) -> None:
    app.cli.add_command(seed_addresses_command)
