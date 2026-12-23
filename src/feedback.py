''' Feedback module: 👍 / 👎 buttons on alerts, and reading the votes back

Each alert gets two ntfy action buttons. Tapping one makes the phone publish a
small JSON message, e.g. {"item_id": "abc", "vote": "up"}, to a second ntfy topic
(NTFY_FEEDBACK_TOPIC). Nobody subscribes to that topic: each run reads the new
messages from it, stores the latest vote per item, and gives the most recent
votes to the classifier as examples of what the household does and doesn't want.

The phone sends the vote without credentials, so the feedback topic must accept
anonymous publishing (true for any topic on the public ntfy.sh server). Like the
alert topic, its name is the only protection: use a long random name.
ntfy.sh keeps messages for 12 hours, which covers the overnight gap between runs.
'''
import json
import logging
import time

import requests

import db
import ntfy

UP, DOWN = 'up', 'down'

# how many recent votes the classifier sees as examples
EXAMPLES = 30

LABELS = {UP: '👍', DOWN: '👎'}


def buttons(server, topic, item_id):
    ''' the ntfy action buttons for one alert: 👍 and 👎 (empty without a feedback topic) '''
    if not topic:
        return []
    url = f"{(server or ntfy.DEFAULT_SERVER).rstrip('/')}/{topic}"
    return [
        {'action': 'http', 'label': LABELS[vote], 'url': url, 'method': 'POST',
         'body': json.dumps({'item_id': str(item_id), 'vote': vote}), 'clear': True}
        for vote in (UP, DOWN)
    ]


def collect(conn, notifier, topic):
    ''' read new votes from the feedback topic into the DB; returns how many were stored '''
    if not topic:
        return 0
    since = db.get_meta(conn, 'feedback_since') or str(int(time.time()) - 12 * 3600)
    try:
        response = notifier.session.get(
            f'{notifier.server}/{topic}/json', params={'poll': '1', 'since': since}, timeout=ntfy.TIMEOUT)
    except requests.RequestException as e:
        logging.error(f'Feedback: could not read the feedback topic: {e.__class__.__name__}: {e}')
        return 0
    if not response.ok:
        logging.error(f'Feedback: reading the feedback topic returned {response.status_code}: {response.text[:200]}')
        return 0

    stored, newest = 0, int(since)
    for line in response.text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get('event') != 'message':
            continue
        voted_at = int(event.get('time', 0))
        newest = max(newest, voted_at)
        vote = parse_vote(event.get('message', ''))
        if vote is None:
            logging.warning(f"Feedback: ignored a message that isn't a vote: [{event.get('message', '')[:100]}]")
            continue
        item_id, choice = vote
        alert = db.get_alert(conn, item_id)
        if alert is None:
            logging.warning(f'Feedback: ignored a vote for unknown item [{item_id}].')
            continue
        db.save_vote(conn, item_id, choice, voted_at)
        stored += 1
        said = f" (classifier said {alert['verdict']})" if alert['verdict'] else ''
        logging.info(f"Feedback: {LABELS[choice]} on [{alert['name']}] at [{alert['store']}]{said}.")

    # ntfy's "since" is inclusive, so the newest vote is read again next time: harmless, votes are upserts
    db.set_meta(conn, 'feedback_since', str(newest))
    return stored


def parse_vote(text):
    ''' (item_id, vote) from a feedback message, or None if it isn't a valid vote '''
    try:
        body = json.loads(text)
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    item_id, vote = body.get('item_id'), body.get('vote')
    if not isinstance(item_id, str) or not 0 < len(item_id) <= 100 or vote not in (UP, DOWN):
        return None
    return item_id, vote


def examples(conn):
    ''' the most recent votes, for the classifier prompt '''
    return db.recent_votes(conn, EXAMPLES)
