from ...repositories.catalog_repository import read_catalog


def load_catalog(engine):
    with engine.begin() as connection:
        return read_catalog(connection)
