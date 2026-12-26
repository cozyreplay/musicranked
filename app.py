from flask import Flask, Response, render_template, request, redirect, send_file
import csv
import io
import sqlite3
import requests
import urllib.parse
import sys
import platform
import os
import shutil
import tempfile
from datetime import datetime
import updater

app = Flask(__name__)
# Kept next to this file, so the app works no matter which folder it is started from
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'albums.db')

# Notes are a quick reminder, not a full review
NOTES_MAX = 500
app.jinja_env.globals['NOTES_MAX'] = NOTES_MAX

# Ways an album can be listened to; each has an icon in templates/_listen.html
LISTEN_OPTIONS = ('Headphones', 'Earbuds', 'Phone', 'Speakers', 'Vinyl', 'CD', 'Cassette', 'Streaming')
app.jinja_env.globals['LISTEN_OPTIONS'] = LISTEN_OPTIONS
app.jinja_env.globals['APP_VERSION'] = updater.VERSION

ORDER_MAP = {
    "title_asc": "title ASC",
    "artist_asc": "artist ASC",
    "date_desc": "date_listened DESC",
    "rating_desc": "rating DESC",
    "id_asc": "id ASC"
}

# Pages a POST action is allowed to redirect back to
SAFE_REDIRECTS = ('/', '/edit', '/favorites')


def redirect_target(default):
    target = request.form.get('next')
    return target if target in SAFE_REDIRECTS else default


# Browsers send line breaks as CRLF but count them as one character toward maxlength
def clean_notes(text):
    return '\n'.join(text.splitlines()).strip()[:NOTES_MAX]


# Tags are stored as "tag,tag": lowercase, no blanks or duplicates
def clean_tags(text):
    tags = (' '.join(tag.split()).lower() for tag in text.split(','))
    return ','.join(dict.fromkeys(tag for tag in tags if tag))


# Stored as "Vinyl,Speakers": known options only, in the order they are listed
def clean_listened_via(values):
    return ','.join(option for option in LISTEN_OPTIONS if option in values)


# Release date and track count from iTunes or the add form; None when missing or malformed
def clean_release_date(text):
    try:
        return datetime.strptime((text or '')[:10], '%Y-%m-%d').date().isoformat()
    except ValueError:
        return None


def clean_track_count(value):
    try:
        count = int(value)
    except (TypeError, ValueError):
        return None
    return count if count > 0 else None


# Every tag used by the given albums, for the filter pills
def collect_tags(albums):
    return sorted({tag for album in albums for tag in (album['tags'] or '').split(',') if tag})


# Stop other websites from submitting forms to the local app
@app.before_request
def refuse_cross_site():
    if request.method == 'POST':
        origin = request.headers.get('Origin')
        if origin and origin != request.host_url.rstrip('/'):
            return "Cross-site request refused", 403


# Helper DB connection
def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


