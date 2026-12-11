## Flashalerter

Polls FlashFood for discounted items at stores near a location and sends an [ntfy](https://ntfy.sh) push notification for each new item or price drop.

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
| `NTFY_TOPIC` | yes | ntfy topic to publish alerts to. Everyone subscribed to it in the ntfy app gets every alert. On the public ntfy.sh server anyone who knows the name can read it, so use a long random name. |
| `NTFY_URL` | no | ntfy server (default `https://ntfy.sh`) |
| `NTFY_TOKEN` | no | ntfy access token, for a protected topic on a self-hosted or paid server |
| `DB_FILE` | yes | SQLite file used to remember items already alerted on |
| `LOG_LEVEL` | no | `info` (default), `debug`, ... |

### Getting alerts

Install the ntfy app ([Android](https://play.google.com/store/apps/details?id=io.heckel.ntfy), [iOS](https://apps.apple.com/app/ntfy/id1625396347)) and subscribe to the `NTFY_TOPIC` topic on the `NTFY_URL` server. To stop someone getting alerts, they unsubscribe; to cut everyone off, change the topic.

### Development

```
make init   # install runtime and test dependencies
make test   # run the unit tests in tests/
```
