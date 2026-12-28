## Flashalerter

Polls FlashFood for discounted items at stores near a location and sends an [ntfy](https://ntfy.sh) push notification for each new item or price drop. Optionally, Claude Haiku labels each item buy, maybe or skip against the household's preferences (see [Buy / skip classifier](#buy--skip-classifier)).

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
| `FLASHFOOD_ITEM_LINK` | no | What the **🏪 Open in FlashFood** button on alerts opens, as a template using `{item_id}` and `{store_id}`. Default `flashfoodapp://stores?id={store_id}`, the item's store page in the app: the app has no link to a single item. `off` removes the button. |
| `FLASHFOOD_STORE_IDS` | no | Comma-separated store ids to alert on. Unset: every store within range of the location in `main.py`. Ids not found within range are logged as warnings. |
| `NTFY_TOPIC` | yes | ntfy topic to publish alerts to. Everyone subscribed to it in the ntfy app gets every alert. On the public ntfy.sh server anyone who knows the name can read it, so use a long random name. |
| `NTFY_URL` | no | ntfy server (default `https://ntfy.sh`) |
| `NTFY_TOKEN` | no | ntfy access token, for a protected topic on a self-hosted or paid server |
| `NTFY_FEEDBACK_TOPIC` | no | Second ntfy topic for the 👍/👎 buttons on alerts: see [Feedback](#feedback). Don't subscribe to it. |
| `CLASSIFIER_MODE` | no | `off` (default), `shadow` or `filter`: see [Buy / skip classifier](#buy--skip-classifier) |
| `ANTHROPIC_API_KEY` | with the classifier | Anthropic API key for the classifier |
| `PREFERENCES_FILE` | no | Household preferences for the classifier (default `/config/preferences.md`, i.e. `config/preferences.md` next to `docker-compose.yml`) |
| `DB_FILE` | yes | SQLite file used to remember items already alerted on |
| `LOG_LEVEL` | no | `info` (default), `debug`, ... |

### Getting alerts

Install the ntfy app ([Android](https://play.google.com/store/apps/details?id=io.heckel.ntfy), [iOS](https://apps.apple.com/app/ntfy/id1625396347)) and subscribe to the `NTFY_TOPIC` topic on the `NTFY_URL` server. To stop someone getting alerts, they unsubscribe; to cut everyone off, change the topic.

### Buy / skip classifier

Each run, the new and repriced items go to Claude Haiku (`claude-haiku-5-5`) in one request, together with
`config/preferences.md`, a plain-English description of what the household buys and doesn't. Claude labels each
item **buy**, **maybe** or **skip** with a short reason. Runs with nothing new make no request. At Haiku's prices
this costs well under a dollar a month; each request's token counts are logged.

1. Copy `config/preferences.example.md` to `config/preferences.md` and edit it. It's re-read every run.
   `config/preferences.md` is gitignored.
2. Set `ANTHROPIC_API_KEY` and `CLASSIFIER_MODE=shadow` in `.env`.
3. In **shadow** mode every item still alerts, with a line such as `🟢 Buy: you buy fish weekly` added, so you can
   see how well it judges. Every verdict is also logged (`grep Classifier log/*.log`).
4. When you trust it, set `CLASSIFIER_MODE=filter`: buy alerts at high priority, maybe at low priority (no sound
   on most phones), and skip isn't sent but is still logged with its reason.

#### Feedback

With `NTFY_FEEDBACK_TOPIC` set, every alert has **👍** and **👎** buttons. Tapping one dismisses the alert, and the
phone posts the vote to the feedback topic. Each run reads the new votes and stores the latest one per item.
The classifier then sees the 30 most recent votes as examples, and they outrank the written preferences for
similar items. Each vote is logged with what the classifier had said (`grep Feedback log/*.log`), which shows
how often it agrees with you before you switch to `filter`.

ntfy.sh keeps messages for 12 hours, so votes made overnight are read on the first morning run. Anyone who
knows the alert topic can see the feedback topic's name in the buttons, so keep both topics private.

It fails open: if the key or preferences file is missing, the API call fails or is refused, or an item gets no
verdict, the item alerts exactly as it would with the classifier off.

### Deployment

Merging to `master` is shipping:

1. GitHub Actions (`.github/workflows/test.yml`) builds the Docker image and runs the tests inside it, on every PR and on every push to `master`.
2. On nuc01, `deploy/nuc01-deploy.sh` runs from cron every 5 minutes. When `master` has a new commit whose `test` check passed, it fast-forwards `~/flashalerter` to it and builds `nomadicj/flashalerter:<sha>`, also tagged `:beta`. Deploy messages go to `~/flashalerter-deploy.log`.
3. The flashalerter cron job (`make deploy`) starts the `:beta` image on its next run.

nuc01 only reads from GitHub. Nothing on GitHub can reach it, so the public repo's PRs can't run code there.
The 5 newest commit images are kept. Roll back with `docker tag nomadicj/flashalerter:<old sha> nomadicj/flashalerter:beta`.
The next merge to `master` deploys over a rollback.

Secrets (`.env`) and `config/preferences.md` exist only on nuc01.

### Development

```
make init   # install runtime and test dependencies
make test   # run the unit tests in tests/
```
