''' tests for the buy / maybe / skip classifier (the Anthropic client is faked: nothing is sent) '''
import json
from types import SimpleNamespace
from unittest import mock

import httpx2
import anthropic
import pytest

import classifier
import tracker


def item(item_id, name='Bread', price=1.5, original=3.0, store='No Frills'):
    return {'id': item_id, 'name': name, 'price': price, 'original_price': original,
            'store': store, 'image_url': None}


def api_response(results, stop_reason='end_turn', stop_details=None):
    text = json.dumps({'items': results}) if not isinstance(results, str) else results
    return SimpleNamespace(
        content=[SimpleNamespace(type='thinking', thinking=''), SimpleNamespace(type='text', text=text)],
        stop_reason=stop_reason, stop_details=stop_details,
        usage=SimpleNamespace(input_tokens=500, output_tokens=80))


def fake_client(*responses, side_effect=None):
    client = mock.Mock()
    client.messages.create.side_effect = side_effect or list(responses)
    return client


def make(mode=classifier.SHADOW, client=None, preferences='We buy bread.'):
    return classifier.Classifier(mode, preferences, client=client)


@pytest.mark.parametrize('value, expected', [
    (None, 'off'), ('', 'off'), ('Shadow', 'shadow'), (' filter ', 'filter'), ('on', 'off')])
def test_parse_mode(value, expected):
    assert classifier.parse_mode(value) == expected


def test_load_preferences(tmp_path, caplog):
    path = tmp_path / 'preferences.md'
    assert classifier.load_preferences(str(path)) is None
    path.write_text('  \n')
    assert classifier.load_preferences(str(path)) is None
    path.write_text('We buy bread.\n')
    assert classifier.load_preferences(str(path)) == 'We buy bread.'
    assert 'Cannot read preferences file' in caplog.text and 'is empty' in caplog.text


def test_off_without_preferences_or_api_key(monkeypatch):
    assert not make(preferences=None, client=mock.Mock()).enabled
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    assert not make(client=None).enabled
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'sk-test')
    assert make(client=None).enabled


def test_off_mode_never_calls_api():
    client = fake_client()
    judge = make(classifier.OFF, client)
    assert judge.classify([(item('a'), tracker.NEW)]) == {}
    client.messages.create.assert_not_called()


def test_describe_item():
    assert classifier.describe_item(item('a'), tracker.UPDATED) == {
        'id': 'a', 'name': 'Bread', 'store': 'No Frills', 'price': 1.5, 'alert': 'price drop',
        'original_price': 3.0, 'percent_off': 50}
    # no discount shown when there isn't one
    assert 'percent_off' not in classifier.describe_item(item('a', price=3.0), tracker.NEW)


def test_classify_request_and_verdicts():
    client = fake_client(api_response([
        {'id': 'a', 'verdict': 'buy', 'reason': ' Bread is a staple. '},
        {'id': 'b', 'verdict': 'skip', 'reason': 'Pet food.'},
        {'id': 'zzz', 'verdict': 'buy', 'reason': 'not an item we sent'},
    ]))
    judge = make(client=client, preferences='We buy bread. No pet food.')
    verdicts = judge.classify([(item('a'), tracker.NEW), (item('b', 'CAT FOOD'), tracker.NEW)])

    assert verdicts == {'a': ('buy', 'Bread is a staple.'), 'b': ('skip', 'Pet food.')}
    kwargs = client.messages.create.call_args.kwargs
    assert kwargs['model'] == 'claude-haiku-5-5'
    assert 'No pet food.' in kwargs['system']
    assert kwargs['output_config']['effort'] == 'low'
    assert kwargs['output_config']['format'] == {'type': 'json_schema', 'schema': classifier.OUTPUT_SCHEMA}
    assert 'CAT FOOD' in kwargs['messages'][0]['content']
    assert 'temperature' not in kwargs


def test_missing_verdicts_are_left_out(caplog):
    client = fake_client(api_response([{'id': 'a', 'verdict': 'maybe', 'reason': 'Unclear item.'}]))
    verdicts = make(client=client).classify([(item('a'), tracker.NEW), (item('b'), tracker.NEW)])
    assert verdicts == {'a': ('maybe', 'Unclear item.')}
    assert 'no verdict for [1] of [2]' in caplog.text


def test_large_runs_are_batched():
    alerts = [(item(f'i{n}'), tracker.NEW) for n in range(classifier.BATCH_SIZE + 5)]
    client = fake_client(
        api_response([{'id': f'i{n}', 'verdict': 'buy', 'reason': 'r'} for n in range(classifier.BATCH_SIZE)]),
        api_response([{'id': f'i{n}', 'verdict': 'skip', 'reason': 'r'}
                      for n in range(classifier.BATCH_SIZE, classifier.BATCH_SIZE + 5)]))
    verdicts = make(client=client).classify(alerts)
    assert client.messages.create.call_count == 2
    assert len(verdicts) == classifier.BATCH_SIZE + 5


@pytest.mark.parametrize('response', [
    api_response([], stop_reason='refusal', stop_details=SimpleNamespace(category='general_harms')),
    api_response('{"items": [{"id": "a", "verd', stop_reason='max_tokens'),
    api_response('not json'),
])
def test_bad_responses_fail_open(response, caplog):
    assert make(client=fake_client(response)).classify([(item('a'), tracker.NEW)]) == {}
    assert 'alerting as normal' in caplog.text


@pytest.mark.parametrize('error', [
    anthropic.APIConnectionError(request=httpx2.Request('POST', 'https://api.anthropic.com/v1/messages')),
    anthropic.APITimeoutError(request=httpx2.Request('POST', 'https://api.anthropic.com/v1/messages')),
    TypeError('Could not resolve authentication method'),
])
def test_api_errors_fail_open(error, caplog):
    assert make(client=fake_client(side_effect=error)).classify([(item('a'), tracker.NEW)]) == {}
    assert 'alerting as normal' in caplog.text


def test_route_shadow_sends_everything_annotated():
    judge = make(classifier.SHADOW, client=mock.Mock())
    assert judge.route('Bread $1.50', ('skip', 'Not on the list.')) == ('Bread $1.50\n⚪ Skip: Not on the list.', None)
    assert judge.route('Bread $1.50', None) == ('Bread $1.50', None)


def test_route_filter():
    judge = make(classifier.FILTER, client=mock.Mock())
    assert judge.route('Salmon $6.99', ('buy', 'Fish weekly.')) == ('Salmon $6.99\n🟢 Buy: Fish weekly.', 4)
    assert judge.route('Kale $1', ('maybe', 'Sometimes.')) == ('Kale $1\n🟡 Maybe: Sometimes.', 2)
    assert judge.route('Cat food $2', ('skip', 'No pets.')) is None
    # unclassified items alert as normal
    assert judge.route('Bread $1.50', None) == ('Bread $1.50', None)


def test_route_off_is_unchanged():
    judge = make(classifier.OFF)
    assert judge.route('Bread $1.50', ('skip', 'x')) == ('Bread $1.50', None)
