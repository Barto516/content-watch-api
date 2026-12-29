# Content Watch API

[![CI](https://github.com/Barto516/content-watch-api/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/Barto516/content-watch-api/actions/workflows/ci.yml)

Users watch articles, offers and documents. The API tells them what has changed
since they last saw it.

| What users complained about | What they get |
|---|---|
| "I don't know what changed" | the number of changes and the exact lines |
| "I have to check everything by hand" | one request: `GET /api/watched/?changed=true` |
| "I see old things as new" | the API remembers which version each user saw last |
| The system is slow with many users | less than 5 ms with 10 000 users and 2 million watched contents |

## How it works

Every content has a `version` number, which goes up by 1 after every visible
change. When a user watches a content, the API remembers the last version that
the user saw. "Has it changed?" is then a comparison of two numbers, and "how
many times?" is their difference.

| What happens | Version of the content | Last seen by Anna | Anna gets |
|---|---|---|---|
| Anna starts watching | 3 | 3 | up to date |
| The author edits it twice | 5 | 3 | 2 changes |
| Anna opens the content | 5 | 5 | up to date |

## Technologies

Python 3.14, Django 6.1, Django REST Framework, PostgreSQL 17, Redis, Docker,
GitHub Actions

## How to run

You need only [Docker](https://docs.docker.com/get-started/get-docker/).

```bash
git clone https://github.com/Barto516/content-watch-api.git
cd content-watch-api
cp .env.sample .env
docker compose up --build
```

In another terminal create the demo data:

```bash
docker compose exec app python manage.py create_demo
```

The command creates an admin, an author and a reader, and prints their random
password. The reader watches 3 contents and has missed 4 changes.

## See it in 2 minutes

Log in as `reader@example.com` at http://127.0.0.1:8000/api-auth/login/ and open:

1. http://127.0.0.1:8000/api/watched/?changed=true shows two contents: the offer
   changed 3 times and the article once.
2. The `changes_url` of the offer shows who changed it, when and which lines.
3. http://127.0.0.1:8000/api/contents/1/ is the offer itself (the number is the
   `id` from the first answer). Opening it counts as reading.
4. Go back to the first address. Only the article is left.

Then log in as `author@example.com` in a private window, edit the offer and
refresh the page of the reader. The offer is back with 1 change.

Swagger is available at http://127.0.0.1:8000/. Get a token from
`POST /api/users/token/`, click **Authorize** and paste the `access` value.

## Endpoints

| Method | Address | Description | Access |
|---|---|---|---|
| GET | `/api/contents/` | list of contents, without the text | everyone |
| POST | `/api/contents/` | add a content | logged in |
| GET | `/api/contents/<id>/` | read a content, which marks it as seen | everyone |
| PUT, PATCH | `/api/contents/<id>/` | edit a content | author or admin |
| GET | `/api/contents/<id>/changes/` | what exactly changed | everyone |
| POST, DELETE | `/api/contents/<id>/watch/` | start or stop watching | logged in |
| GET | `/api/watched/` | everything I watch | logged in |
| GET | `/api/watched/?changed=true` | **what changed for me** | logged in |
| GET | `/api/watched/?user_id=<id>&changed=true` | **what changed for user X** | admin |
| GET | `/api/watched/summary/` | two numbers for a badge | logged in |
| POST | `/api/users/` | register | everyone |
| POST | `/api/users/token/`, `/api/users/token/refresh/` | JWT tokens | everyone |
| GET, PUT, PATCH | `/api/users/me/` | own profile | logged in |

An entry of `/api/watched/?changed=true`:

```json
{
  "content": {
    "id": 1,
    "kind": "OFFER",
    "title": "Python Developer",
    "author": "Adam Lis",
    "version": 4,
    "changed_at": "2026-12-29T18:05:12Z"
  },
  "last_seen_version": 1,
  "has_changed": true,
  "changes_count": 3,
  "changes_url": "http://127.0.0.1:8000/api/contents/1/changes/?since=1"
}
```

## Data model

| Model | Purpose | Important fields |
|---|---|---|
| `Content` | the current text | `title`, `body`, `version`, `changed_at` |
| `Revision` | the full text of every version | `content`, `version`, `changed_fields`, `edited_by` |
| `Subscription` | who watches what | `user`, `content`, `last_seen_version` |

## Decisions

**What counts as a change?** A different title or body, because this is what
readers see. Saving the same text again, extra spaces around it, other line
endings sent by a browser or a new kind of the content do not count, so nobody
gets a false alarm.

**Why version numbers and not dates?** Two edits can happen in the same moment,
and a date does not say how many changes were missed. A number is exact, small
and easy to compare.

**What is saved about the user?** One number for every watched content. Watching
starts from the current version, so old changes are never shown as new. Contents
that nobody watches cost nothing.

**Which version counts as seen?** The one that was really sent to the user. If
the author saves a new version while the user is reading, the user still gets it
as a change.

**Why no notification for every user?** An edit of a popular content would have
to save a new row for each of its readers. For 10 000 readers this took 160 ms.
Now the whole edit takes 2.4 ms, no matter how many people watch.

**A user comes back after a long time and 5 changes. What now?** One entry with
the number 5, not five notifications. The number says if it is worth looking,
and `changes_url` compares the text that the user remembers with the current
one, without the steps in between. The last 20 edits are listed with the author
and the date.

**What is cached?** Only the numbers for a badge, for 30 seconds, because a
frontend may ask for them on every page. Own actions are visible at once, edits
by others after at most 30 seconds. The other requests are fast enough without
a cache, so their data is always up to date. The API works without Redis too.

## Performance

10 000 users, 20 000 contents, 200 watched contents per user, so 2 million rows:

| Request | Median time |
|---|---|
| Edit a content watched by all 10 000 users | 2.4 ms |
| List of contents | 1.5 ms |
| Everything I watch | 4.5 ms |
| **What changed for me** | **4.5 ms** |
| Numbers for a badge, first time / from cache | 1.9 ms / 0.3 ms |
| Read a changed content | 1.6 ms |

Measured in Docker on a laptop, without the network. You can repeat it, the
command removes its data at the end:

```bash
docker compose exec app python manage.py load_test
```

- "What changed for me" reads only the rows of one user. With 1 000 users
  instead of 10 000 the time is the same.
- A list needs 1 or 2 queries, no matter how many contents you watch. Asking for
  each of 200 contents separately took 202 queries, 30 times longer.
- Lists do not load the long text, and `/api/contents/` does not count all the
  rows.

## What would slow down first

1. **The history of versions.** It keeps the full text of every version, so it
   grows with every edit. The next step is to remove versions older than the
   oldest one that somebody still needs.
2. **One content edited by many people at once.** The edits wait for each other,
   so that every one of them gets its own number.
3. **Users who watch thousands of contents.** With 1 000 per user the answer
   still takes 7 ms.

## Tests

```bash
docker compose exec app coverage run manage.py test
docker compose exec app coverage report
```

GitHub Actions check the code style, run the tests, start the project in Docker
and repeat the measurement after every push.
