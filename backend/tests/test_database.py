from database import _normalize_db_url


def test_postgres_urls_use_psycopg_driver():
    assert _normalize_db_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert _normalize_db_url("postgresql://u:p@h/db?sslmode=require") == \
        "postgresql+psycopg://u:p@h/db?sslmode=require"


def test_other_urls_unchanged():
    assert _normalize_db_url("postgresql+psycopg://u@h/db") == "postgresql+psycopg://u@h/db"
    assert _normalize_db_url(" sqlite:///x.db ") == "sqlite:///x.db"
