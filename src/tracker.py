''' Tracker module: decide whether an item is new, changed or unchanged since the last run '''
import logging
import db

NEW = 'new'
UPDATED = 'updated'

# Which API the stored item ids came from. Item ids from the old api.flashfood.com
# don't match the shopper API's, so a DB without this marker is re-seeded.
ITEM_SOURCE = 'shopper-api-v1'


def needs_seed(conn):
    ''' True when the DB has no items from the current API yet (first run, new DB file,
    or a DB from before the move to the shopper API): record items without alerting '''
    return db.get_meta(conn, 'item_source') != ITEM_SOURCE


def mark_seeded(conn):
    ''' record that the DB now holds items from the current API '''
    db.set_meta(conn, 'item_source', ITEM_SOURCE)


def check_item(conn, item):
    ''' record the item in the DB and return NEW, UPDATED (price changed) or None (nothing to alert on)

    A change of name alone is saved without alerting, so FlashFood re-wording a
    listing doesn't send it out again; a price change alerts as UPDATED.
    '''
    rows = db.select_item(conn, item['id'])

    if not rows:
        logging.debug(f"[{item['id']}] not seen before.")
        db.create_item(conn, [item['id'], item['name'], item['price']])
        return NEW

    _, stored_name, stored_price = rows[0]
    if stored_name == item['name'] and stored_price == item['price']:
        logging.debug(f"[{item['id']}] seen before and unchanged.")
        return None

    logging.debug(
        f"[{item['id']}] changed: name [{stored_name}] -> [{item['name']}], "
        f"price [{stored_price}] -> [{item['price']}]. Updating.")
    db.update_item(conn, [item['name'], item['price'], item['id']])
    return UPDATED if stored_price != item['price'] else None


def format_alert(item, status):
    ''' build the alert text for an item, e.g. "Bread $1.50 (50% off $3.00)" or "Bread now $1.25 (58% off $3.00)"

    The discount is only shown when there is one: items listed at (or above)
    their original price, or without one, show just the price.
    '''
    price_label = 'now ' if status == UPDATED else ''
    text = f"{item['name']} {price_label}${item['price']:.2f}"
    original = item['original_price']
    if original > 0 and item['price'] < original:
        percent_off = (1 - item['price'] / original) * 100
        text += f" ({percent_off:.0f}% off ${original:.2f})"
    return text
