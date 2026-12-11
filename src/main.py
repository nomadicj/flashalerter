import os
import sys
import logging
from datetime import datetime
import flash_food
import pushover
import db


# Set vars
flashfood_api_key = os.getenv('FLASHFOOD_API_KEY')
flashfood_app_info = os.getenv('FLASHFOOD_APP_INFO')
flashfood_user_agent = os.getenv('FLASHFOOD_USER_AGENT')
flashfood_store_ids = os.getenv('FLASHFOOD_STORE_IDS').split(',')
pushover_apikey = os.getenv('PUSHOVER_APIKEY')
pushover_userkey = os.getenv('PUSHOVER_USERKEY')
pushover_userkeys = os.getenv('PUSHOVER_USERKEYS').split(',')
db_file = os.getenv('DB_FILE')
log_level = os.getenv('LOG_LEVEL', default='info').upper()
logging_filename = f'{datetime.now().replace(microsecond=0).isoformat()}.log'

# Setup logging
logging.basicConfig(
    filename='log/'+logging_filename,
    filemode='a',
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%d-%b-%y %H:%M:%S',
    level=log_level
    )

# Init messaging
logging.warning('Flashalerter starting...')
logging.debug(f'DB file set to [{db_file}].')
logging.info(f'Logging set to [{log_level}].')
logging.info(f'Total [{len(pushover_userkeys)}] users to be notified.')
logging.info(f'Total [{len(flashfood_store_ids)}] stores to be polled.')
logging.debug(f'StoreIDs; [{flashfood_store_ids}]')


def init_db():
    ''' initialise db connection '''
    logging.info('Initialising db connection')

    # Create DB Connection
    conn = db.create_connection(db_file)
    # Create table, if required
    if conn is not None:
        # create items table
        db.create_table(conn)
    else:
        logging.error('Error! cannot create the database connection.')

    return conn


def main():

    lat: float = 49.2568
    long: float = -122.8255
    distance: int = 5

    try:
        session = flash_food.make_session(flashfood_api_key, flashfood_app_info, flashfood_user_agent)
        nearest_stores = flash_food.get_stores(session, lat, long, distance)
    except flash_food.FlashFoodError as e:
        logging.critical(f'FlashFood API error: {e} Exiting.')
        print(f'Critical error calling the FlashFood API: {e} Exiting.')
        sys.exit(1)

    logging.info(f'Found [{len(nearest_stores)}] stores within [{distance}] km.')

    items = []

    for store in nearest_stores:
        for store_item in store['items']:
            store_item.update({'store': store['name']})
            items.append(store_item)

    conn = init_db()

    for item in items:
        logging.debug(f'Item [{item}]')
        item_row = db.select_item(conn, item['id'])
        logging.debug(f'Select returned [{item_row}]')
        push_string = ''

        if len(item_row) == 1:
            logging.debug("%[item['id']] seen before...")
            if item_row[0][1] != item['name']:
                logging.debug("DB: [%item_row[0][1]] != [%item['name']]")
            elif item_row[0][2] != item['price']:
                logging.debug("DB: [%item_row[0][2]] != [%item['price']]")
                logging.debug('... and changed. Updating...')
                db.update_item(conn, [item['name'], item['price'], item['id']])
                push_string = 'updated.\r'
            else:
                logging.debug('... and unchanged. Skipping on...')
                continue
        elif len(item_row) > 1:
            logging.error(f"Primary key constraint violated. Count of rows with {item['id']} is {len(item_row)}.")
            continue
        else:
            logging.debug("[%item['id']] not seen before.")
            db.create_item(conn, [item['id'], item['name'], item['price']])
            push_string = '.\r'

        itemImage = flash_food.get_image(item['image_url'], item['id'])

        if item['original_price'] > 0 or item['original_price'] == item['price']:
            discount = 1-(item['price']/item['original_price'])
            discountPercent = discount*100
            print(f"{item['name']} ${item['price']:.2f} - {discountPercent:.0f}% discount")
            pushover.notify(
                pushover_apikey,
                pushover_userkeys,
                f"{item['store']}",
                f"{item['name']} {push_string}${item['price']:.2f} - {discountPercent:.0f}% discount",
                itemImage)
        else:
            print(f"{item['name']} ${item['price']:.2f}")
            pushover.notify(
                pushover_apikey,
                pushover_userkeys,
                f"{item['store']}",
                f"{item['name']} {push_string}${item['price']:.2f}",
                itemImage)


if __name__ == '__main__':
    main()
