# Put the analyst app online (free)

`app.py` normally runs on your own computer. With `--public` it also runs as an online demo that anyone with the
link can open on a phone or laptop. This guide puts it on [Render](https://render.com)'s free plan.
`run.py`, the entry point the organisers score, does not change.

## One-time setup, about 10 minutes

1. Sign up at [render.com](https://render.com) with your GitHub account.
2. Open the README's **Deploy to Render** button, or in the Render dashboard choose **New → Blueprint** and pick this
   repository. Render reads [`render.yaml`](../render.yaml): one free web service, Python 3.13, start command
   `python app.py --public`.
3. Click **Deploy Blueprint**. The first build takes a few minutes. Nothing needs installing because the app uses the
   Python standard library only.
4. Open the address Render gives, such as `https://ps02-one-person-many-phones.onrender.com`. Click
   **Use our test data**, then **Detect**.

After that, every push to `main` deploys again automatically.

## Know before a demo

- **It sleeps.** A free service stops after 15 minutes without visitors and takes about a minute to wake. Open the
  link a minute before you show it to anyone.
- **It is small.** A free service has 0.1 CPU and 512 MB of memory. So the test set is scored once when the server
  starts and shared by every visitor, which makes **Detect** instant. An uploaded file is scored for that visitor
  alone, and is limited to 2 MB and 10,000 rows.
- **Free hours.** Render gives 750 free hours a month for the whole workspace, which covers one service running
  all month. It does not count hours while the service sleeps.
- These limits are Render's as of December 2026, from <https://render.com/docs/free>.

## What changes with `--public`

| | Laptop (`python app.py`) | Online demo (`python app.py --public`) |
| --- | --- | --- |
| Who can open it | This computer only (127.0.0.1) | Anyone with the link (listens on every address, port from `$PORT`) |
| Sessions | One | One per visitor, by a random cookie; the last 15 visitors are kept |
| Uploaded files | Never leave the computer | Sent to the server, kept in memory for that visitor only, never saved to disk, dropped after 20 minutes unused |
| File limit | 30 MB, 100,000 rows | 2 MB, 10,000 rows |
| Test set | Scored when you click Detect | Scored once at start-up and shared |

The page says which mode it is in: "Offline · runs on this computer", or "Online demo" with a note on where
uploaded files go.

## Try the online mode on your laptop

```bash
python app.py --public --port 8000     # then open http://127.0.0.1:8000
```

Stop it with Ctrl+C. With `--public` the app also answers other computers on your network, so stop it when you
are done.
