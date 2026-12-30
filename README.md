# Platzky Google Tag Manager Plugin

## Overview

Platzky Google Tag Manager is a plugin for the Platzky framework that allows you to set up GTM easily.

## Installation

```sh
pip install platzky-google-tag-manager
```

## Usage

Add the plugin to the `plugins` mapping in your Platzky database configuration. The key must
match the entry-point name (`google_tag_manager`):

```json
{
    "plugins": {
        "google_tag_manager": {
            "is_active": true,
            "config": {
                "ID": "GTM-ID-FROM-GOOGLE"
            },
            "allowed_page_sections": ["head", "body"]
        }
    }
}
```

`allowed_page_sections` is the admin-side allowlist and is required: the engine injects only the
intersection of it and what the plugin declares (`head` and `body`). Omitting it loads the plugin
but injects nothing.

## Events

The plugin forwards every Platzky `platzky:track` event (a `CustomEvent` on `document` with
`detail: {name, props}`) to the GTM `dataLayer`. Each event becomes two pushes:

```js
dataLayer.push({ platzky: null });
dataLayer.push({ event: "place_open", platzky: { id: "x", type: "t" } });
```

- The event name is used as is, as GTM's `event`. Platzky event names are snake_case, which GA4
  accepts and which never collides with GTM's built-in events (they all contain a dot).
- Props are nested under `platzky` so they cannot clash with GTM's special keys (`event`,
  `eventCallback`, `ecommerce`, `gtm.*`). They are shallow-copied, so GTM never touches the
  original event.
- GTM merges pushes recursively, so the first push resets `platzky` and keeps one event's props
  from leaking into the next.

The listener is always on, needs no configuration, and is emitted before the GTM loader (after
the consent default, if configured). The `dataLayer` queues pushes until the container loads.

The plugin forwards `detail` as is. Keeping personal data out of `props` is the job of whatever
emits the event.

### Using the events in GTM

Pushing to the `dataLayer` does nothing by itself: until you create triggers and tags in the GTM
console, no event leaves the browser. This needs a `GTM-` container ID; with `G-`, `AW-` or `DC-`
IDs there is no container to hold triggers and tags, so the events go nowhere.

**Send an event to GA4**

1. Create a Data Layer Variable for each prop you need, named `platzky.<prop>` (for example
   `platzky.type`).
2. Create a Custom Event trigger for one exact event name, or for several with a regex such as
   `^(place_open|place_action)$` and "Use regex matching" ticked. Avoid a generic pattern like
   `^[a-z][a-z0-9_]*$`: it also catches other snake_case events pushed by CMPs or other vendors.
3. Create a Google Analytics: GA4 Event tag with Event Name `{{Event}}`, add the variables as
   event parameters, and fire it on that trigger. The container also needs a Google tag (GA4
   configuration) for your `G-` measurement ID.

**Count an event as a Google Ads conversion**

Create a Google Ads Conversion Tracking tag with the conversion ID and label from Google Ads, and
fire it on the Custom Event trigger for that event.

**Require consent before sending**

The listener does not check consent: it pushes every event to the `dataLayer`, and the tags decide
what leaves the browser. To send nothing until the visitor agrees:

1. Set the consent default in the plugin's `config`. Without a default, Google tags treat consent as
   granted.

   ```json
   "CONSENT_DEFAULT": {"analytics_storage": "denied"}
   ```

2. In each GA4 tag, the Google tag included, open Advanced Settings > Consent Settings, choose
   "Require additional consent for tag to fire" and add `analytics_storage`. Without this step GA4
   tags still send cookieless pings while consent is denied. For Google Ads tags, do the same with
   `ad_storage`, and deny it by default too.
3. Use a consent banner (CMP) that updates the consent state to `granted` when the visitor accepts.
4. Fire the Google tag on the event your CMP pushes to the `dataLayer` after each consent update,
   instead of on page load. A tag blocked for missing consent does not fire once consent is
   granted, so with a page-load trigger the page on which the visitor accepts is not counted. If
   the CMP does not push that event on every page load, keep the page-load trigger too. Set the
   tag to fire once per event, not once per page: an attempt blocked for missing consent uses up
   the once-per-page limit. Check first-page acceptance and a returning visit in GTM's preview
   mode.

Events that GTM processes while consent is denied are not sent later. Events still queued when
consent is granted, for example before `gtm.js` loads, may be sent.

**GA4 caveats**

- With Advanced Consent Mode and consent denied, GA4 reports modelled or threshold-hidden data;
  in Basic Consent Mode, tags do not fire until consent is granted.
- GA4 has naming limits (see Google's documentation), for example event names up to 40
  characters, reserved names and prefixes such as `ga_`, `google_` and `firebase_`, parameter
  values up to 100 characters and at most 25 parameters per event.
- The plugin adds no transport. GA4 tags send with beacon or keepalive once the container has
  loaded, but an event pushed before the async `gtm.js` loads and followed by an immediate
  navigation (such as a link click) can be lost.
- Custom event parameters appear in reports only after you register them as custom dimensions in
  GA4 Admin.
- Your privacy policy must mention Google Analytics and Google Ads.

### Content Security Policy

The listener is an inline `<script>`, as is the GTM snippet, so a strict CSP without
`'unsafe-inline'` needs a hash or nonce for it. The plugin adds no nonce.
