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
| `type` | `subscription.created`, `subscription.updated`, `subscription.cancelled` or `subscription.restored` |
| `id`, `timestamp` | The message and when it was written, with a time zone. A time more than five minutes ahead of Tezca's clock is refused |
| `data.plan_id` | A Tezca plan. An ending of `_monthly`, `_yearly` or `_annual` is accepted. The end of a subscription already recorded is understood without it |
| `data.subscription_id` | The purchase. It stays the same until the plan ends, and buying again brings a new one |
| `data.buyer_janua_user_id` | The `sub` of the buyer in Janua, exactly as in their token. Required, except to end a subscription already recorded |
| `data.status` | `active`, or the event's own name (`created`, `updated`, `restored`). Any other value is not a paid plan |

Other fields are ignored. An organization, a customer number or an email never stands in for the buyer.

## Who buys each plan

| Plan | Bought by | How it reaches the website | How it reaches API keys |
| --- | --- | --- | --- |
| Essentials | The person who pays | Janua writes it on that person, and their token carries it | This event raises their keys. It needs no organization |
| Academic, Institutional | An organization | Janua writes it on the organization, and the token of every member carries it | This event raises the keys of the person who paid. Another member's new key takes the plan from their token; a key they already had does not change |

The website reads only the `tezca_tier` of the token, so it does not matter to it whether a person or an organization holds the plan. What the third column does not cover yet: a key another member made under an organization's plan keeps that tier when the plan ends, until an operator lowers it, because no event names that member.

## Another product's notice

It changes nothing and nothing of it is kept, whatever the sender sends and although its signature is good. The plan must be one of Tezca's (`tezca_…`), or the purchase one recorded here. The answer is 200 `ignored`, so the sender does not repeat it, and the log has the type and the plan and nothing about the buyer. The same holds for `trial.cc_provided`.

## What each event does

| Event | Effect |
| --- | --- |
| `created` | Records the subscription for the buyer and raises their keys. A repeat changes nothing. If it is newer than the recorded end of the same reference, it is refused |
| `updated` | Changes the plan of an open subscription, if it is newer than the last event applied |
| `cancelled` | Ends the subscription, whatever order it arrives in, unless a later restore undid that end, and returns the keys it raised to their own tier. If no purchase was recorded, it records the end and touches no key |
| `restored` | Opens an ended subscription again and raises the keys. See «Restoring a plan» |

- An ended reference does not open again with `created`. A repeat can carry a new `id` and a later time, so a `created` written after the end proves nothing. It is answered 422 and stays with the sender. A restore has its own event.
- An event older than what was already applied does not change the plan. It does show a tier the plan once gave, so a key still at that tier comes down to what the person has now, unless an operator set it. The result is the same as if the events had arrived in order.
- For a plan that was already active before Tezca received its events, send `created` first. An end alone does not say which keys the plan had raised.
- With two open subscriptions, the better plan counts.
- When no plan is open, a key returns to its own tier. See «The tier a key returns to».
- While a plan is open, a key has the better of the plan's tier and its own. A plan never lowers a tier an operator set.
- Keys made with another key follow the same person.
- Once a subscription is recorded for a person, open or ended, a new key takes its tier from that record and not from the access token. A token issued before the plan ended does not bring it back.
- So a person with a recorded plan who also has a better tier through an organization gets the plan's tier on a new key. An operator sets the better one by hand, and keys made with that key follow it.
- A plan changes a key's tier, not its scopes, which are set when the key is made. For bulk download after buying a plan that includes it, make a new key.

## The tier a key returns to

| How the key got its tier | When the plan ends |
| --- | --- |
| An operator set it (admin API or `provision_api_key`) | Returns to that tier, always |
| It had a lower tier when the first plan raised it, for example `community` | Returns to that tier, unless a plan of the same person gave it too |
| It was made while a plan was recorded, or it already had the plan's tier | `free_member` |
| It was made with another key | Returns to the same tier as that key |

`community` and `free_member` have the same rank, and `community` counts as the better one.

A key may carry a tier from an access token, and a token does not say whether a plan gave it. So a tier that a plan of the person also gives is not taken as the key's own. For a key that must keep such a tier, an operator sets it once, even to the value it already has. This also applies to keys an operator made before `api.0042`.

## Restoring a plan

A restore is a plan that ended and is active again under the same reference, for example after a payment dispute is settled. It has its own event type, `subscription.restored`, with the same fields as `created` and the time of the restore in `timestamp`, the same on every repeat.

- It opens the recorded subscription again, with the plan it names. For a purchase Tezca never heard of, it is answered 422, like `updated`.
- The end it undid changes nothing when it is repeated or arrives after the restore. A later end closes the plan as usual.

## Answers

| Status | Meaning | The sender should |
| --- | --- | --- |
| 200 `ok` | Applied | Stop |
| 200 `ignored` | Another product, or nothing new to apply | Stop |
| 422 | Not proven, or a purchase of a reference that already ended. `code` says which, and nothing changed | Keep the event and correct it |
| 403 | Wrong signature | Check the secret |
| 500 | No secret configured, or a failure | Retry later |

## Turning it on

A purchase has two halves. Janua writes the plan into the buyer's token, which opens the website. This event raises the buyer's API keys. Three settings are needed, none of them in this repository except the name of the third:

1. Dhanam's checkout sells Tezca's plans (`HOSTED_CHECKOUT_PRODUCTS` names `tezca`). To read it without buying: `GET https://api.dhan.am/v1/billing/hosted-checkout/plan?plan=tezca_essentials&product=tezca` answers `purchasable` and not `not_sellable`.
2. Dhanam sends the event (`PRODUCT_WEBHOOK_URLS` names `https://api.tezca.mx/api/v1/billing/webhook/`).
3. Both sides hold the same secret. Tezca reads `DHANAM_WEBHOOK_SECRET` from `tezca-secrets`. Without it the API answers 500 and the sender retries.

Put the secret in place before the address, or the first events wait for a retry.

## Bodies that no longer change a tier

The older `{event, plan, user_id}` body has no message id, no time and no purchase reference, so a repeat looks the same as a new purchase. A subscription in that body is answered 422. It is read only for `trial.cc_provided` of a Tezca plan. Events on the billing stream are logged and change no key.

## Going back to an earlier build

Leave migrations `api.0040` to `api.0043` applied. An exit is written on the key itself, so an earlier build finds it already lowered, and it ignores the new tables and columns. It does not return a key to its own tier: a plan that ends there leaves the key at `free_member`. Reversing the migrations is refused while they hold a subscription or a key's own tier.
