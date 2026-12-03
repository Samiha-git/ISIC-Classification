"""Engine, session factory and schema initialisation."""
from contextlib import contextmanager
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker
import config
from database.models import Base

_engines = {}


def get_engine(db_path=None):
    path = Path(db_path or config.DB_PATH).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    key = str(path.resolve())
    if key not in _engines:
        # URL.create safely handles Windows drive letters and spaces in paths.
        url = URL.create("sqlite", database=key)
        _engines[key] = create_engine(url, future=True)
    return _engines[key]


def init_db(db_path=None):
    engine = get_engine(db_path)
    Base.metadata.create_all(engine)
    _ensure_columns(engine)
    return engine


def _ensure_columns(engine):
    """Tiny migration: add columns introduced after v0.1 to existing databases."""
    from sqlalchemy import text
    with engine.begin() as c:
        cols = {r[1] for r in c.execute(text("PRAGMA table_info(mapping_results)"))}
        if "classification_id" not in cols:
            c.execute(text("ALTER TABLE mapping_results ADD COLUMN classification_id INTEGER"))
        corr_cols = {r[1] for r in c.execute(text("PRAGMA table_info(correspondences)"))}
        migrations = {
            "from_code_with_section": "VARCHAR(12)",
            "to_code_with_section": "VARCHAR(12)",
            "from_title": "TEXT",
            "to_title": "TEXT",
            "change_type": "TEXT",
            "change_description": "TEXT",
        }
        for name, sql_type in migrations.items():
            if name not in corr_cols:
                c.execute(text(f"ALTER TABLE correspondences ADD COLUMN {name} {sql_type}"))


@contextmanager
def session_scope(db_path=None):
    Session = sessionmaker(bind=init_db(db_path), future=True)
    s = Session()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()
