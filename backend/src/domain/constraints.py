from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


INSERT = text(
    "INSERT INTO antenna_slot VALUES (:code, int4range(:antenna, :antenna+1, '[)'), "
    "int4range(:start_min,:end_min, '[)'), int4range(:low_khz,:high_khz, '[)'))"
)


def create(connection, keep=False):
    """Install a fresh working exclusion table.

    Previews run in a single transaction and drop the table on commit.
    Durable adjudication commits once per checkpoint batch, so the table must
    survive those commits; it lives until the connection returns to the pool,
    so every execution starts by replacing it.
    """
    drop = "" if keep else " ON COMMIT DROP "
    connection.exec_driver_sql("DROP TABLE IF EXISTS antenna_slot")
    connection.exec_driver_sql(
        "CREATE TEMP TABLE antenna_slot ("
        " code text PRIMARY KEY, antenna int4range NOT NULL,"
        " minutes int4range NOT NULL, spectrum int4range NOT NULL,"
        " EXCLUDE USING gist (antenna WITH &&, minutes WITH &&, spectrum WITH &&)"
        ")" + drop
    )


def book(connection, row):
    try:
        with connection.begin_nested():
            connection.execute(INSERT, row.model_dump())
    except IntegrityError as error:
        if error.orig.sqlstate != "23P01":
            raise
        return False
    return True
