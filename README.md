<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="logo/MusicRankedLogo.png">
    <img src="logo/MusicRankedLogo-dark.png" alt="MusicRanked" width="500">
  </picture>
</p>

A small, self-hosted web app for logging and rating the albums you listen to. Built with Flask and SQLite.

## Screenshots

![Home page with five rated albums and tag filters](screenshots/Screenshot%202026-12-08%20022935.png)

| Adding an album | Cover picker |
| :---: | :---: |
| ![Add album form with the extra options open](screenshots/Screenshot%202026-12-08%20022326.png) | ![Choosing a cover from iTunes matches](screenshots/Screenshot%202026-12-08%20022554.png) |
| **Album suggestions** | **Favorites** |
| ![Suggestions shown while typing an album title](screenshots/Screenshot%202026-12-08%20022637.png) | ![Favorites page](screenshots/Screenshot%202026-12-08%20022946.png) |
| **Stats** | **Edit albums** |
| ![Stats page with top artists and monthly charts](screenshots/Screenshot%202026-12-08%20022954.png) | ![Edit page with details for each album](screenshots/Screenshot%202026-12-08%20023007.png) |
| **Settings** | **A fresh library** |
| ![Settings page with appearance options and the update checker](screenshots/Screenshot%202026-12-08%20023014.png) | ![Home page before any albums are added](screenshots/Screenshot%202026-12-08%20022126.png) |

## Features

- Log albums with a listen date, a 0–5 rating, notes, best track, tags and how you listened
- Automatic cover art, release date and track count from the iTunes Search API
- Search, sort, tag filters and favorites
- Stats: top artists and albums per month and year
- Export to CSV, and back up, restore or reset the database
- Dark mode and adjustable card size
- Built-in updates from GitHub releases, with a check button in Settings

## Installation

### 1. Install Python

You need Python 3.9 or newer from [python.org](https://www.python.org/downloads/). On Windows, tick **Add python.exe to PATH** in the installer. On Debian or Ubuntu you also need `sudo apt install python3-venv`.

### 2. Download MusicRanked

Use either method. They end up the same.

**Release zip**

1. Open the [latest release](../../releases/latest).
2. Under **Assets**, download the `MusicRanked` zip file (not "Source code").

**Code zip**

1. At the top of the repository page, click the green **Code** button.
2. Choose **Download ZIP**.

### 3. Extract and run

Extract the zip file, open the extracted folder, then:

- **Windows:** double-click `start.bat`. Windows may warn you about a downloaded file; choose **More info**, then **Run anyway**.
- **macOS / Linux:** open a terminal in the folder and run `sh start.sh`

The first run needs an internet connection: it creates a virtual environment in `.venv` and installs the dependencies.

### 4. Open the app

Go to http://127.0.0.1:5000. Keep the terminal open while you use it, and press Ctrl+C there to stop the server.

On macOS, AirPlay Receiver also uses port 5000. If the server reports that the port is in use, turn AirPlay Receiver off in System Settings.

### Updating

MusicRanked checks GitHub for a new release and shows a popup offering to **Install** it now or **Later**, which hides the popup for a day. You can also check under **Settings > Updates**. Installing keeps your library, saves a copy of it first, and keeps the replaced app files in `.update-backup`. When started with `start.bat` or `start.sh` the app restarts by itself; otherwise close it and start it again.

Version 2.0 has no updater, so move to 2.1 by hand: extract the new version and copy your old `albums.db` into the new folder before starting it.

A git checkout is not updated from the app. Use `git pull`.

### Manual setup

```bash
python -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

To turn on Flask's debug mode while developing, set the environment variable `MUSICRANKED_DEBUG=1`. Never use it on a machine that others can reach.

## Security and privacy

MusicRanked is meant for one person running it on their own computer. It has **no login**. POST requests sent from other websites are refused, but that is no substitute for authentication. Do not expose it to the internet or an untrusted network.

Your library stays in the local database. The app contacts GitHub to check for updates. Album titles and artist names are sent to Apple's iTunes Search API to find covers, and cover images load from the URLs saved with each album.

## Project layout

| Path | Contents |
| --- | --- |
| `app.py` | Routes, database access and iTunes lookup |
| `templates/` | Jinja templates |
| `static/` | CSS, JavaScript and images |
| `updater.py` | Version number, update check and installation |
| `logo/`, `screenshots/` | Images used in this README |

There is no automated test suite yet.

## Contributing

Issues and pull requests are welcome. To change the database schema, add a migration to `init_db()` that checks `PRAGMA table_info`, so existing libraries and old backups keep working.

## License

[MIT](LICENSE)
