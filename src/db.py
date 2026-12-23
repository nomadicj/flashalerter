import sqlite3
from sqlite3 import Error
import logging


def create_connection(db_file):
    """ create a database connection to a SQLite database """
    conn = None
    try:
        conn = sqlite3.connect(db_file)
        logging.info(f'Connection to SQLite {sqlite3.sqlite_version} successful')
    except Error as e:
        print(e)
        logging.error(f'Connection to SQLite errored: {e}')

    return conn


def create_table(conn):
    """ create a table from the create_table_sql statement
    :param conn: Connection object
    :param create_table_sql: a CREATE TABLE statement
    :return:
    """

    sql_create_items_table = """ CREATE TABLE IF NOT EXISTS items (
                                        id text PRIMARY KEY,
                                        name text NOT NULL,
                                        discounted_price real NOT NULL
                                    ); """

    sql_create_meta_table = """ CREATE TABLE IF NOT EXISTS meta (
                                        key text PRIMARY KEY,
                                        value text NOT NULL
                                    ); """

    # what each alert said, so a later 👍/👎 can be matched to the item it was about
    sql_create_alerts_table = """ CREATE TABLE IF NOT EXISTS alerts (
                                        item_id text PRIMARY KEY,
                                        name text NOT NULL,
                                        store text NOT NULL,
                                        price real NOT NULL,
                                        original_price real NOT NULL,
                                        verdict text,
                                        reason text,
                                        alerted_at text NOT NULL
                                    ); """

    # the household's latest 👍 (up) or 👎 (down) per item
    sql_create_votes_table = """ CREATE TABLE IF NOT EXISTS votes (
                                        item_id text PRIMARY KEY,
                                        vote text NOT NULL,
                                        voted_at integer NOT NULL
                                    ); """

    try:
        c = conn.cursor()
        c.execute(sql_create_items_table)
        c.execute(sql_create_meta_table)
        c.execute(sql_create_alerts_table)
        c.execute(sql_create_votes_table)
    except Error as e:
        print(e)


def create_item(conn, item):
    """
    Create a new project into the projects table
    :param conn:
    :param item:
    :return: item id
    """
    sql = ''' INSERT INTO items(id,name,discounted_price)
              VALUES(?,?,?) '''
    cur = conn.cursor()
    cur.execute(sql, item)
    conn.commit()
    return cur.lastrowid


def update_item(conn, item):
    """
    update name, discounted_price of an item
    :param conn:
    :param item:
    :return: item id
    """
    sql = ''' UPDATE items
              SET name = ? ,
                  discounted_price = ?
              WHERE id = ?'''
    cur = conn.cursor()
    cur.execute(sql, item)
    conn.commit()
    return cur.lastrowid


def select_item(conn, item_id):
    """
    Query tasks by priority
    :param conn: the Connection object
    :param item_id:
    :return:
    """
    cur = conn.cursor()
    cur.execute("SELECT * FROM items WHERE id=?", (item_id,))

    row = cur.fetchall()
    return row


def get_meta(conn, key):
    """ return the stored value for key, or None """
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row[0] if row else None


def set_meta(conn, key, value):
    """ store value under key, replacing any previous value """
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)", (key, value))
    conn.commit()


def record_alert(conn, item, verdict=None):
    """ remember what an alert was about; verdict is (verdict, reason) or None """
    label, reason = verdict if verdict else (None, None)
    conn.execute(
        "INSERT OR REPLACE INTO alerts(item_id, name, store, price, original_price, verdict, reason, alerted_at)"
        " VALUES(?, ?, ?, ?, ?, ?, ?, datetime('now'))",
        (str(item['id']), item['name'], item['store'], item['price'], item['original_price'], label, reason))
    conn.commit()


def get_alert(conn, item_id):
    """ the stored alert for item_id as a dict, or None """
    row = conn.execute(
        "SELECT item_id, name, store, price, original_price, verdict, reason FROM alerts WHERE item_id=?",
        (item_id,)).fetchone()
    if row is None:
        return None
    keys = ('item_id', 'name', 'store', 'price', 'original_price', 'verdict', 'reason')
    return dict(zip(keys, row))


def save_vote(conn, item_id, vote, voted_at):
    """ store a vote, keeping only the newest one per item """
    conn.execute(
        "INSERT INTO votes(item_id, vote, voted_at) VALUES(?, ?, ?)"
        " ON CONFLICT(item_id) DO UPDATE SET vote=excluded.vote, voted_at=excluded.voted_at"
        " WHERE excluded.voted_at >= votes.voted_at",
        (item_id, vote, voted_at))
    conn.commit()


def recent_votes(conn, limit):
    """ the newest votes that match an alert, newest first, as dicts """
    rows = conn.execute(
        "SELECT a.name, a.store, a.price, a.original_price, a.verdict, v.vote FROM votes v"
        " JOIN alerts a ON a.item_id = v.item_id ORDER BY v.voted_at DESC LIMIT ?", (limit,)).fetchall()
    keys = ('name', 'store', 'price', 'original_price', 'verdict', 'vote')
    return [dict(zip(keys, row)) for row in rows]
