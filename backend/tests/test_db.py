"""Connection URLs, including Supabase's transaction pooler."""

from sqlalchemy.pool import NullPool

from db.database import _async_database_url, _engine_options, _is_transaction_pooler

POOLER = "postgresql+asyncpg://u:p@aws-0-ap-south-1.pooler.supabase.com:6543/postgres"
DIRECT = "postgresql+asyncpg://u:p@db.abcdefg.supabase.co:5432/postgres"


def test_plain_postgres_urls_get_the_async_driver():
    assert _async_database_url("postgresql://u:p@h:5432/db") == "postgresql+asyncpg://u:p@h:5432/db"
    assert _async_database_url("postgres://u:p@h:5432/db") == "postgresql+asyncpg://u:p@h:5432/db"
    assert (
        _async_database_url("postgresql+psycopg://u:p@h:5432/db")
        == "postgresql+asyncpg://u:p@h:5432/db"
    )


def test_an_async_url_is_left_alone():
    assert _async_database_url(POOLER) == POOLER


def test_the_transaction_pooler_is_detected():
    assert _is_transaction_pooler(POOLER) is True
    assert _is_transaction_pooler("postgresql+asyncpg://u:p@h:6543/db") is True
    assert _is_transaction_pooler("postgresql+asyncpg://u:p@h:5432/db?pgbouncer=true") is True


def test_a_direct_connection_is_not_the_pooler():
    assert _is_transaction_pooler(DIRECT) is False
    assert _is_transaction_pooler("") is False


def test_the_pooler_disables_the_statement_cache():
    # asyncpg's prepared statements are invalid across pooled server
    # connections, which is what made every save fail silently on port 6543.
    options = _engine_options(POOLER)
    assert options["connect_args"] == {"statement_cache_size": 0}
    assert options["poolclass"] is NullPool


def test_a_direct_connection_needs_no_special_options():
    assert _engine_options(DIRECT) == {}
