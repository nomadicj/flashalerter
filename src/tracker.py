''' Tracker module: decide whether an item is new, changed or unchanged since the last run '''
import logging
import db

NEW = 'new'
UPDATED = 'updated'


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
