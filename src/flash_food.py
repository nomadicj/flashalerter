''' FlashFood module

Client for the FlashFood shopper API (https://app.shopper.flashfood.com/api/v1),
the API used by the current FlashFood mobile app. The old api.flashfood.com API
this project was built against now answers every request with
400 "Please update your app. This version is no longer supported".

The shopper API needs no user login. Requests must carry the app's API key
(x-ff-api-key) and should identify themselves as a supported app version
(flashfood-app-info, User-Agent). FlashFood can rotate the key or retire app
versions at any time; when that happens get_stores() raises FlashFoodError with
a message saying which setting to update.
'''
import logging
from urllib.parse import quote

import requests

API_BASE = 'https://app.shopper.flashfood.com/api/v1'

# Identify as a supported version of the iOS app. Override with
# FLASHFOOD_APP_INFO / FLASHFOOD_USER_AGENT if FlashFood retires this version.
DEFAULT_APP_INFO = ('app/shopper,appversion/3.2.6,appbuild/35155,os/ios,'
                    'osversion/18.6.1,devicemodel/Apple_iPhone14_5,deviceid/unknown')
DEFAULT_USER_AGENT = 'Flashfood/35155 CFNetwork/3826.600.41 Darwin/24.6.0'

# (connect, read) timeout in seconds for every request
TIMEOUT = (5, 30)

# How many of the returned stores have their items included in one /stores call
STORES_WITH_ITEMS_LIMIT = 50


class FlashFoodError(Exception):
    ''' The FlashFood API refused or failed a request. '''


def make_session(api_key, app_info=None, user_agent=None):
    ''' build a requests session carrying the headers the shopper API expects '''
    if not api_key:
        raise FlashFoodError('FLASHFOOD_API_KEY is not set.')
    session = requests.Session()
    session.headers.update({
        'Accept': 'application/json',
        'Accept-Language': 'en-CA',
        'flashfood-app-info': app_info or DEFAULT_APP_INFO,
        'User-Agent': user_agent or DEFAULT_USER_AGENT,
        'x-ff-api-key': api_key,
    })
    return session


def _get(session, path, params=None):
    ''' GET an API path and return the payload under "data", raising FlashFoodError on failure '''
    url = f'{API_BASE}/{path}'
    try:
        response = session.get(url, params=params, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise FlashFoodError(f'GET /{path} failed: {e.__class__.__name__}: {e}') from e

    body_text = response.text[:300]
    if response.status_code == 403:
        raise FlashFoodError(
            f'GET /{path} was refused (403 {body_text}). '
            'FLASHFOOD_API_KEY is missing, wrong or has been rotated by FlashFood.')
    if response.status_code == 400 and 'update your app' in response.text.lower():
        raise FlashFoodError(
            f'GET /{path} was refused as an unsupported app version (400 {body_text}). '
            'Update FLASHFOOD_APP_INFO / FLASHFOOD_USER_AGENT to a current app version.')
    if not response.ok:
        raise FlashFoodError(f'GET /{path} returned {response.status_code}: {body_text}')

    try:
        body = response.json()
    except ValueError as e:
        raise FlashFoodError(f'GET /{path} returned non-JSON: {body_text}') from e
    if not isinstance(body, dict) or body.get('status') != 'success' or 'data' not in body:
        raise FlashFoodError(f'GET /{path} returned an unexpected body: {body_text}')
    return body['data']


def parse_item(raw):
    ''' convert an item from the API into the fields this app uses '''
    return {
        'id': raw['id'],
        'name': raw['name'],
        # the API sends prices as strings, e.g. "1.5"
        'price': float(raw['price']),
        'original_price': float(raw['originalPrice']),
        'image_url': raw.get('imageUrl'),
    }


def get_store_items(session, store_id):
    ''' get the items currently listed at one store '''
    return [parse_item(raw) for raw in _get(session, f'stores/{store_id}/items')]


def get_stores(session, lat, long, distance_km):
    ''' get the stores within distance_km of (lat, long), each with its current items '''
    params = {
        'searchLatitude': lat,
        'searchLongitude': long,
        'userLocationLatitude': lat,
        'userLocationLongitude': long,
        'maxDistance': int(distance_km * 1000),  # metres
        'includeItems': 'true',
        'storesWithItemsLimit': STORES_WITH_ITEMS_LIMIT,
    }
    stores = []
    for raw in _get(session, 'stores', params):
        if 'items' in raw:
            items = [parse_item(item) for item in raw['items']]
        else:
            # stores beyond storesWithItemsLimit come back without items
            logging.debug(f"Store [{raw['name']}] returned without items; fetching them separately.")
            items = get_store_items(session, raw['id'])
        stores.append({'id': raw['id'], 'name': raw['name'], 'items': items})
        logging.debug(f"Store [{raw['name']}] ({raw['id']}) has {len(items)} items.")
    return stores



# The FlashFood app's links (flashfoodapp://) can open only these screens: Favorites,
# Flashback, InviteFriends, Loyalty, Pickups, Referral, Rewards, Savings and Stores
# (SupportedDeepLinkRoutes in app 3.21.0). None opens a single item, so the closest
# is the item's store page; the app reads the store id from "id" (or store_id).
DEFAULT_APP_LINK = 'flashfoodapp://stores?id={store_id}'


def item_link(item, template=None):
    ''' the link the "Open in FlashFood" button opens for this item: template (FLASHFOOD_ITEM_LINK)
    with {item_id} and {store_id} filled in, or the store's page in the app by default.
    Returns None when the template is "off" or invalid. '''
    template = DEFAULT_APP_LINK if template is None or not template.strip() else template.strip()
    if template.lower() == 'off':
        return None
    try:
        return template.format(item_id=quote(str(item['id']), safe=''),
                               store_id=quote(str(item.get('store_id', '')), safe=''))
    except (KeyError, IndexError, ValueError) as e:
        logging.error(f'FLASHFOOD_ITEM_LINK [{template}] is not a valid template ({e}); '
                      'no "Open in FlashFood" button.')
        return None


def parse_store_ids(value):
    ''' turn a comma-separated FLASHFOOD_STORE_IDS value into a list of ids (empty if unset) '''
    return [store_id.strip() for store_id in (value or '').split(',') if store_id.strip()]


def select_stores(stores, store_ids):
    ''' keep only the stores in store_ids; with no store_ids, keep every store '''
    if not store_ids:
        return stores
    selected = [store for store in stores if store['id'] in store_ids]
    found = {store['id'] for store in selected}
    for store_id in store_ids:
        if store_id not in found:
            logging.warning(
                f'Store [{store_id}] from FLASHFOOD_STORE_IDS was not found within the search distance; '
                'check the id or increase the distance.')
    return selected
