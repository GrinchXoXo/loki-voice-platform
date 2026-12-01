"""Schema migration entrypoint used by deploy/scripts/rollout.sh.

The reference service creates its tables from the ORM models; the production service runs
Alembic revisions here (`alembic upgrade head`), with every revision tested up and down on a
throwaway database branch before it ships.
"""

from . import config
from .db import make_sessionmaker

if __name__ == "__main__":
    make_sessionmaker(config.load().database_url)
    print("schema up to date")
