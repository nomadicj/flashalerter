''' tests for 👍/👎 feedback (ntfy is mocked: nothing is sent or read over the network) '''
import json
import logging
import sqlite3
import time
from unittest import mock

import pytest
import requests

import classifier
import db
import feedback
import ntfy


@pytest.fixture
def conn():
    connection = sqlite3.connect(':memory:')
    db.create_table(connection)
    return connection


def item(item_id='a', name='SALMON FILLET', price=6.99, original=14.0, store='RCSS Coquitlam'):
    return {'id': item_id, 'name': name, 'price': price, 'original_price': original, 'store': store}


def poll_response(*events, status=200):
    resp = mock.Mock()
    resp.ok, resp.status_code = status == 200, status
    resp.text = '\n'.join(json.dumps(e) for e in events)
    return resp


def vote_event(item_id, vote, at, event='message'):
    return {'event': event, 'time': at, 'message': json.dumps({'item_id': item_id, 'vote': vote})}


def test_buttons():
    up, down = feedback.buttons(None, 'fa-feedback-xyz', 'abc')
    assert up['action'] == 'http' and up['method'] == 'POST' and up['clear'] is True
    assert up['url'] == 'https://ntfy.sh/fa-feedback-xyz'
    assert json.loads(up['body']) == {'item_id': 'abc', 'vote': 'up'}
    assert json.loads(down['body']) == {'item_id': 'abc', 'vote': 'down'}
    assert feedback.buttons('https://ntfy.example.org/', 't', 'abc')[0]['url'] == 'https://ntfy.example.org/t'


def test_no_buttons_without_feedback_topic():
    assert feedback.buttons(None, None, 'abc') == []


@pytest.mark.parametrize('text, expected', [
    ('{"item_id": "a", "vote": "up"}', ('a', 'up')),
    ('{"item_id": "a", "vote": "down"}', ('a', 'down')),
    ('{"item_id": "a", "vote": "maybe"}', None),
    ('{"item_id": "", "vote": "up"}', None),
    ('{"item_id": 5, "vote": "up"}', None),
    ('["a", "up"]', None),
    ('hello', None),
])
def test_parse_vote(text, expected):
    assert feedback.parse_vote(text) == expected


def test_collect_stores_latest_vote_per_alerted_item(conn, caplog):
    caplog.set_level(logging.INFO)
    db.record_alert(conn, item('a'), ('maybe', 'unsure'))
    db.record_alert(conn, item('b', 'CAT FOOD'))
    notifier = ntfy.Notifier('alerts')
    now = int(time.time())
    events = [
        {'event': 'open', 'time': now - 100},
        vote_event('a', 'down', now - 90),
        vote_event('a', 'up', now - 10),        # newer vote wins
        vote_event('b', 'down', now - 50),
        vote_event('zzz', 'up', now - 40),      # never alerted: ignored
        {'event': 'message', 'time': now - 30, 'message': 'spam'},
    ]
    with mock.patch.object(notifier.session, 'get', return_value=poll_response(*events)) as get:
        assert feedback.collect(conn, notifier, 'fb') == 3

    assert get.call_args.args[0] == 'https://ntfy.sh/fb/json'
    assert get.call_args.kwargs['params']['poll'] == '1'
    assert db.get_meta(conn, 'feedback_since') == str(now - 10)
    votes = {v['name']: v['vote'] for v in db.recent_votes(conn, 10)}
    assert votes == {'SALMON FILLET': 'up', 'CAT FOOD': 'down'}
    assert 'classifier said maybe' in caplog.text and 'unknown item [zzz]' in caplog.text


def test_collect_resumes_from_last_seen_time(conn):
    db.set_meta(conn, 'feedback_since', '500')
    notifier = ntfy.Notifier('alerts')
    with mock.patch.object(notifier.session, 'get', return_value=poll_response()) as get:
        feedback.collect(conn, notifier, 'fb')
    assert get.call_args.kwargs['params']['since'] == '500'
    assert db.get_meta(conn, 'feedback_since') == '500'


def test_older_vote_does_not_replace_newer(conn):
    db.record_alert(conn, item('a'))
    db.save_vote(conn, 'a', 'up', 300)
    db.save_vote(conn, 'a', 'down', 200)
    assert db.recent_votes(conn, 10)[0]['vote'] == 'up'


@pytest.mark.parametrize('result', [requests.ConnectionError('down'), poll_response(status=500)])
def test_collect_failures_are_logged_not_raised(conn, caplog, result):
    notifier = ntfy.Notifier('alerts')
    kwargs = {'side_effect': result} if isinstance(result, Exception) else {'return_value': result}
    with mock.patch.object(notifier.session, 'get', **kwargs):
        assert feedback.collect(conn, notifier, 'fb') == 0
    assert 'Feedback:' in caplog.text


def test_collect_does_nothing_without_topic(conn):
    notifier = ntfy.Notifier('alerts')
    with mock.patch.object(notifier.session, 'get') as get:
        assert feedback.collect(conn, notifier, None) == 0
    get.assert_not_called()


def test_votes_reach_the_classifier_prompt(conn):
    db.record_alert(conn, item('a'), ('maybe', 'unsure'))
    db.record_alert(conn, item('b', 'KALE BUNCH', 1.0, 1.2))
    db.save_vote(conn, 'a', 'up', 300)
    db.save_vote(conn, 'b', 'down', 200)

    client = mock.Mock()
    client.messages.create.side_effect = Exception('stop after capturing the request')
    judge = classifier.Classifier(classifier.SHADOW, 'We buy fish.', client=client)
    judge.classify([(item('c', 'TROUT'), 'new')], feedback.examples(conn))

    system = client.messages.create.call_args.kwargs['system']
    assert '<household_feedback>' in system
    assert '👍 SALMON FILLET at RCSS Coquitlam, $6.99 (50% off) (you said maybe)' in system
    assert '👎 KALE BUNCH at RCSS Coquitlam, $1.00 (17% off)' in system
    assert system.index('SALMON') < system.index('KALE')   # newest first


def test_no_feedback_block_without_votes():
    client = mock.Mock()
    client.messages.create.side_effect = Exception('stop')
    judge = classifier.Classifier(classifier.SHADOW, 'We buy fish.', client=client)
    judge.classify([(item('c'), 'new')], [])
    assert '<household_feedback>' not in client.messages.create.call_args.kwargs['system']
