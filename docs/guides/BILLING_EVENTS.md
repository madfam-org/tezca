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
| `id`, `timestamp` | The message and when it was written, with a time zone. A time more than five minutes ahead of Tezca's clock is refused |
| `data.plan_id` | A Tezca plan. An ending of `_monthly`, `_yearly` or `_annual` is accepted. The end of a subscription already recorded is understood without it |
| `data.subscription_id` | The purchase. It stays the same until the plan ends, and buying again brings a new one |
| `data.buyer_janua_user_id` | The `sub` of the buyer in Janua, exactly as in their token. Required, except to end a subscription already recorded |
| `data.status` | `active`, or the event's own name (`created`, `updated`). Any other value is not a paid plan |

Other fields are ignored. An organization, a customer number or an email never stands in for the buyer.

## What each event does

| Event | Effect |
| --- | --- |
| `created` | Records the subscription for the buyer and raises their keys. A repeat changes nothing. If it is newer than the recorded end of the same reference, it is refused |
| `updated` | Changes the plan of an open subscription, if it is newer than the last event applied |
| `cancelled` | Ends the subscription for good, whatever order it arrives in, and lowers the keys it raised. If no purchase was recorded, it records the end and touches no key |

- An ended reference does not open again with `created`. A repeat can carry a new `id` and a later time, so a `created` written after the end may be a repeat or a plan the sender restored. It is answered 422 and stays with the sender. See «Restoring a plan».
- An event older than what was already applied does not change the plan. It does show a tier the plan once gave, so a key still at that tier comes down to what the person has now. The result is the same as if the events had arrived in order.
- For a plan that was already active before Tezca received its events, send `created` first. An end alone does not say which keys the plan had raised.
- With two open subscriptions, the better plan counts.
- An end reaches every key up to the best tier the subscription ever gave. A key above that was set by someone else, so a subscription leaves it alone.
- Keys made with another key follow the same person.
- Once a subscription is recorded for a person, open or ended, a new key takes its tier from that record and not from the access token. A token issued before the plan ended does not bring it back.
- So a person with a recorded plan who also has a better tier through an organization gets the plan's tier on a new key. An operator sets the better one by hand, and keys made with that key keep it.
- A plan changes a key's tier, not its scopes, which are set when the key is made. For bulk download after buying a plan that includes it, make a new key.

## Restoring a plan

A restore is a plan that ended and is active again under the same reference, for example after a payment dispute is settled. It needs its own event type, `subscription.restored`, with the same fields as `created` and the time of the restore in `timestamp`, the same on every repeat. Tezca does not apply it yet and answers 422 to it, so nothing is lost while the sender adds it. Until then, an operator raises the key by hand.

## Answers

| Status | Meaning | The sender should |
| --- | --- | --- |
| 200 `ok` | Applied | Stop |
| 200 `ignored` | Another product, or nothing new to apply | Stop |
| 422 | Not proven, or a purchase of a reference that already ended. `code` says which, and nothing changed | Keep the event and correct it |
| 403 | Wrong signature | Check the secret |
| 500 | No secret configured, or a failure | Retry later |

## Bodies that no longer change a tier

The older `{event, plan, user_id}` body has no message id, no time and no purchase reference, so a repeat looks the same as a new purchase. A subscription in that body is answered 422. It is read only for `trial.cc_provided`. Events on the billing stream are logged and change no key.

## Going back to an earlier build

Leave migrations `api.0040` and `api.0041` applied. An exit is written on the key itself, so an earlier build finds it already lowered, and it ignores the two new tables. Reversing the migration is refused while it holds any subscription, because that record is what keeps an ended plan closed.
