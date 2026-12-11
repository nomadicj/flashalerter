''' tests for Pushover notifications (requests.post is mocked: nothing is sent) '''
from unittest import mock

import pytest
import requests

import pushover


@pytest.fixture
def image(tmp_path):
    path = tmp_path / 'item.jpg'
    path.write_bytes(b'\xff\xd8fake')
    return str(path)


def ok(status=200, text='{"status":1}'):
    resp = mock.Mock()
    resp.status_code, resp.text = status, text
    return resp


def test_push_notification_sends_message_with_timeout_and_closes_file(image):
    with mock.patch('pushover.requests.post', return_value=ok()) as post:
        assert pushover.push_notification('app-token', 'user-key', 'Store', 'Bread $1.50', image)
    kwargs = post.call_args.kwargs
    assert post.call_args.args[0] == pushover.PUSHOVER_URL
    assert kwargs['data'] == {'token': 'app-token', 'user': 'user-key', 'title': 'Store', 'message': 'Bread $1.50'}
    assert kwargs['timeout'] == pushover.TIMEOUT
    name, handle, content_type = kwargs['files']['attachment']
    assert content_type == 'image/jpeg'
    assert handle.closed


def test_png_placeholder_is_sent_as_png(tmp_path):
    png = tmp_path / 'no-image-available.png'
    png.write_bytes(b'\x89PNG')
    with mock.patch('pushover.requests.post', return_value=ok()) as post:
        pushover.push_notification('t', 'u', 'Store', 'msg', str(png))
    assert post.call_args.kwargs['files']['attachment'][2] == 'image/png'


def test_rejected_notification_returns_false_and_logs_body(image, caplog):
    with mock.patch('pushover.requests.post', return_value=ok(400, '{"user":"invalid"}')):
        assert not pushover.push_notification('t', 'user-key-1234', 'S', 'm', image)
    assert '{"user":"invalid"}' in caplog.text
    assert 'user-key-1234' not in caplog.text  # keys are redacted in logs


@pytest.mark.parametrize('error', [requests.Timeout('slow'), requests.ConnectionError('down')])
def test_network_errors_return_false_instead_of_raising(image, error):
    with mock.patch('pushover.requests.post', side_effect=error):
        assert not pushover.push_notification('t', 'u', 'S', 'm', image)


def test_missing_image_returns_false(tmp_path):
    with mock.patch('pushover.requests.post') as post:
        assert not pushover.push_notification('t', 'u', 'S', 'm', str(tmp_path / 'gone.jpg'))
    post.assert_not_called()


def test_notify_sends_to_every_user_even_if_one_fails(image):
    with mock.patch('pushover.requests.post', side_effect=[requests.Timeout('slow'), ok()]) as post:
        assert not pushover.notify('t', ['u1', 'u2'], 'S', 'm', image)
    assert [c.kwargs['data']['user'] for c in post.call_args_list] == ['u1', 'u2']
