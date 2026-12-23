''' ntfy module: send alerts as ntfy push notifications (https://ntfy.sh)

Everyone subscribed to the topic in the ntfy app gets every alert, so adding or
removing a recipient happens in the app, not here. On the public ntfy.sh server
anyone who knows the topic name can read it, so use a long random name, or run
your own ntfy server with access control and set NTFY_TOKEN.
'''
import logging
import requests

DEFAULT_SERVER = 'https://ntfy.sh'

# (connect, read) timeout in seconds
TIMEOUT = (5, 30)


class NtfyError(Exception):
    ''' ntfy is not configured correctly. '''


class Notifier:
    ''' publishes messages to one ntfy topic '''

    def __init__(self, topic, server=None, token=None):
        if not topic:
            raise NtfyError('NTFY_TOPIC is not set.')
        self.topic = topic
        self.server = (server or DEFAULT_SERVER).rstrip('/')
        self.session = requests.Session()
        if token:
            self.session.headers['Authorization'] = f'Bearer {token}'

    def notify(self, title, message, image_url=None, click_url=None, tags=None, priority=None, actions=None):
        ''' publish one notification; returns True if the server accepted it.
        priority is ntfy's 1 (min) to 5 (max); unset means the default, 3.
        actions is a list of ntfy action buttons (at most 3). '''
        payload = {'topic': self.topic, 'title': title, 'message': message}
        if image_url:
            # ntfy shows an external URL as an image attachment; nothing is downloaded here
            payload['attach'] = image_url
        if click_url:
            payload['click'] = click_url
        if tags:
            payload['tags'] = list(tags)
        if priority:
            payload['priority'] = priority
        if actions:
            payload['actions'] = list(actions)[:3]

        try:
            response = self.session.post(self.server, json=payload, timeout=TIMEOUT)
        except requests.RequestException as e:
            logging.error(f'ntfy publish failed: {e.__class__.__name__}: {e}')
            return False

        if response.ok:
            return True
        hint = ''
        if response.status_code in (401, 403):
            hint = ' Check NTFY_TOKEN and the topic permissions.'
        elif response.status_code == 429:
            hint = ' Rate limited by the ntfy server.'
        logging.error(f'ntfy publish rejected: {response.status_code} {response.text[:300]}.{hint}')
        return False
