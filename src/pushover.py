import logging
import mimetypes
import requests

PUSHOVER_URL = 'https://api.pushover.net/1/messages.json'

# (connect, read) timeout in seconds
TIMEOUT = (5, 30)


def _redact(secret):
    ''' return a log-safe form of a secret, showing only its last 4 characters '''
    if not secret:
        return '<unset>'
    return f'...{str(secret)[-4:]}'


def notify(pushover_apikey, pushover_userkeys, title, message, itemImageFileName):
    ''' notify every user; returns True if all notifications were accepted '''
    results = [
        push_notification(pushover_apikey, pushover_userkey, title, message, itemImageFileName)
        for pushover_userkey in pushover_userkeys
    ]
    return all(results)


def push_notification(
        pushover_apikey,
        pushover_userkey,
        title,
        message,
        itemImageFileName
        ):
    ''' push one notification to the Pushover api; returns True if it was accepted '''
    logging.debug(f'Pushover ApiKey [{_redact(pushover_apikey)}] with UserKey [{_redact(pushover_userkey)}].')

    content_type = mimetypes.guess_type(itemImageFileName)[0] or 'application/octet-stream'
    try:
        with open(itemImageFileName, 'rb') as image:
            pushover_response = requests.post(
                PUSHOVER_URL,
                data={
                    "token": pushover_apikey,
                    "user": pushover_userkey,
                    "title": title,
                    "message": message
                },
                files={"attachment": (itemImageFileName, image, content_type)},
                timeout=TIMEOUT,
            )
    except (OSError, requests.RequestException) as e:
        logging.error(f'PushOver notification to user [{_redact(pushover_userkey)}] failed: {e.__class__.__name__}: {e}')
        return False

    if pushover_response.status_code == 200:
        return True

    logging.error(
        f'PushOver response abnormal for user [{_redact(pushover_userkey)}]: '
        f'status_code = {pushover_response.status_code}, body = {pushover_response.text[:300]}')
    return False
