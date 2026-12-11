import os
import unittest
import pushover
from datetime import datetime

# Credentials come from the environment (same names as src/main.py).
# Never hardcode them here: this repository is public.
pushover_apikey = os.getenv('PUSHOVER_APIKEY')
pushover_userkeys = os.getenv('PUSHOVER_USERKEYS')
message = f'Test run at {datetime.now().replace(microsecond=0).isoformat()}'
itemImageURL = 'https://images.unsplash.com/photo-1574144611937-0df059b5ef3e'
itemId = '1'


@unittest.skipUnless(
    pushover_apikey and pushover_userkeys,
    'PUSHOVER_APIKEY and PUSHOVER_USERKEYS must be set to run Pushover tests')
class TestPushover(unittest.TestCase):

    def test_push_notification(self):
        dict = pushover.get_items(
            pushover_apikey,
            pushover_userkeys,
            message,
            itemImageURL,
            itemId)
        self.assertDictContainsSubset(response := dict)


if __name__ == '__main__':
    unittest.main()
