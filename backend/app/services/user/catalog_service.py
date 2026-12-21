from ...repositories.catalog_repository import read_catalog, read_stats


def load_catalog(engine):
    with engine.begin() as connection:
        return read_catalog(connection)


def load_stats(engine, pid):
    with engine.begin() as connection:
        return read_stats(connection, pid)
