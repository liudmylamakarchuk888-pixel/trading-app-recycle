# Daily Video Downloader

This project has two separate steps:

1. Discover page URLs with `pornhub-api`.
2. Download allowed URLs with `yt-dlp`, skipping anything already archived.

Use it only for videos you own, are licensed to download, or are otherwise
permitted to save under the site's terms.

## Install

```bash
python3 -m pip install -r requirements.txt
```

## Download Zip Frontend

Start the local frontend:

```bash
python3 download_frontend.py
```

Open <http://127.0.0.1:8000> and click **Download ZIP**. The downloaded file
is `downloads.zip`, and its password is `123`.

## Add URLs Manually

```bash
cp urls.txt.example urls.txt
python3 daily_download.py --max-downloads 10
```

## Discover Random URLs

The GitHub repo's README shows a random search pattern: sample tags, choose a
category, then call `api.search.search_videos(...)`. This command uses that
pattern and appends discovered page URLs to `urls.txt`:

```bash
python3 daily_download.py --discover-random --discover-only --max-downloads 10
```

To discover and then immediately download:

```bash
python3 daily_download.py --discover-random --max-downloads 10
```

## Daily Cron

```cron
0 3 * * * cd /home/robinhood/Documents/test-app && /usr/bin/python3 daily_download.py --discover-random --max-downloads 10 >> daily_download.log 2>&1
```
