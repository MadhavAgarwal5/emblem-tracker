"""
Emblem Email Tracking Server
Tracks email opens (pixel) and link clicks.
Deploy on Railway — free tier.
"""

import io
import os
import sqlite3
from datetime import datetime

from flask import Flask, jsonify, redirect, request, send_file

app = Flask(__name__)

DB_PATH = os.environ.get('DB_PATH', 'tracking.db')
API_KEY = os.environ.get('API_KEY', 'emblem2026')

# 1x1 transparent PNG pixel
PIXEL = (
    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01'
    b'\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89'
    b'\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01'
    b'\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82'
)


# ── Database ───────────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS opens (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            tracking_id TEXT NOT NULL,
            opened_at   TEXT NOT NULL,
            ip          TEXT,
            user_agent  TEXT
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS clicks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            tracking_id TEXT NOT NULL,
            clicked_at  TEXT NOT NULL,
            ip          TEXT,
            original_url TEXT
        )
    ''')
    conn.commit()
    conn.close()


# ── Tracking endpoints ─────────────────────────────────────────────────────

@app.route('/open/<tracking_id>')
def track_open(tracking_id):
    """Serve 1x1 pixel and record open event."""
    # Ignore bot/prefetch requests
    ua = request.headers.get('User-Agent', '').lower()
    if any(x in ua for x in ['bot', 'spider', 'crawler', 'preview', 'prefetch']):
        return send_file(io.BytesIO(PIXEL), mimetype='image/png')

    conn = get_db()
    conn.execute(
        'INSERT INTO opens (tracking_id, opened_at, ip, user_agent) VALUES (?,?,?,?)',
        (tracking_id, datetime.now().isoformat(),
         request.headers.get('X-Forwarded-For', request.remote_addr),
         request.headers.get('User-Agent', ''))
    )
    conn.commit()
    conn.close()
    return send_file(io.BytesIO(PIXEL), mimetype='image/png')


@app.route('/click/<tracking_id>')
def track_click(tracking_id):
    """Record click and redirect to original URL."""
    url = request.args.get('url', 'https://emblemluggage.com')
    conn = get_db()
    conn.execute(
        'INSERT INTO clicks (tracking_id, clicked_at, ip, original_url) VALUES (?,?,?,?)',
        (tracking_id, datetime.now().isoformat(),
         request.headers.get('X-Forwarded-For', request.remote_addr),
         url)
    )
    conn.commit()
    conn.close()
    return redirect(url)


# ── Data API (used by desktop app) ────────────────────────────────────────

@app.route('/data')
def get_data():
    """Return tracking data as JSON. Requires ?key=API_KEY."""
    if request.args.get('key', '') != API_KEY:
        return jsonify({'error': 'unauthorized'}), 401

    conn = get_db()

    opens = conn.execute('''
        SELECT tracking_id,
               COUNT(*)     AS open_count,
               MIN(opened_at) AS first_opened,
               MAX(opened_at) AS last_opened
        FROM opens
        GROUP BY tracking_id
    ''').fetchall()

    clicks = conn.execute('''
        SELECT tracking_id,
               COUNT(*)      AS click_count,
               MAX(clicked_at) AS last_clicked
        FROM clicks
        GROUP BY tracking_id
    ''').fetchall()

    conn.close()

    return jsonify({
        'opens':  [dict(r) for r in opens],
        'clicks': [dict(r) for r in clicks],
    })


@app.route('/ping')
def ping():
    return 'ok', 200


# ── Launch ─────────────────────────────────────────────────────────────────

init_db()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
