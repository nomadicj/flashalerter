import os
import sys
import logging
from datetime import datetime
import flash_food
import ntfy
import db
import tracker
import classifier
import feedback


# Set vars
flashfood_api_key = os.getenv('FLASHFOOD_API_KEY')
flashfood_app_info = os.getenv('FLASHFOOD_APP_INFO')
flashfood_user_agent = os.getenv('FLASHFOOD_USER_AGENT')
flashfood_item_link = os.getenv('FLASHFOOD_ITEM_LINK')
flashfood_store_ids = flash_food.parse_store_ids(os.getenv('FLASHFOOD_STORE_IDS'))
ntfy_topic = os.getenv('NTFY_TOPIC')
ntfy_server = os.getenv('NTFY_URL')
ntfy_token = os.getenv('NTFY_TOKEN')
ntfy_feedback_topic = os.getenv('NTFY_FEEDBACK_TOPIC')
classifier_mode = classifier.parse_mode(os.getenv('CLASSIFIER_MODE'))
preferences_file = os.getenv('PREFERENCES_FILE', default=classifier.DEFAULT_PREFERENCES_FILE)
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
logging.info(f'Alerts go to ntfy server [{ntfy_server or ntfy.DEFAULT_SERVER}].')
logging.info(f'Classifier mode [{classifier_mode}].')
logging.info(f"Feedback buttons [{'on' if ntfy_feedback_topic else 'off'}].")
logging.info(f'Stores to be polled: [{len(flashfood_store_ids) or "all within range"}].')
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


def make_classifier():
    ''' build the classifier for this run; with it off, every item alerts as before '''
    preferences = None
    if classifier_mode != classifier.OFF:
        preferences = classifier.load_preferences(preferences_file)
    return classifier.Classifier(classifier_mode, preferences)


def main():

    try:
        notifier = ntfy.Notifier(ntfy_topic, ntfy_server, ntfy_token)
    except ntfy.NtfyError as e:
        logging.critical(f'{e} Exiting.')
        print(f'Critical error: {e} Exiting.')
        sys.exit(1)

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
    nearest_stores = flash_food.select_stores(nearest_stores, flashfood_store_ids)
    logging.info(f"Polling [{len(nearest_stores)}] stores: {[store['name'] for store in nearest_stores]}")

    items = []

    for store in nearest_stores:
        for store_item in store['items']:
            store_item.update({'store': store['name'], 'store_id': store['id']})
            items.append(store_item)

    conn = init_db()

    seeding = tracker.needs_seed(conn)
    if seeding:
        logging.warning(f'No items from the current FlashFood API in the DB yet: '
                        f'recording [{len(items)}] items without alerting.')

    alerts = []
    for item in items:
        logging.debug(f'Item [{item}]')
        status = tracker.check_item(conn, item)
        if status is None or seeding:
            continue
        alerts.append((item, status))

    # read the 👍/👎 votes sent since the last run, even when nothing new is listed
    feedback.collect(conn, notifier, ntfy_feedback_topic)

    judge = make_classifier() if alerts else None
    verdicts = judge.classify(alerts, feedback.examples(conn)) if judge else {}

    for item, status in alerts:
        message = tracker.format_alert(item, status)
        verdict = verdicts.get(str(item['id']))
        if verdict:
            logging.info(f"Classifier: [{item['name']}] at [{item['store']}] -> {verdict[0]}: {verdict[1]}")
        routed = judge.route(message, verdict) if judge else (message, None)
        db.record_alert(conn, item, verdict)
        if routed is None:
            print(f"{item['store']}: {message} (not sent: {verdict[1]})")
            continue

        message, priority = routed
        print(f"{item['store']}: {message}")
        actions = feedback.buttons(ntfy_server, ntfy_feedback_topic, item['id'])
        app_link = flash_food.item_link(item, flashfood_item_link)
        if app_link:
            actions.append({'action': 'view', 'label': '🏪 Open in FlashFood', 'url': app_link, 'clear': True})
        notifier.notify(item['store'], message, image_url=item['image_url'],
                        tags=['shopping_cart'], priority=priority, actions=actions)

    if seeding:
        tracker.mark_seeded(conn)
        print(f'Recorded {len(items)} current items without alerting; '
              'future runs alert on new items and price changes.')


if __name__ == '__main__':
    main()
