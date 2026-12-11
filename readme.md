## Flashalerter

Polls FlashFood for discounted items at stores near a location and sends a Pushover alert for each new item or price drop.

### FlashFood API

FlashFood has no official public API. This uses the shopper API that the FlashFood mobile app calls
(`https://app.shopper.flashfood.com/api/v1`). It needs no FlashFood account, but every request must carry
the app's API key (`x-ff-api-key`) and identify as a supported app version.

The project was originally built on the older `api.flashfood.com` API documented at
[patcon/flashfood-api-docs](https://github.com/patcon/flashfood-api-docs). FlashFood has since retired that API,
and it now answers `400 "Please update your app. This version is no longer supported"`.

If runs start failing with:
- **403 / FLASHFOOD_API_KEY**: the key is wrong or FlashFood rotated it.
- **"unsupported app version" / FLASHFOOD_APP_INFO**: set `FLASHFOOD_APP_INFO` and `FLASHFOOD_USER_AGENT`
  to the values a current version of the app sends.

### Configuration

Set these in `.env` (see `.env.example`):

| Variable | Required | Purpose |
|---|---|---|
| `FLASHFOOD_API_KEY` | yes | FlashFood shopper API key |
| `FLASHFOOD_APP_INFO`, `FLASHFOOD_USER_AGENT` | no | Override the app version the client identifies as |
| `FLASHFOOD_STORE_IDS` | no | Comma-separated store ids to alert on. Unset: every store within range of the location in `main.py`. Ids not found within range are logged as warnings. |
| `PUSHOVER_APIKEY`, `PUSHOVER_USERKEYS` | yes | Pushover application token and comma-separated user keys |
| `DB_FILE` | yes | SQLite file used to remember items already alerted on |
| `LOG_LEVEL` | no | `info` (default), `debug`, ... |

### Development

```
make init   # install runtime and test dependencies
make test   # run the unit tests in tests/
```
