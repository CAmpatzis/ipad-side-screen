# Feeds

A feed is a small JSON file in `data/feeds/`. The screen reads every `*.json` there every 15 seconds, so any script, cron job or AI agent can put information on the screen without touching the code.

A panel feed shows up on **Now** and **Make**:

```json
{
  "title": "Assistant",
  "updated": "2026-01-10T09:00:00+01:00",
  "status": { "label": "Nothing to approve", "state": "ok" },
  "metric": { "label": "this week", "value": 62, "max": 100, "unit": "%" },
  "items": [
    { "label": "Morning digest", "value": "07:00", "state": "ok" },
    { "label": "Price watch", "value": "", "state": "wait" }
  ],
  "people": [{ "name": "Ada", "state": "ok" }]
}
```

An agenda feed adds events to **Up next** and **Coming up**:

```json
{
  "kind": "agenda",
  "title": "Calendar",
  "events": [
    { "title": "Dentist", "start": "2026-01-12T15:00:00+01:00", "end": "2026-01-12T16:00:00+01:00", "all_day": false }
  ]
}
```

`state` is one of `ok` (green), `wait` (amber), `alert` (red) or `off`. Everything is optional except `label`, `name` and `start`. Text is cut to a sensible length, files over 64 KB are skipped, and a feed that hasn't changed for six hours says so.

Write the file in one go (write to a temporary name, then rename) so the screen never reads half a file.
