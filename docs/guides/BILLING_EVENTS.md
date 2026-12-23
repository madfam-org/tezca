# Billing events: how a paid plan reaches an API key

An API key belongs to one person. `POST /api/v1/billing/webhook/` raises that person's keys when they buy a Tezca plan and lowers them when the plan ends. This page is the contract for whoever sends the event, and the rules Tezca applies.

The code is `apps/api/subscriptions.py`; the tests are `tests/api/test_key_subscriptions.py`.

## The event

```json
{
  "type": "subscription.created",
  "id": "a unique id for this message",
  "timestamp": "2026-12-21T12:00:00.000Z",
  "data": {
    "plan_id": "tezca_essentials",
    "subscription_id": "the reference of this purchase",
    "buyer_janua_user_id": "the buyer's Janua subject",
    "status": "active"
  }
}
```

The header `X-Dhanam-Signature` carries the HMAC-SHA256 of the raw body in hexadecimal, with or without the `sha256=` prefix.

| Field | Meaning |
| --- | --- |
| `type` | `subscription.created`, `subscription.updated` or `subscription.cancelled` |
| `id`, `timestamp` | The message and when it was written, with a time zone |
| `data.plan_id` | A Tezca plan. An ending of `_monthly`, `_yearly` or `_annual` is accepted |
| `data.subscription_id` | The purchase. It stays the same until the plan ends, and buying again brings a new one |
| `data.buyer_janua_user_id` | The `sub` of the buyer in Janua, exactly as in their token. Required, except to end a subscription already recorded |
| `data.status` | `active`, or the event's own name (`created`, `updated`). Any other value is not a paid plan |

Other fields are ignored. An organization, a customer number or an email never stands in for the buyer.

## What each event does

| Event | Effect |
| --- | --- |
| `created` | Records the subscription for the buyer and raises their keys. A repeat changes nothing |
| `updated` | Changes the plan of an open subscription, if it is newer than the last event applied |
| `cancelled` | Ends the subscription for good and lowers the keys, whatever order it arrives in |

- An ended reference never opens again. This is what stops an old purchase from returning, because a repeat can carry a new `id` and a later time.
- With two open subscriptions, the better plan counts.
- A key whose tier is above the person's plan was set by someone else, so a subscription leaves it alone.
- Keys made with another key follow the same person.
- A new key takes its tier from the recorded subscription once there is one. An access token issued before the plan ended does not bring it back.

## Answers

| Status | Meaning | The sender should |
| --- | --- | --- |
| 200 `ok` | Applied | Stop |
| 200 `ignored` | Another product, or nothing new to apply | Stop |
| 422 | Not proven. `code` says what is missing, and nothing changed | Keep the event and correct it |
| 403 | Wrong signature | Check the secret |
| 500 | No secret configured, or a failure | Retry later |

## Bodies that no longer change a tier

The older `{event, plan, user_id}` body has no message id, no time and no purchase reference, so a repeat looks the same as a new purchase. A subscription in that body is answered 422. It is read only for `trial.cc_provided`. Events on the billing stream are logged and change no key.

## Going back to an earlier build

Leave migration `api.0040` applied. An exit is written on the key itself, so an earlier build finds it already lowered, and it ignores the two new tables. Reversing the migration is refused while it holds any subscription, because that record is what keeps an ended plan closed.
