# libs/common/migrations

The Alembic environment every service shares. Alembic is the tool that records each change to a
database's tables as a numbered file, so an existing database can be brought up to date.

- `env.py` is run by Alembic. It only connects Alembic to the database `common/database.py` opened.
- The numbered files live with the service that owns the tables: `services/<service>/app/migrations/`.

## Changing a service's tables

1. Change `app/models.py`.
2. Add the next file in `app/migrations/`, for example `0002_add_incident_owner.py`. Copy the shape of
   `0001`, set `revision = "0002"` and `down_revision = "0001"`, and write `upgrade` and `downgrade`.
3. Run `python -m pytest services/<service>`. A test fails if the files and the models disagree.

Each service applies its own files when it starts.
