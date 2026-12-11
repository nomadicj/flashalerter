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
