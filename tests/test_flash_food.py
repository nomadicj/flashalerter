''' tests for the FlashFood shopper API client (no network: responses are mocked) '''
from unittest import mock

import pytest
import requests

import flash_food


def raw_item(item_id='i1', name='NN ENGLISH MUFFIN WW 6\'S', price='1.5', original='3'):
    # shape recorded from the live API on 2026-12-10 (extra fields trimmed)
    return {'id': item_id, 'name': name, 'price': price, 'originalPrice': original,
            'imageUrl': f'https://img.flashfood.com/products/{item_id}.jpeg',
            'quantityAvailable': 5, 'bestBeforeDate': 1797033600, 'isPriceDropped': True}


def response(status=200, json_body=None, text=None):
    resp = mock.Mock(spec=requests.Response)
    resp.status_code = status
    resp.ok = 200 <= status < 400
    resp.text = text if text is not None else (repr(json_body) if json_body is not None else '')
    if json_body is None:
        resp.json.side_effect = ValueError('no json')
    else:
        resp.json.return_value = json_body
    return resp


@pytest.fixture
def session():
    return flash_food.make_session('test-key')


def test_make_session_sets_headers():
    s = flash_food.make_session('k', app_info='app/shopper,appversion/9.9.9', user_agent='UA/1')
    assert s.headers['x-ff-api-key'] == 'k'
    assert s.headers['flashfood-app-info'] == 'app/shopper,appversion/9.9.9'
    assert s.headers['User-Agent'] == 'UA/1'


def test_make_session_defaults_app_identity():
    s = flash_food.make_session('k')
    assert s.headers['flashfood-app-info'] == flash_food.DEFAULT_APP_INFO
    assert s.headers['User-Agent'] == flash_food.DEFAULT_USER_AGENT


def test_make_session_requires_key():
    with pytest.raises(flash_food.FlashFoodError, match='FLASHFOOD_API_KEY'):
        flash_food.make_session(None)


def test_parse_item_converts_string_prices():
    assert flash_food.parse_item(raw_item(price='1.5', original='3')) == {
        'id': 'i1', 'name': "NN ENGLISH MUFFIN WW 6'S", 'price': 1.5,
        'original_price': 3.0, 'image_url': 'https://img.flashfood.com/products/i1.jpeg'}


def test_get_stores_sends_location_in_metres_and_parses_items(session):
    body = {'status': 'success', 'data': [
        {'id': 's1', 'name': 'Dennis No Frills Coquitlam', 'items': [raw_item('a'), raw_item('b')]},
        {'id': 's2', 'name': 'Buy-Low Foods - Pinetree', 'items': []},
    ]}
    with mock.patch.object(session, 'get', return_value=response(json_body=body)) as get:
        stores = flash_food.get_stores(session, 49.2568, -122.8255, 5)

    url = get.call_args.args[0]
    params = get.call_args.kwargs['params']
    assert url == 'https://app.shopper.flashfood.com/api/v1/stores'
    assert params['searchLatitude'] == 49.2568 and params['searchLongitude'] == -122.8255
    assert params['maxDistance'] == 5000
    assert params['includeItems'] == 'true'
    assert get.call_args.kwargs['timeout'] == flash_food.TIMEOUT
    assert [s['name'] for s in stores] == ['Dennis No Frills Coquitlam', 'Buy-Low Foods - Pinetree']
    assert [i['id'] for i in stores[0]['items']] == ['a', 'b']
    assert stores[0]['items'][0]['price'] == 1.5
    assert stores[1]['items'] == []


def test_get_stores_fetches_items_for_stores_returned_without_them(session):
    stores_body = {'status': 'success', 'data': [{'id': 's9', 'name': 'Far Store'}]}
    items_body = {'status': 'success', 'data': [raw_item('z')]}
    with mock.patch.object(session, 'get', side_effect=[response(json_body=stores_body),
                                                        response(json_body=items_body)]) as get:
        stores = flash_food.get_stores(session, 1, 2, 3)
    assert get.call_args_list[1].args[0].endswith('/stores/s9/items')
    assert [i['id'] for i in stores[0]['items']] == ['z']


@pytest.mark.parametrize('resp, message', [
    (response(403, {'message': 'Access Forbidden'}), 'FLASHFOOD_API_KEY'),
    (response(400, {'error': 'Please update your app. This version is no longer supported'},
              text='{"error": "Please update your app. This version is no longer supported"}'),
     'FLASHFOOD_APP_INFO'),
    (response(500, text='boom'), '500'),
    (response(200, text='<html>'), 'non-JSON'),
    (response(200, {'status': 'error', 'data': []}), 'unexpected body'),
])
def test_get_stores_raises_clear_errors(session, resp, message):
    with mock.patch.object(session, 'get', return_value=resp):
        with pytest.raises(flash_food.FlashFoodError, match=message):
            flash_food.get_stores(session, 1, 2, 3)


def test_get_stores_wraps_network_errors(session):
    with mock.patch.object(session, 'get', side_effect=requests.ConnectionError('down')):
        with pytest.raises(flash_food.FlashFoodError, match='ConnectionError'):
            flash_food.get_stores(session, 1, 2, 3)


@pytest.mark.parametrize('value, expected', [
    (None, []), ('', []), (' , ', []),
    ('5d0bd76b8894a4ebbfd7048a', ['5d0bd76b8894a4ebbfd7048a']),
    ('a, b ,c', ['a', 'b', 'c']),
])
def test_parse_store_ids(value, expected):
    assert flash_food.parse_store_ids(value) == expected


STORES = [{'id': 'a', 'name': 'A', 'items': []}, {'id': 'b', 'name': 'B', 'items': []},
          {'id': 'c', 'name': 'C', 'items': []}]


def test_select_stores_without_ids_keeps_all():
    assert flash_food.select_stores(STORES, []) == STORES


def test_select_stores_keeps_only_configured_ids():
    assert [s['id'] for s in flash_food.select_stores(STORES, ['c', 'a'])] == ['a', 'c']


def test_select_stores_warns_about_ids_out_of_range(caplog):
    assert [s['id'] for s in flash_food.select_stores(STORES, ['a', 'zzz'])] == ['a']
    assert 'zzz' in caplog.text


def test_item_link_defaults_to_the_store_page_in_the_app():
    assert flash_food.item_link({'id': 'i1', 'store_id': 's1'}) == 'flashfoodapp://stores?id=s1'
    assert flash_food.item_link({'id': 'i1', 'store_id': 's1'}, '  ') == 'flashfoodapp://stores?id=s1'


def test_item_link_off():
    assert flash_food.item_link({'id': 'i1', 'store_id': 's1'}, 'off') is None


def test_item_link_template_fills_and_escapes_ids():
    link = flash_food.item_link({'id': 'a b', 'store_id': 's/1'},
                                'https://flashfood.app.link/?item={item_id}&store={store_id}')
    assert link == 'https://flashfood.app.link/?item=a%20b&store=s%2F1'


def test_item_link_bad_template_gives_no_link(caplog):
    assert flash_food.item_link({'id': 'i1'}, 'https://x/{nope}') is None
    assert 'not a valid template' in caplog.text
