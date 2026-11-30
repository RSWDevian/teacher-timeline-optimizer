from database import _normalize_db_url


def test_postgres_urls_use_psycopg_driver():
    assert _normalize_db_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert _normalize_db_url("postgresql://u:p@h/db?sslmode=require") == \
        "postgresql+psycopg://u:p@h/db?sslmode=require"


def test_other_urls_unchanged():
    assert _normalize_db_url("postgresql+psycopg://u@h/db") == "postgresql+psycopg://u@h/db"
    assert _normalize_db_url(" sqlite:///x.db ") == "sqlite:///x.db"



def test_postgres_engine_options_suit_serverless_pooling():
    from database import _postgres_engine_kwargs

    kw = _postgres_engine_kwargs()
    # PgBouncer transaction mode (Neon pooled URL): no server-side prepared statements.
    assert kw["connect_args"] == {"prepare_threshold": None}
    assert kw["pool_pre_ping"] is True
    assert kw["pool_size"] == 1
