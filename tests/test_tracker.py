''' tests for new/changed/unchanged item detection, on an in-memory SQLite DB '''
import pytest

import db
import tracker


@pytest.fixture
def conn():
    connection = db.create_connection(':memory:')
    db.create_table(connection)
    yield connection
    connection.close()


def item(item_id='a', name='Bread', price=1.5):
    return {'id': item_id, 'name': name, 'price': price, 'original_price': 3.0}


def stored(conn, item_id='a'):
    return db.select_item(conn, item_id)


def test_new_item_is_stored_and_reported_new(conn):
    assert tracker.check_item(conn, item()) == tracker.NEW
    assert stored(conn) == [('a', 'Bread', 1.5)]


def test_unchanged_item_is_not_reported(conn):
    tracker.check_item(conn, item())
    assert tracker.check_item(conn, item()) is None


def test_price_change_is_stored_and_reported_updated(conn):
    tracker.check_item(conn, item(price=1.5))
    assert tracker.check_item(conn, item(price=1.25)) == tracker.UPDATED
    assert stored(conn) == [('a', 'Bread', 1.25)]
    assert tracker.check_item(conn, item(price=1.25)) is None


def test_rename_is_stored_without_alerting_and_not_repeated(conn):
    # regression: a renamed item used to skip the DB update and alert on every run
    tracker.check_item(conn, item(name='Bread'))
    assert tracker.check_item(conn, item(name='Bread (renamed)')) is None
    assert stored(conn) == [('a', 'Bread (renamed)', 1.5)]
    assert tracker.check_item(conn, item(name='Bread (renamed)')) is None


def test_rename_with_price_change_stores_both_and_reports_updated(conn):
    tracker.check_item(conn, item(name='Bread', price=1.5))
    assert tracker.check_item(conn, item(name='Rye', price=1.0)) == tracker.UPDATED
    assert stored(conn) == [('a', 'Rye', 1.0)]


def test_items_are_tracked_independently(conn):
    assert tracker.check_item(conn, item('a')) == tracker.NEW
    assert tracker.check_item(conn, item('b')) == tracker.NEW
    assert tracker.check_item(conn, item('a')) is None


@pytest.mark.parametrize('price, original, status, expected', [
    (1.5, 3.0, tracker.NEW, 'Bread $1.50 (50% off $3.00)'),
    (1.25, 3.0, tracker.UPDATED, 'Bread now $1.25 (58% off $3.00)'),
    # full-price listings (e.g. FlashFood produce bundles, $5 -> $5): no "0% off"
    (5.0, 5.0, tracker.NEW, 'Bread $5.00'),
    # no original price: previously a ZeroDivisionError that aborted the run
    (0.0, 0.0, tracker.NEW, 'Bread $0.00'),
    (2.0, 0.0, tracker.UPDATED, 'Bread now $2.00'),
    # priced above "original": no negative discount
    (4.0, 3.0, tracker.NEW, 'Bread $4.00'),
])
def test_format_alert(price, original, status, expected):
    assert tracker.format_alert(
        {'id': 'a', 'name': 'Bread', 'price': price, 'original_price': original}, status) == expected


def test_fresh_db_needs_seed_until_marked(conn):
    assert tracker.needs_seed(conn)
    tracker.mark_seeded(conn)
    assert not tracker.needs_seed(conn)


def test_db_from_old_api_needs_seed(conn):
    # a DB created before the move to the shopper API has items but no marker
    db.create_item(conn, ['5ccc4fa913ed23170c14db02', 'Old item', 2.0])
    assert tracker.needs_seed(conn)


def test_seed_marker_survives_reconnect(tmp_path):
    path = str(tmp_path / 'flashalerter.db')
    first = db.create_connection(path)
    db.create_table(first)
    tracker.mark_seeded(first)
    first.close()
    second = db.create_connection(path)
    db.create_table(second)
    assert not tracker.needs_seed(second)


def test_create_connection_works_on_current_python(tmp_path):
    # sqlite3.version was removed in Python 3.14; using it crashed create_connection
    connection = db.create_connection(str(tmp_path / 'x.db'))
    assert connection is not None
    connection.close()
