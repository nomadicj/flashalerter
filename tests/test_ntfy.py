''' tests for ntfy notifications (the HTTP call is mocked: nothing is sent) '''
from unittest import mock

import pytest
import requests

import ntfy


def response(status=200, text='{"id":"abc"}'):
    resp = mock.Mock()
    resp.status_code, resp.text, resp.ok = status, text, 200 <= status < 400
    return resp


def test_requires_topic():
    with pytest.raises(ntfy.NtfyError, match='NTFY_TOPIC'):
        ntfy.Notifier(None)


def test_publishes_json_to_server_root_with_image_url():
    notifier = ntfy.Notifier('flashalerter-test')
    with mock.patch.object(notifier.session, 'post', return_value=response()) as post:
        assert notifier.notify('RCSS Coquitlam', 'Bread $1.50 (50% off $3.00)',
                               image_url='https://img.flashfood.com/x.jpeg', tags=['shopping_cart'])
    assert post.call_args.args[0] == 'https://ntfy.sh'
    assert post.call_args.kwargs['json'] == {
        'topic': 'flashalerter-test', 'title': 'RCSS Coquitlam', 'message': 'Bread $1.50 (50% off $3.00)',
        'attach': 'https://img.flashfood.com/x.jpeg', 'tags': ['shopping_cart']}
    assert post.call_args.kwargs['timeout'] == ntfy.TIMEOUT
    assert 'Authorization' not in notifier.session.headers


def test_omits_optional_fields():
    notifier = ntfy.Notifier('t')
    with mock.patch.object(notifier.session, 'post', return_value=response()) as post:
        notifier.notify('S', 'm')
    assert post.call_args.kwargs['json'] == {'topic': 't', 'title': 'S', 'message': 'm'}


def test_self_hosted_server_and_token():
    notifier = ntfy.Notifier('t', server='https://ntfy.example.org/', token='tk_secret')
    assert notifier.server == 'https://ntfy.example.org'
    assert notifier.session.headers['Authorization'] == 'Bearer tk_secret'


@pytest.mark.parametrize('status, hint', [(403, 'NTFY_TOKEN'), (429, 'Rate limited'), (500, '')])
def test_rejections_return_false_and_log(caplog, status, hint):
    notifier = ntfy.Notifier('t', token='tk_secret')
    with mock.patch.object(notifier.session, 'post', return_value=response(status, '{"error":"x"}')):
        assert not notifier.notify('S', 'm')
    assert str(status) in caplog.text and hint in caplog.text
    assert 'tk_secret' not in caplog.text


@pytest.mark.parametrize('error', [requests.Timeout('slow'), requests.ConnectionError('down')])
def test_network_errors_return_false(error):
    notifier = ntfy.Notifier('t')
    with mock.patch.object(notifier.session, 'post', side_effect=error):
        assert not notifier.notify('S', 'm')


def test_priority_is_sent_when_set():
    notifier = ntfy.Notifier('t')
    with mock.patch.object(notifier.session, 'post', return_value=response()) as post:
        notifier.notify('S', 'm', priority=4)
    assert post.call_args.kwargs['json']['priority'] == 4


def test_actions_are_sent_and_capped_at_three():
    notifier = ntfy.Notifier('t')
    actions = [{'action': 'view', 'label': str(n), 'url': 'https://x'} for n in range(4)]
    with mock.patch.object(notifier.session, 'post', return_value=response()) as post:
        notifier.notify('S', 'm', actions=actions)
    assert post.call_args.kwargs['json']['actions'] == actions[:3]