# Initialize the database
def init_db(path=DB):
    conn = sqlite3.connect(path)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS albums (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            artist TEXT NOT NULL,
            date_listened DATE,
            rating REAL,
            cover_url TEXT,
            relisten INTEGER DEFAULT 0,
            favorite INTEGER DEFAULT 0,
            notes TEXT DEFAULT '',
            best_track TEXT DEFAULT '',
            tags TEXT DEFAULT '',
            release_date DATE,
            track_count INTEGER,
            listened_via TEXT DEFAULT ''
        )
    ''')

    # Migration: add columns if the DB was created without them
    c.execute("PRAGMA table_info(albums)")
    columns = [row[1] for row in c.fetchall()]
    if 'relisten' not in columns:
        c.execute("ALTER TABLE albums ADD COLUMN relisten INTEGER DEFAULT 0")
    if 'favorite' not in columns:
        c.execute("ALTER TABLE albums ADD COLUMN favorite INTEGER DEFAULT 0")
    if 'notes' not in columns:
        c.execute("ALTER TABLE albums ADD COLUMN notes TEXT DEFAULT ''")
    if 'best_track' not in columns:
        c.execute("ALTER TABLE albums ADD COLUMN best_track TEXT DEFAULT ''")
    if 'tags' not in columns:
        c.execute("ALTER TABLE albums ADD COLUMN tags TEXT DEFAULT ''")
    if 'release_date' not in columns:
        c.execute("ALTER TABLE albums ADD COLUMN release_date DATE")
    if 'track_count' not in columns:
        c.execute("ALTER TABLE albums ADD COLUMN track_count INTEGER")
    if 'listened_via' not in columns:
        c.execute("ALTER TABLE albums ADD COLUMN listened_via TEXT DEFAULT ''")

    conn.commit()
    conn.close()


# Run on import so "flask run" and WSGI servers get a database too
init_db()


# Search the iTunes API for albums matching a title and artist; raises if the lookup fails
def search_covers(title, artist, limit=5):
    response = requests.get(
        "https://itunes.apple.com/search",
        params={'term': f"{title} {artist}", 'entity': 'album', 'limit': limit},
        timeout=10
    )
    response.raise_for_status()
    return [
        {
            'cover_url': result['artworkUrl100'].replace('100x100', '300x300'),
            'title': result.get('collectionName', ''),
            'artist': result.get('artistName', ''),
            'year': result.get('releaseDate', '')[:4],
            'release_date': result.get('releaseDate', '')[:10],
            'tracks': result.get('trackCount'),
            'version': result.get('collectionExplicitness', '')
        }
        for result in response.json()['results'] if result.get('artworkUrl100')
    ]


# Top match, used when no cover was picked by hand; empty if there is none
def fetch_match(title, artist):
    try:
        matches = search_covers(title, artist, limit=1)
        if matches:
            return matches[0]
    except Exception as e:
        print("Error fetching cover:", e)
    return {}


# Home page
@app.route('/')
def index():
    query = request.args.get('q', '').strip()
    order_clause = ORDER_MAP.get(request.args.get('sort', 'id_asc'), "id ASC")
    conn = get_db()
    if query:
        albums = conn.execute(
            f"SELECT * FROM albums WHERE title LIKE ? OR artist LIKE ? ORDER BY {order_clause}",
            (f'%{query}%', f'%{query}%')
        ).fetchall()
    else:
        albums = conn.execute(f"SELECT * FROM albums ORDER BY {order_clause}").fetchall()

    conn.close()
    return render_template('index.html', albums=albums, tags=collect_tags(albums))


# Favorites page
@app.route('/favorites')
def favorites():
    order_clause = ORDER_MAP.get(request.args.get('sort', 'id_asc'), "id ASC")
    conn = get_db()
    albums = conn.execute(
        f"SELECT * FROM albums WHERE favorite = 1 ORDER BY {order_clause}"
    ).fetchall()
    conn.close()
    return render_template('favorites.html', albums=albums, tags=collect_tags(albums))


# Stats page
@app.route('/stats')
def stats():
    conn = get_db()
    totals = conn.execute(
        "SELECT COUNT(*) AS albums, AVG(rating) AS average, "
        "COUNT(DISTINCT TRIM(artist) COLLATE NOCASE) AS artists, "
        "COALESCE(SUM(relisten), 0) AS relistens FROM albums"
    ).fetchone()
    # Artists are grouped ignoring case and stray spaces
    artists = conn.execute(
        "SELECT TRIM(artist) AS name, COUNT(*) AS logged, AVG(rating) AS average, "
        "MAX(NULLIF(cover_url, '')) AS cover_url FROM albums "
        "GROUP BY TRIM(artist) COLLATE NOCASE "
        "ORDER BY logged DESC, average DESC, name COLLATE NOCASE LIMIT 10"
    ).fetchall()
    # strftime gives NULL for blank or unreadable dates
    rows = conn.execute(
        "SELECT strftime('%Y-%m', date_listened) AS month, COUNT(*) AS logged "
        "FROM albums GROUP BY month"
    ).fetchall()
    conn.close()

    # Tied artists share a chart position
    top_artists = []
    for position, artist in enumerate(artists, 1):
        tied = top_artists and top_artists[-1]['logged'] == artist['logged']
        rank = top_artists[-1]['rank'] if tied else position
        top_artists.append({**dict(artist), 'rank': rank})

    by_month = {row['month']: row['logged'] for row in rows if row['month']}
    by_year = {}
    for month, logged in by_month.items():
        year = int(month[:4])
        by_year[year] = by_year.get(year, 0) + logged

    # Include empty years so gaps in the timeline stay visible
    years = []
    if by_year:
        years = [(y, by_year.get(y, 0)) for y in range(max(by_year), min(by_year) - 1, -1)]

    year = request.args.get('year', type=int)
    if year not in by_year:
        year = max(by_year, default=None)
    names = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
    months = []
    if year is not None:
        months = [(name, by_month.get(f"{year:04d}-{i:02d}", 0)) for i, name in enumerate(names, 1)]

    return render_template('stats.html',
        totals=totals,
        top_artists=top_artists,
        years=years,
        year=year,
        months=months,
        undated=totals['albums'] - sum(by_month.values()))


# Toggle favorite
@app.route('/favorite/<int:album_id>', methods=['POST'])
def toggle_favorite(album_id):
    conn = get_db()
    conn.execute(
        "UPDATE albums SET favorite = 1 - COALESCE(favorite, 0) WHERE id = ?",
        (album_id,)
    )
    conn.commit()
    conn.close()

    return redirect(redirect_target('/'))


# Cover matches for the picker
@app.route('/cover_search')
def cover_search():
    title = request.args.get('title', '').strip()
    artist = request.args.get('artist', '').strip()
    if not title and not artist:
        return {'results': []}
    try:
        return {'results': search_covers(title, artist)}
    except Exception as e:
        print("Error searching covers:", e)
        return {'error': 'Cover search failed'}, 502


# Add new album
@app.route('/add', methods=['POST'])
def add_album():
    title = request.form['title']
    artist = request.form['artist']
    date_listened = request.form['date_listened']

    rating_raw = request.form.get('rating')
    try:
        rating = float(rating_raw)
        if rating < 0 or rating > 5:
            rating = 0
    except (TypeError, ValueError):
        rating = 0

    relisten = 1 if request.form.get('relisten') == 'on' else 0

    best_track = request.form.get('best_track', '').strip()
    notes = clean_notes(request.form.get('notes', ''))
    tags = clean_tags(request.form.get('tags', ''))
    listened_via = clean_listened_via(request.form.getlist('listened_via'))

    # A picked cover brings its own release details; otherwise use the top match for all three
    cover_url = request.form.get('cover_url')
    if cover_url:
        match = request.form
    else:
        match = fetch_match(title, artist)
        cover_url = match.get('cover_url', '')
    release_date = clean_release_date(match.get('release_date'))
    track_count = clean_track_count(match.get('track_count', match.get('tracks')))

    conn = get_db()
    conn.execute(
        "INSERT INTO albums (title, artist, date_listened, rating, cover_url, relisten, best_track, notes, tags, "
        "release_date, track_count, listened_via) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (title, artist, date_listened, rating, cover_url, relisten, best_track, notes, tags,
         release_date, track_count, listened_via)
    )
    conn.commit()
    conn.close()

    return redirect('/')


# Edit page
@app.route('/edit')
def edit():
    conn = get_db()
    albums = conn.execute("SELECT * FROM albums").fetchall()
    conn.close()
    return render_template('edit.html', albums=albums)


# Update rating
@app.route('/update/<int:album_id>', methods=['POST'])
def update(album_id):
    try:
        new_rating = float(request.form['rating'])
    except ValueError:
        new_rating = None

    # Ignore bad values so the existing rating is kept
    if new_rating is not None and 0 <= new_rating <= 5:
        conn = get_db()
        conn.execute("UPDATE albums SET rating = ? WHERE id = ?", (new_rating, album_id))
        conn.commit()
        conn.close()

    return redirect('/edit')


# Update title, artist, listen date, relisten flag, best track, notes, tags and how it was heard
@app.route('/update_details/<int:album_id>', methods=['POST'])
def update_details(album_id):
    title = request.form['title'].strip()
    artist = request.form['artist'].strip()
    date_listened = request.form['date_listened']
    relisten = 1 if request.form.get('relisten') == 'on' else 0
    best_track = request.form.get('best_track', '').strip()
    notes = clean_notes(request.form.get('notes', ''))
    tags = clean_tags(request.form.get('tags', ''))
    listened_via = clean_listened_via(request.form.getlist('listened_via'))

    # The browser's "required" check lets whitespace-only values through
    if title and artist:
        conn = get_db()
        conn.execute(
            "UPDATE albums SET title = ?, artist = ?, date_listened = ?, relisten = ?, "
            "best_track = ?, notes = ?, tags = ?, listened_via = ? WHERE id = ?",
            (title, artist, date_listened, relisten, best_track, notes, tags, listened_via, album_id)
        )
        conn.commit()
        conn.close()

    return redirect('/edit')


# Update cover image
@app.route('/update_cover/<int:album_id>', methods=['POST'])
def update_cover(album_id):
    new_cover = request.form['cover_url']

    conn = get_db()
    conn.execute(
        "UPDATE albums SET cover_url = ? WHERE id = ?",
        (new_cover, album_id)
    )
    conn.commit()
    conn.close()

    return redirect('/edit')


# Delete album
@app.route('/delete/<int:album_id>', methods=['POST'])
def delete(album_id):
    conn = get_db()
    conn.execute("DELETE FROM albums WHERE id = ?", (album_id,))
    conn.commit()
    conn.close()

    return redirect(redirect_target('/edit'))


# Debug page
@app.route('/debug')
def debug():
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = c.fetchall()
    db_info = {}
    for (table,) in tables:
        c.execute(f"PRAGMA table_info({table})")
        columns = c.fetchall()
        c.execute(f"SELECT COUNT(*) FROM {table}")
        count = c.fetchone()[0]
        db_info[table] = {'columns': columns, 'count': count}
    conn.close()

    return render_template('debug.html',
        python_version=sys.version,
        platform=platform.platform(),
        flask_version=__import__('flask').__version__,
        db=db_info,
        tables=tables,
        DB=os.path.basename(DB),
        restore_status=request.args.get('restore'),
        reset_status=request.args.get('reset'),
        safety_copy=request.args.get('safety_copy'))


# Settings page
@app.route('/settings')
def settings():
    return render_template('settings.html')


# Is there a newer release on GitHub?
@app.route('/updates/check')
def check_updates():
    try:
        return updater.check(force=request.args.get('force') == '1')
    except updater.UpdateError as e:
        return {'error': str(e)}, 502


# Lets the page see when the restarted app is back
@app.route('/updates/version')
def app_version():
    return {'version': updater.VERSION}


@app.route('/updates/install', methods=['POST'])
def install_update():
    # The new version may change the database, so copy the library first
    def backup_library():
        if os.path.exists(DB):
            make_safety_copy('update')

    try:
        version = updater.install(before_replace=backup_library)
    except updater.UpdateError as e:
        return {'error': str(e)}, 500

    restarting = updater.can_restart()
    if restarting:
        updater.restart_soon()
    return {'version': version, 'restarting': restarting}


# Export database
@app.route('/export_db')
def export_db():
    return send_file(DB, as_attachment=True)


# Spreadsheets run cells starting with these as formulas; a leading apostrophe keeps them as text
def csv_text(value):
    text = value or ''
    return "'" + text if text.startswith(('=', '+', '-', '@', '\t', '\r')) else text


# Export the collection as a spreadsheet-friendly CSV
@app.route('/export_csv')
def export_csv():
    conn = get_db()
    albums = conn.execute("SELECT * FROM albums ORDER BY id").fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Title', 'Artist', 'Date Listened', 'Rating', 'Relisten', 'Favorite', 'Best Track',
                     'Notes', 'Tags', 'Release Date', 'Track Count', 'Cover URL',
                     'Listened Via'])
    for album in albums:
        writer.writerow([
            csv_text(album['title']),
            csv_text(album['artist']),
            album['date_listened'],
            album['rating'],
            'Yes' if album['relisten'] else 'No',
            'Yes' if album['favorite'] else 'No',
            csv_text(album['best_track']),
            csv_text(album['notes']),
            csv_text((album['tags'] or '').replace(',', ', ')),
            album['release_date'],
            album['track_count'],
            csv_text(album['cover_url']),
            csv_text((album['listened_via'] or '').replace(',', ', '))
        ])

    # The byte order mark tells Excel the file is UTF-8, so accented names display correctly
    return Response(
        output.getvalue().encode('utf-8-sig'),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename=musicranked-{datetime.now():%Y-%m-%d}.csv'}
    )


# Check that a file is an intact MusicRanked database
def is_valid_backup(path):
    required = {'id', 'title', 'artist', 'date_listened', 'rating', 'cover_url'}
    conn = sqlite3.connect(path)
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != 'ok':
            return False
        table = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='albums'"
        ).fetchone()
        columns = {row[1] for row in conn.execute("PRAGMA table_info(albums)")}
        return table is not None and required <= columns
    except sqlite3.DatabaseError:
        return False
    finally:
        conn.close()


# Copy the current data aside before it is replaced or erased; returns the file name
def make_safety_copy(reason):
    name = f"albums-before-{reason}-{datetime.now():%Y%m%d-%H%M%S-%f}.db"
    shutil.copy2(DB, os.path.join(os.path.dirname(DB), name))
    return name


# Restore database from an uploaded backup
@app.route('/import_db', methods=['POST'])
def import_db():
    upload = request.files.get('backup')
    if not upload or not upload.filename:
        return redirect('/debug?restore=missing')

    # Work on a temp file next to the DB so the live one is untouched until the end
    fd, temp_path = tempfile.mkstemp(suffix='.db', dir=os.path.dirname(os.path.abspath(DB)))
    os.close(fd)
    try:
        upload.save(temp_path)
        if not is_valid_backup(temp_path):
            return redirect('/debug?restore=invalid')

        # Bring older backups up to the current schema
        init_db(temp_path)

        # Keep a copy of the current data in case the wrong file was chosen
        safety_copy = make_safety_copy('restore') if os.path.exists(DB) else ''

        os.replace(temp_path, DB)
    except (OSError, sqlite3.Error) as e:
        print("Error restoring database:", e)
        return redirect('/debug?restore=failed')
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

    return redirect('/debug?restore=ok&safety_copy=' + urllib.parse.quote(safety_copy))


# Delete every album
@app.route('/reset_db', methods=['POST'])
def reset_db():
    try:
        # Nothing is erased unless the copy succeeds
        safety_copy = make_safety_copy('reset')
        conn = get_db()
        try:
            with conn:
                conn.execute("DELETE FROM albums")
                # Start album ids from 1 again
                conn.execute("DELETE FROM sqlite_sequence WHERE name = 'albums'")
        finally:
            conn.close()
    except (OSError, sqlite3.Error) as e:
        print("Error resetting database:", e)
        return redirect('/debug?reset=failed')

    return redirect('/debug?reset=ok&safety_copy=' + urllib.parse.quote(safety_copy))


if __name__ == '__main__':
    # Debug mode allows running code from the browser, so it is opt-in
    # No auto-reload: it could restart the app halfway through an update
    app.run(debug=os.environ.get('MUSICRANKED_DEBUG') == '1', use_reloader=False)