"""Initial SafeRoute AI PostgreSQL + PostGIS (SRID 4326) schema migration.

Creates PostGIS extension (on Postgres), all 14 normalized tables, B-tree indexes,
and PostGIS GiST spatial indexes.

Revision ID: 0001_initial_postgis
Revises:
Create Date: 2026-12-19
"""

from __future__ import annotations

from alembic import op

from app.db.models import Base

revision = "0001_initial_postgis"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    if is_pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS postgis;")

    Base.metadata.create_all(bind=bind)

    if is_pg:
        op.execute("CREATE INDEX IF NOT EXISTS idx_road_segments_geom ON road_segments USING GIST (geom);")
        op.execute("CREATE INDEX IF NOT EXISTS idx_hazard_reports_geom ON hazard_reports USING GIST (geom);")
        op.execute("CREATE INDEX IF NOT EXISTS idx_weather_grid_geom ON weather_observations USING GIST (grid_geom);")
        op.execute("CREATE INDEX IF NOT EXISTS idx_routes_origin_geom ON routes USING GIST (origin_geom);")
        op.execute("CREATE INDEX IF NOT EXISTS idx_routes_dest_geom ON routes USING GIST (dest_geom);")


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
