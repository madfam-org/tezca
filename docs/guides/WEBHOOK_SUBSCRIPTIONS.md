# Subscribing a service to Tezca's webhooks

There are two ways, and they differ in who reads the signing secret.

| Way | Who makes the secret | Who sees it |
|---|---|---|
| `POST /api/v1/webhooks/` with an API key | Tezca | Whoever calls: it is in the answer, once |
| `subscribe_webhook`, for our own services | The secrets store | Nobody |

Each message is a `POST` with `X-Tezca-Event` and `X-Tezca-Signature: sha256=<hex>`, the HMAC-SHA256 of the raw body.
It is tried four times within seconds, and ten messages in a row that fail turn the subscription off.
Only an answer between 200 and 299 counts as received, and a redirect is not followed.

A subscription made with an API key lasts as long as that key and a plan that includes webhooks. Revoking the key ends
its messages. A key limited to some subjects receives the laws of those subjects.

## With a secret that nobody reads

**What has to exist first.** The secret, generated in the secrets store, and the Kubernetes Secret `tezca-webhook-secrets`
with one key for each subscriber, named `WEBHOOK_SECRET_<SUBSCRIBER>`. Platform infrastructure declares it, not this
repository: nothing here names a consumer. `k8s/production/tezca-api-deployment.yaml` mounts that Secret, and a one-off job
of `tezca-api` copies its environment, so the next job reads a new secret without restarting the API.

Each step is a one-off job of its own. Read what one printed before running the next.

```bash
python manage.py subscribe_webhook --name "Example: law changes" --email ops@example.com --url https://api.example.com/webhooks/tezca --events version.created --laws lft,cff --secret-env WEBHOOK_SECRET_EXAMPLE
```

It prints what it would do and writes nothing. The same with `--apply` creates the subscription, or updates the one that
URL has. It prints neither the secret nor the API key it makes, which is not active and opens nothing.

```bash
python manage.py resend_law_version --url https://api.example.com/webhooks/tezca --law-id lft
```

It prints the `version.created` of that law's latest stored version. With `--send` it sends it to that subscriber alone,
signed, and says whether it was accepted. Choose a law whose latest version the receiver already knows, so that it notes the
message and tells nobody of a change that is not news.

**To change the secret:** generate a new one, wait until both sides have it, and run `subscribe_webhook … --apply` again.
Between the two, the receiver refuses what Tezca sends.

**To turn it on again** after ten failures: the same command.
