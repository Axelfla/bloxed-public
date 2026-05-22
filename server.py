#!/usr/bin/env python3
"""
Netflix Clone - Serveur Flask
Lancez avec : python server.py
Puis ouvrez : http://localhost:5000
"""

from flask import Flask, jsonify, send_from_directory, request
import json
import os
import mimetypes
from datetime import datetime, timezone
from urllib.parse import quote, unquote, urlparse
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import socket
import hashlib
import hmac
import secrets
import base64
import threading
import time
import shutil
import difflib

app = Flask(__name__, static_folder='.')
PUBLIC_IP = 'YOUR-IP_PUBLIC'
PUBLIC_PORT = int(os.environ.get('PORT', 36884))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VIDEOS_FILE = os.path.join(BASE_DIR, 'videos.json')
USERS_FILE = os.path.join(BASE_DIR, 'users.json')
WATCH_HISTORY_FILE = os.path.join(BASE_DIR, 'watch_history.json')
CONFIG_FILE = os.path.join(BASE_DIR, 'site_config.json')
MEDIA_DIR = os.path.join(BASE_DIR, 'media')
HTML_SYNC_INTERVAL_SECONDS = int(os.environ.get('HTML_SYNC_INTERVAL_SECONDS', '300'))
HTML_SYNC_DIFF_FILE = os.path.join(BASE_DIR, 'sync-html-last.diff')
HTML_SYNC_TARGETS = (
    os.path.join(BASE_DIR, 'siflic', 'index.html'),
    os.path.join(BASE_DIR, 'siflic', 'public_html.html'),
)
SUPABASE_URL_RAW = os.environ.get('SUPABASE_URL', '').rstrip('/')
SUPABASE_URL = SUPABASE_URL_RAW
SUPABASE_TABLE_FROM_URL = ''
if SUPABASE_URL.endswith('/rest/v1'):
    SUPABASE_URL = SUPABASE_URL[:-8].rstrip('/')
elif SUPABASE_URL:
    parsed_supabase_url = urlparse(SUPABASE_URL)
    if parsed_supabase_url.scheme and parsed_supabase_url.netloc:
        path_parts = [p for p in parsed_supabase_url.path.split('/') if p]
        if path_parts:
            SUPABASE_TABLE_FROM_URL = unquote(path_parts[-1])
            SUPABASE_URL = f'{parsed_supabase_url.scheme}://{parsed_supabase_url.netloc}'
SUPABASE_KEY = os.environ.get('SUPABASE_KEY') or os.environ.get('SUPABASE_SERVICE_ROLE_KEY') or ''
SUPABASE_TABLE = os.environ.get('SUPABASE_TABLE', 'aaflix')
SUPABASE_VIDEOS_TABLE = os.environ.get('SUPABASE_VIDEOS_TABLE', SUPABASE_TABLE_FROM_URL or 'aaflix-vidéo')
SUPABASE_MESSAGES_TABLE = os.environ.get('SUPABASE_MESSAGES_TABLE', 'aaflix_messages')
SUPABASE_CHAT_TABLE = os.environ.get('SUPABASE_CHAT_TABLE', 'aaflix_chat')
SUPABASE_BUGS_TABLE = os.environ.get('SUPABASE_BUGS_TABLE', 'aaflix_bugs')
SUPABASE_MYLIST_TABLE = os.environ.get('SUPABASE_MYLIST_TABLE', 'aaflix_mylist')
SUPABASE_HISTORY_TABLE = os.environ.get('SUPABASE_HISTORY_TABLE', 'aaflix_history')
CLOUDINARY_CLOUD_NAME = os.environ.get('CLOUDINARY_CLOUD_NAME', '')
CLOUDINARY_API_KEY = os.environ.get('CLOUDINARY_API_KEY', '')
CLOUDINARY_API_SECRET = os.environ.get('CLOUDINARY_API_SECRET', '')
CLOUDINARY_PROFILE_FOLDER = os.environ.get('CLOUDINARY_PROFILE_FOLDER', 'aaflix_profiles')
USE_SUPABASE_USERS = bool(SUPABASE_URL and SUPABASE_KEY)
USE_SUPABASE_VIDEOS = bool(SUPABASE_URL and SUPABASE_KEY and SUPABASE_VIDEOS_TABLE)
USE_SUPABASE_MESSAGES = bool(SUPABASE_URL and SUPABASE_KEY and SUPABASE_MESSAGES_TABLE)
USE_SUPABASE_CHAT = bool(SUPABASE_URL and SUPABASE_KEY and SUPABASE_CHAT_TABLE)
USE_SUPABASE_MYLIST = bool(SUPABASE_URL and SUPABASE_KEY and SUPABASE_MYLIST_TABLE)
USE_SUPABASE_HISTORY = bool(SUPABASE_URL and SUPABASE_KEY and SUPABASE_HISTORY_TABLE)
ALLOWED_LOCAL_VIDEO_EXTENSIONS = {'.mp4'}
ADMIN_USER_ID = 0
DEFAULT_ADMIN_PASSWORD_SALT = 'admin-default-salt-2026'
DEFAULT_ADMIN_PASSWORD_HASH = 'a86dcccccbe653932df6eca941bc104b0e5bb795a6c9292f7749d18797a5265c'
AVATAR_COLORS = ['#e50914', '#0f79af', '#5d3fd3', '#2e8b57', '#d2691e', '#b22222', '#6a5acd', '#008b8b']
ALLOWED_PROFILE_IMAGE_MIMES = {'image/jpeg', 'image/png', 'image/webp', 'image/gif'}

# Mets ta clÃ© ici pour activer la recherche YouTube directement depuis le site.
# Tu peux aussi utiliser la variable d'env YOUTUBE_API_KEY (prioritaire).
DEFAULT_YOUTUBE_API_KEY = 'your key api youtube'

# Assure un bon Content-Type pour les flux HLS locaux (.m3u8 / .ts)
mimetypes.add_type('application/vnd.apple.mpegurl', '.m3u8')
mimetypes.add_type('video/mp2t', '.ts')
mimetypes.add_type('video/mp4', '.mp4')

@app.after_request
def add_cors_headers(response):
    """Autorise les appels API depuis un HTML servi sur un autre hôte."""
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Admin-Password'
    return response

@app.before_request
def block_public_routes_during_maintenance():
    """Bloque le site public pendant la maintenance, mais laisse l'admin accessible."""
    allowed_paths = (
        '/admin.html',
        '/api/admin',
        '/api/settings',
        '/site_config.json',
        '/favicon.ico'
    )
    if request.method == 'OPTIONS' or request.path.startswith(allowed_paths):
        return None
    if load_config().get('maintenance'):
        if request.path.startswith('/api/'):
            return jsonify({'error': 'Site en maintenance'}), 503
        return send_from_directory(BASE_DIR, 'index.html')
    return None

def load_videos():
    """Charge les vidÃ©os depuis depuis la database de supabase"""
    if USE_SUPABASE_VIDEOS:
        return supabase_load_videos()
    if not os.path.exists(VIDEOS_FILE):
        return []
    with open(VIDEOS_FILE, 'r', encoding='utf-8-sig') as f:
        return json.load(f)

def save_videos(videos):
    """Sauvegarde les vidÃ©os dans la database de supabase"""
    if USE_SUPABASE_VIDEOS:
        return
    with open(VIDEOS_FILE, 'w', encoding='utf-8') as f:
        json.dump(videos, f, ensure_ascii=False, indent=2)

def normalize_video(row):
    tags = row.get('tags', [])
    if isinstance(tags, str):
        try:
            tags = json.loads(tags)
        except Exception:
            tags = [t.strip() for t in tags.split(',') if t.strip()]
    return {
        'id': row.get('id'),
        'title': row.get('title') or '',
        'description': row.get('description') or '',
        'genre': row.get('genre') or 'Autre',
        'year': int(row.get('year') or datetime.now().year),
        'rating': row.get('rating') or 'NR',
        'duration': row.get('duration') or 'N/A',
        'thumbnail': row.get('thumbnail') or '',
        'video_url': row.get('video_url') or '',
        'featured': bool(row.get('featured')),
        'private': truthy_db_value(row.get('private')),
        'owner_id': normalize_owner_id(row.get('owner_id')),
        'tags': tags if isinstance(tags, list) else []
    }

def video_payload(data):
    is_private = truthy_db_value(data.get('private'))
    return {
        'title': str(data.get('title') or ''),
        'description': str(data.get('description') or ''),
        'genre': str(data.get('genre') or 'Autre'),
        'year': int(data.get('year') or datetime.now().year),
        'rating': str(data.get('rating') or 'NR'),
        'duration': str(data.get('duration') or 'N/A'),
        'thumbnail': str(data.get('thumbnail') or ''),
        'video_url': str(data.get('video_url') or ''),
        'featured': bool(data.get('featured', False)),
        'private': is_private,
        'owner_id': normalize_owner_id(data.get('owner_id')) if is_private else None,
        'tags': data.get('tags') if isinstance(data.get('tags'), list) else []
    }

def encode_password_hash(password_hash, password_salt):
    if not password_hash or not password_salt:
        return ''
    return f'pbkdf2_sha256${password_salt}${password_hash}'

def decode_password_value(value):
    value = str(value or '')
    if value.startswith('pbkdf2_sha256$'):
        parts = value.split('$', 2)
        if len(parts) == 3:
            return parts[2], parts[1], None
    return None, None, value or None

def truthy_db_value(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in ('1', 'true', 't', 'yes', 'y', 'on')

def normalize_owner_id(value):
    if value is None or value == '':
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return value

def supabase_request(method, path, body=None, query=''):
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise RuntimeError('Supabase non configure')
    encoded_path = quote(str(path), safe='')
    url = f'{SUPABASE_URL}/rest/v1/{encoded_path}{query}'
    headers = {
        'apikey': SUPABASE_KEY,
        'Authorization': f'Bearer {SUPABASE_KEY}',
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        'Prefer': 'return=representation'
    }
    data = None if body is None else json.dumps(body).encode('utf-8')
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=15) as res:
            raw = res.read().decode('utf-8')
            return json.loads(raw) if raw else None
    except HTTPError as e:
        detail = e.read().decode('utf-8', errors='replace')
        raise RuntimeError(f'Erreur Supabase {e.code}: {detail}')

def user_from_supabase_row(row):
    password_hash, password_salt, password_plain = decode_password_value(row.get('password'))
    username = row.get('username') or ''
    user_id = row.get('id')
    colors = AVATAR_COLORS if 'AVATAR_COLORS' in globals() else ['#e50914', '#0f79af', '#5d3fd3', '#2e8b57']
    try:
        color = colors[int(user_id or 0) % len(colors)]
    except Exception:
        color = '#666'
    is_admin = truthy_db_value(row.get('is_admin'))
    protected = truthy_db_value(row.get('protected')) or is_admin
    blocked = truthy_db_value(row.get('blocked'))
    return {
        'id': user_id,
        'name': username,
        'avatar': row.get('avatar') or ('#e50914' if is_admin else color),
        'password_hash': password_hash,
        'password_salt': password_salt,
        'password_plain': password_plain,
        'is_admin': is_admin,
        'protected': protected,
        'blocked': blocked
    }

def supabase_load_users():
    try:
        rows = supabase_request('GET', SUPABASE_TABLE, query='?select=id,username,password,avatar,is_admin,blocked&order=id.asc') or []
    except Exception as e:
        message = str(e)
        if 'blocked' in message:
            fallback_select = 'id,username,password,avatar,is_admin'
        elif 'avatar' in message:
            fallback_select = 'id,username,password,is_admin'
        elif 'is_admin' in message:
            fallback_select = 'id,username,password'
        else:
            raise
        rows = supabase_request('GET', SUPABASE_TABLE, query=f'?select={fallback_select}&order=id.asc') or []
        for row in rows:
            if 'is_admin' not in row:
                row['is_admin'] = str(row.get('username') or '').strip().lower() == 'admin'
            if 'blocked' not in row:
                row['blocked'] = False
    users = [user_from_supabase_row(row) for row in rows]
    if not any(u.get('is_admin') for u in users):
        digest, salt = hash_password('admin', DEFAULT_ADMIN_PASSWORD_SALT)
        payload = {
            'username': 'admin',
            'password': encode_password_hash(digest, salt),
            'is_admin': True
        }
        try:
            created = supabase_request('POST', SUPABASE_TABLE, [payload])
        except Exception as e:
            if 'is_admin' not in str(e):
                raise
            payload.pop('is_admin', None)
            created = supabase_request('POST', SUPABASE_TABLE, [payload])
            if created:
                created[0]['is_admin'] = True
        if created:
            users.insert(0, user_from_supabase_row(created[0]))
    return users

def supabase_create_user(name, password='', avatar=''):
    payload = {'username': name}
    if password:
        digest, salt = hash_password(password)
        payload['password'] = encode_password_hash(digest, salt)
    else:
        payload['password'] = ''
    avatar = str(avatar or '').strip()
    if avatar:
        payload['avatar'] = avatar
    try:
        created = supabase_request('POST', SUPABASE_TABLE, [payload])
    except Exception as e:
        if 'avatar' not in str(e):
            raise
        payload.pop('avatar', None)
        created = supabase_request('POST', SUPABASE_TABLE, [payload])
    return user_from_supabase_row(created[0])

def supabase_update_user_avatar(user_id, avatar_url):
    try:
        updated = supabase_request(
            'PATCH',
            SUPABASE_TABLE,
            {'avatar': avatar_url or ''},
            query=f'?id=eq.{quote(str(user_id))}'
        )
    except Exception as e:
        if 'avatar' in str(e):
            raise RuntimeError('Colonne avatar manquante dans la table users')
        raise
    if not updated:
        return None
    return user_from_supabase_row(updated[0])

def supabase_update_user_password(user_id, password):
    if password:
        digest, salt = hash_password(password)
        encoded = encode_password_hash(digest, salt)
    else:
        encoded = ''
    return supabase_set_user_password_value(user_id, encoded)

def supabase_set_user_password_value(user_id, encoded):
    updated = supabase_request(
        'PATCH',
        SUPABASE_TABLE,
        {'password': encoded or ''},
        query=f'?id=eq.{quote(str(user_id))}'
    )
    if not updated:
        return None
    return user_from_supabase_row(updated[0])

def supabase_update_user_blocked(user_id, blocked):
    updated = supabase_request(
        'PATCH',
        SUPABASE_TABLE,
        {'blocked': bool(blocked)},
        query=f'?id=eq.{quote(str(user_id))}'
    )
    if not updated:
        return None
    return user_from_supabase_row(updated[0])

def cloudinary_configured():
    return bool(CLOUDINARY_CLOUD_NAME and CLOUDINARY_API_KEY and CLOUDINARY_API_SECRET)

def parse_data_url_image(value):
    value = str(value or '')
    if not value.startswith('data:') or ';base64,' not in value:
        return None, None
    header, encoded = value.split(';base64,', 1)
    mime = header[5:].strip().lower()
    if mime not in ALLOWED_PROFILE_IMAGE_MIMES:
        raise ValueError('Format image non supporte')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except Exception:
        raise ValueError('Image base64 invalide')
    if len(raw) > 5 * 1024 * 1024:
        raise ValueError('Image trop lourde (max 5 Mo)')
    return mime, encoded

def cloudinary_upload_profile_image(user_id, data_url):
    if not cloudinary_configured():
        raise RuntimeError('Cloudinary non configure')
    mime, encoded = parse_data_url_image(data_url)
    if not mime:
        return ''

    timestamp = str(int(datetime.now(timezone.utc).timestamp()))
    public_id = f'{CLOUDINARY_PROFILE_FOLDER}/profile_{user_id}'
    params = {
        'overwrite': 'true',
        'public_id': public_id,
        'timestamp': timestamp
    }
    signature_base = '&'.join(f'{key}={params[key]}' for key in sorted(params))
    signature = hashlib.sha1((signature_base + CLOUDINARY_API_SECRET).encode('utf-8')).hexdigest()
    body = urlencode({
        **params,
        'api_key': CLOUDINARY_API_KEY,
        'file': f'data:{mime};base64,{encoded}',
        'signature': signature
    }).encode('utf-8')
    req = Request(
        f'https://api.cloudinary.com/v1_1/{quote(CLOUDINARY_CLOUD_NAME)}/image/upload',
        data=body,
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        method='POST'
    )
    try:
        with urlopen(req, timeout=30) as res:
            payload = json.loads(res.read().decode('utf-8') or '{}')
    except HTTPError as e:
        detail = e.read().decode('utf-8', errors='replace')
        raise RuntimeError(f'Erreur Cloudinary {e.code}: {detail}')
    return payload.get('secure_url') or payload.get('url') or ''

def supabase_delete_user(user_id):
    return supabase_request('DELETE', SUPABASE_TABLE, query=f'?id=eq.{quote(str(user_id))}')

def supabase_load_videos():
    # On demande aussi private/owner_id pour gérer correctement les vidéos privées.
    # Certaines bases anciennes n'ont pas ces colonnes : on retombe alors sur une requête sans.
    base_select = 'id,title,description,genre,year,rating,duration,thumbnail,video_url,featured,tags,private,owner_id'
    try:
        rows = supabase_request(
            'GET',
            SUPABASE_VIDEOS_TABLE,
            query=f'?select={base_select}&order=id.asc'
        ) or []
    except Exception:
        rows = supabase_request(
            'GET',
            SUPABASE_VIDEOS_TABLE,
            query='?select=id,title,description,genre,year,rating,duration,thumbnail,video_url,featured,tags&order=id.asc'
        ) or []
    return [normalize_video(row) for row in rows]

def supabase_load_public_videos():
    base_select = 'id,title,description,genre,year,rating,duration,thumbnail,video_url,featured,tags,private,owner_id'
    try:
        rows = supabase_request(
            'GET',
            SUPABASE_VIDEOS_TABLE,
            query=f'?select={base_select}&or=(private.is.false,private.is.null)&order=id.asc'
        ) or []
    except Exception:
        # Si le filtre OR Supabase echoue, on relit avec private/owner_id puis on filtre localement.
        # On ne retombe jamais sur une requete sans private ici, sinon une video privee peut fuiter
        # dans "Pour tout le monde".
        rows = supabase_request(
            'GET',
            SUPABASE_VIDEOS_TABLE,
            query=f'?select={base_select}&order=id.asc'
        ) or []
    return [video for video in (normalize_video(row) for row in rows) if not video.get('private', False)]

def supabase_create_video(data):
    created = supabase_request('POST', SUPABASE_VIDEOS_TABLE, [video_payload(data)])
    return normalize_video(created[0])

def supabase_update_video(video_id, data):
    payload = {k: v for k, v in video_payload(data).items() if k in data}
    updated = supabase_request(
        'PATCH',
        SUPABASE_VIDEOS_TABLE,
        payload,
        query=f'?id=eq.{quote(str(video_id))}'
    )
    if not updated:
        return None
    return normalize_video(updated[0])

def supabase_delete_video(video_id):
    return supabase_request('DELETE', SUPABASE_VIDEOS_TABLE, query=f'?id=eq.{quote(str(video_id))}')

def supabase_error_response(error):
    return jsonify({'error': f'Erreur Supabase videos : {error}'}), 502

def user_is_admin(user_id):
    return any(u.get('id') == user_id and u.get('is_admin') for u in load_users())

def normalize_message(row):
    return {
        'id': row.get('id'),
        'author': row.get('author') or 'Admin',
        'message': row.get('message') or '',
        'created_at': row.get('created_at') or ''
    }

def supabase_load_messages():
    if not USE_SUPABASE_MESSAGES:
        raise RuntimeError('Messages Supabase non configures')
    rows = supabase_request(
        'GET',
        SUPABASE_MESSAGES_TABLE,
        query='?select=id,author,message,created_at&order=created_at.desc&limit=30'
    ) or []
    return [normalize_message(row) for row in rows]

def supabase_create_message(data):
    if not USE_SUPABASE_MESSAGES:
        raise RuntimeError('Messages Supabase non configures')
    payload = {
        'author': str(data.get('author') or 'Admin').strip()[:80] or 'Admin',
        'message': str(data.get('message') or '').strip()
    }
    if not payload['message']:
        raise ValueError('Message obligatoire')
    created = supabase_request('POST', SUPABASE_MESSAGES_TABLE, [payload])
    return normalize_message(created[0])

def supabase_delete_message(message_id):
    if not USE_SUPABASE_MESSAGES:
        raise RuntimeError('Messages Supabase non configures')
    return supabase_request('DELETE', SUPABASE_MESSAGES_TABLE, query=f'?id=eq.{quote(str(message_id))}')

def normalize_history_row(row):
    return {
        'user_id': normalize_owner_id(row.get('user_id')),
        'video_id': normalize_owner_id(row.get('video_id')),
        'position': int(row.get('position') or 0),
        'duration': int(row.get('duration') or 0),
        'updated_at': row.get('updated_at') or '',
        'completed': truthy_db_value(row.get('completed'))
    }

def supabase_get_user_history(user_id):
    rows = supabase_request(
        'GET',
        SUPABASE_HISTORY_TABLE,
        query=f'?select=user_id,video_id,position,duration,updated_at,completed&user_id=eq.{quote(str(user_id))}&order=updated_at.desc'
    ) or []
    return [normalize_history_row(row) for row in rows]

def supabase_get_user_video_history(user_id, video_id):
    rows = supabase_request(
        'GET',
        SUPABASE_HISTORY_TABLE,
        query=f'?select=user_id,video_id,position,duration,updated_at,completed&user_id=eq.{quote(str(user_id))}&video_id=eq.{quote(str(video_id))}&limit=1'
    ) or []
    return normalize_history_row(rows[0]) if rows else None

def supabase_delete_user_history_item(user_id, video_id):
    return supabase_request(
        'DELETE',
        SUPABASE_HISTORY_TABLE,
        query=f'?user_id=eq.{quote(str(user_id))}&video_id=eq.{quote(str(video_id))}'
    )

def supabase_upsert_user_history(payload):
    user_id = payload['user_id']
    video_id = payload['video_id']
    updated = supabase_request(
        'PATCH',
        SUPABASE_HISTORY_TABLE,
        payload,
        query=f'?user_id=eq.{quote(str(user_id))}&video_id=eq.{quote(str(video_id))}'
    ) or []
    if updated:
        return normalize_history_row(updated[0]), False
    created = supabase_request('POST', SUPABASE_HISTORY_TABLE, [payload]) or []
    return normalize_history_row(created[0]), True

def supabase_delete_history_for_user(user_id):
    return supabase_request('DELETE', SUPABASE_HISTORY_TABLE, query=f'?user_id=eq.{quote(str(user_id))}')

def supabase_delete_history_for_video(video_id):
    return supabase_request('DELETE', SUPABASE_HISTORY_TABLE, query=f'?video_id=eq.{quote(str(video_id))}')

def normalize_chat_message(row):
    return {
        'id': row.get('id'),
        'user_id': row.get('user_id'),
        'author': row.get('author') or 'Invite',
        'message': row.get('message') or '',
        'created_at': row.get('created_at') or ''
    }

def supabase_load_chat_messages():
    if not USE_SUPABASE_CHAT:
        raise RuntimeError('Chat Supabase non configure')
    rows = supabase_request(
        'GET',
        SUPABASE_CHAT_TABLE,
        query='?select=id,user_id,author,message,created_at&order=created_at.desc&limit=80'
    ) or []
    return [normalize_chat_message(row) for row in reversed(rows)]

def supabase_create_chat_message(data):
    if not USE_SUPABASE_CHAT:
        raise RuntimeError('Chat Supabase non configure')
    message = str(data.get('message') or '').strip()
    if not message:
        raise ValueError('Message obligatoire')
    payload = {
        'user_id': data.get('user_id'),
        'author': str(data.get('author') or 'Invite').strip()[:80] or 'Invite',
        'message': message[:1000]
    }
    created = supabase_request('POST', SUPABASE_CHAT_TABLE, [payload])
    return normalize_chat_message(created[0])

def default_users():
    """Profils par dÃ©faut (type Netflix)."""
    return [
        {
            'id': ADMIN_USER_ID,
            'name': 'admin',
            'avatar': '#e50914',
            'password_hash': DEFAULT_ADMIN_PASSWORD_HASH,
            'password_salt': DEFAULT_ADMIN_PASSWORD_SALT,
            'is_admin': True,
            'protected': True,
            'blocked': False
        },
        {'id': 1, 'name': 'lol', 'avatar': '#e50914', 'password_hash': None, 'password_salt': None, 'blocked': False},
        {'id': 2, 'name': 'Invite', 'avatar': '#0f79af', 'password_hash': None, 'password_salt': None, 'blocked': False}
    ]

def ensure_admin_user(users):
    """Garantit qu'un profil admin existe et ne peut pas etre supprime."""
    admin = next((u for u in users if u.get('id') == ADMIN_USER_ID or str(u.get('name', '')).lower() == 'admin'), None)
    changed = False
    if admin is None:
        users.insert(0, default_users()[0])
        return True

    if admin.get('id') != ADMIN_USER_ID:
        admin['id'] = ADMIN_USER_ID
        changed = True
    if admin.get('name') != 'admin':
        admin['name'] = 'admin'
        changed = True
    if admin.get('avatar') is None:
        admin['avatar'] = '#e50914'
        changed = True
    if not admin.get('password_hash') or not admin.get('password_salt'):
        admin['password_hash'] = DEFAULT_ADMIN_PASSWORD_HASH
        admin['password_salt'] = DEFAULT_ADMIN_PASSWORD_SALT
        changed = True
    if not admin.get('is_admin'):
        admin['is_admin'] = True
        changed = True
    if not admin.get('protected'):
        admin['protected'] = True
        changed = True
    if admin.get('blocked'):
        admin['blocked'] = False
        changed = True
    return changed

def load_users():
    """Charge les utilisateurs depuis users.json (ou profils par dÃ©faut)."""
    if USE_SUPABASE_USERS:
        return supabase_load_users()
    if not os.path.exists(USERS_FILE):
        users = default_users()
        save_users(users)
        return users
    with open(USERS_FILE, 'r', encoding='utf-8-sig') as f:
        users = json.load(f)
    if not users:
        users = default_users()
        save_users(users)
    elif ensure_admin_user(users):
        save_users(users)
    return users

def save_users(users):
    """Sauvegarde les utilisateurs dans users.json."""
    if USE_SUPABASE_USERS:
        for user in users:
            password_hash = user.get('password_hash')
            password_salt = user.get('password_salt')
            if password_hash and password_salt:
                supabase_set_user_password_value(user.get('id'), encode_password_hash(password_hash, password_salt))
        return
    with open(USERS_FILE, 'w', encoding='utf-8') as f:
        json.dump(users, f, ensure_ascii=False, indent=2)

def default_config():
    return {
        'maintenance': False,
        'admin_password_hash': DEFAULT_ADMIN_PASSWORD_HASH,
        'admin_password_salt': DEFAULT_ADMIN_PASSWORD_SALT
    }

def load_config():
    if not os.path.exists(CONFIG_FILE):
        config = default_config()
        save_config(config)
        return config
    with open(CONFIG_FILE, 'r', encoding='utf-8-sig') as f:
        config = json.load(f)
    changed = False
    defaults = default_config()
    for key, value in defaults.items():
        if key not in config:
            config[key] = value
            changed = True
    if changed:
        save_config(config)
    return config

def save_config(config):
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

def hash_password(password, salt=None):
    """Hash PBKDF2 SHA-256 d'un mot de passe."""
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode('utf-8'),
        salt.encode('utf-8'),
        200_000
    ).hex()
    return digest, salt

def verify_password(password, stored_hash, stored_salt):
    if not stored_hash or not stored_salt:
        return False
    candidate, _ = hash_password(password, stored_salt)
    return hmac.compare_digest(candidate, stored_hash)

def verify_app_user_password(user, password):
    if user.get('password_plain') is not None:
        return hmac.compare_digest(password, str(user.get('password_plain')))
    return verify_password(password, user.get('password_hash'), user.get('password_salt'))

def sanitize_user(user):
    """Nettoie les champs sensibles avant réponse API."""
    return {
        'id': user.get('id'),
        'name': user.get('name'),
        'avatar': user.get('avatar'),
        'has_password': bool(user.get('password_hash') or user.get('password_plain')),
        'is_admin': bool(user.get('is_admin')),
        'protected': bool(user.get('protected')),
        'blocked': bool(user.get('blocked'))
    }

def require_admin_password():
    data = request.get_json(silent=True) or {}
    password = request.headers.get('X-Admin-Password') or str(data.get('admin_password', '') or '')
    if USE_SUPABASE_USERS:
        admin = next((u for u in load_users() if u.get('is_admin')), None)
        if not admin or not password or not verify_app_user_password(admin, password):
            return None, (jsonify({'error': 'Mot de passe admin incorrect'}), 401)
        return data, None
    config = load_config()
    if not password or not verify_password(password, config.get('admin_password_hash'), config.get('admin_password_salt')):
        return None, (jsonify({'error': 'Mot de passe admin incorrect'}), 401)
    return data, None

def load_watch_history():
    """Charge l'historique de visionnage."""
    if not os.path.exists(WATCH_HISTORY_FILE):
        return []
    with open(WATCH_HISTORY_FILE, 'r', encoding='utf-8-sig') as f:
        return json.load(f)

def save_watch_history(history):
    """Sauvegarde l'historique de visionnage."""
    with open(WATCH_HISTORY_FILE, 'w', encoding='utf-8') as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

def file_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

def sync_html_copies_once():
    """Synchronise les copies HTML avec index.html seulement si elles different."""
    source = os.path.join(BASE_DIR, 'index.html')
    if not os.path.exists(source):
        print('[html-sync] index.html introuvable')
        return False

    changed = False
    diff_chunks = []

    with open(source, 'r', encoding='utf-8', errors='replace') as f:
        source_lines = f.readlines()

    for target in HTML_SYNC_TARGETS:
        relative = os.path.relpath(target, BASE_DIR)
        if os.path.exists(target) and file_sha256(source) == file_sha256(target):
            print(f'[html-sync] {relative} deja a jour')
            continue

        changed = True
        if os.path.exists(target):
            with open(target, 'r', encoding='utf-8', errors='replace') as f:
                target_lines = f.readlines()
            diff = difflib.unified_diff(
                target_lines,
                source_lines,
                fromfile=relative,
                tofile='index.html',
                lineterm=''
            )
            diff_chunks.extend([line.rstrip('\n') for line in diff])
        else:
            diff_chunks.append(f'--- {relative}')
            diff_chunks.append('+++ index.html')
            diff_chunks.append('Fichier absent, copie complete creee depuis index.html.')

        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(source, target)
        print(f'[html-sync] {relative} synchronise depuis index.html')

    if changed:
        with open(HTML_SYNC_DIFF_FILE, 'w', encoding='utf-8') as f:
            f.write('\n'.join(diff_chunks))
        print(f'[html-sync] changements sauvegardes dans {os.path.basename(HTML_SYNC_DIFF_FILE)}')
    elif os.path.exists(HTML_SYNC_DIFF_FILE):
        os.remove(HTML_SYNC_DIFF_FILE)

    return changed

def html_sync_worker():
    while True:
        try:
            sync_html_copies_once()
        except Exception as e:
            print(f'[html-sync] erreur: {e}')
        time.sleep(max(30, HTML_SYNC_INTERVAL_SECONDS))

def start_html_sync_thread():
    sync_html_copies_once()
    thread = threading.Thread(target=html_sync_worker, name='html-sync', daemon=True)
    thread.start()
    print(f'[html-sync] actif toutes les {HTML_SYNC_INTERVAL_SECONDS // 60} min')

def user_exists(user_id):
    return any(u['id'] == user_id for u in load_users())

def video_exists(video_id):
    return any(v['id'] == video_id for v in load_videos())

def ensure_media_dir():
    os.makedirs(MEDIA_DIR, exist_ok=True)

def list_local_media_files():
    """Retourne la liste des fichiers mp4 disponibles dans media/."""
    ensure_media_dir()
    results = []
    for name in sorted(os.listdir(MEDIA_DIR)):
        path = os.path.join(MEDIA_DIR, name)
        if not os.path.isfile(path):
            continue
        ext = os.path.splitext(name)[1].lower()
        if ext not in ALLOWED_LOCAL_VIDEO_EXTENSIONS:
            continue
        results.append({
            'filename': name,
            'url': f'/media/{quote(name)}',
            'size': os.path.getsize(path)
        })
    return results

def get_youtube_api_key():
    """Retourne la clÃ© API YouTube depuis env ou header."""
    key = os.getenv('YOUTUBE_API_KEY', '').strip()
    if key:
        return key
    if DEFAULT_YOUTUBE_API_KEY and DEFAULT_YOUTUBE_API_KEY != 'PASTE_YOUR_YOUTUBE_API_KEY_HERE':
        return DEFAULT_YOUTUBE_API_KEY
    return request.headers.get('X-YouTube-Api-Key', '').strip()

def get_local_ip():
    """Retourne l'IP locale probable de la machine."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('8.8.8.8', 80))
            return s.getsockname()[0]
    except Exception:
        return '127.0.0.1'

# â”€â”€â”€ Routes API â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@app.route('/api/videos', methods=['GET'])
def get_videos():
    """Retourne uniquement les videos publiques, visibles par tout le monde."""
    genre = request.args.get('genre')

    if USE_SUPABASE_VIDEOS:
        try:
            videos = supabase_load_public_videos()
        except Exception as e:
            return supabase_error_response(e)
    else:
        videos = load_videos()
        videos = [v for v in videos if not v.get('private', False)]
    
    if genre and genre != 'Tous':
        videos = [v for v in videos if v.get('genre') == genre]
    return jsonify(videos)

@app.route('/api/<path:_>', methods=['OPTIONS'])
def api_options(_):
    return ('', 204)


@app.route('/api/<int:user_id>/prive', methods=['GET'])
@app.route('/api/users/<int:user_id>/prive', methods=['GET'])
def get_private_videos(user_id):
    """Retourne les videos privees pour un utilisateur. Les admins voient toutes les videos privees."""
    if not user_exists(user_id):
        return jsonify({'error': 'Utilisateur non trouve'}), 404

    is_admin = user_is_admin(user_id)

    # Utiliser Supabase si configuré
    if USE_SUPABASE_VIDEOS:
        base_select = 'id,title,description,genre,year,rating,duration,thumbnail,video_url,featured,tags,private,owner_id'
        try:
            if is_admin:
                query = f'?select={base_select}&private=eq.true&order=id.asc'
            else:
                query = f'?select={base_select}&owner_id=eq.{quote(str(user_id))}&private=eq.true&order=id.asc'
            rows = supabase_request('GET', SUPABASE_VIDEOS_TABLE, query=query) or []
            videos = [normalize_video(row) for row in rows]
        except Exception as e:
            return supabase_error_response(e)
    else:
        videos = load_videos()
        if is_admin:
            videos = [v for v in videos if v.get('private', False)]
        else:
            videos = [v for v in videos if v.get('private', False) and int(v.get('owner_id') or 0) == user_id]
    return jsonify(videos)

@app.route('/api/videos/<int:video_id>', methods=['GET'])
def get_video(video_id):
    """Retourne une vidÃ©o par son ID"""
    videos = load_videos()
    video = next((v for v in videos if v['id'] == video_id), None)
    if not video:
        return jsonify({'error': 'VidÃ©o non trouvÃ©e'}), 404
    return jsonify(video)

@app.route('/api/videos', methods=['POST'])
def add_video():
    """Ajoute une nouvelle vidÃ©o"""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'DonnÃ©es invalides'}), 400
    
    required = ['title', 'description', 'genre', 'year', 'thumbnail', 'video_url']
    missing = [f for f in required if not data.get(f)]
    if missing:
        return jsonify({'error': f'Champs manquants : {", ".join(missing)}'}), 400
    
    if USE_SUPABASE_VIDEOS:
        try:
            new_video = supabase_create_video(data)
            return jsonify(new_video), 201
        except Exception as e:
            return supabase_error_response(e)

    videos = load_videos()
    new_id = max((v['id'] for v in videos), default=0) + 1
    new_video = {'id': new_id, **video_payload(data)}
    videos.append(new_video)
    save_videos(videos)
    return jsonify(new_video), 201

@app.route('/api/videos/<int:video_id>', methods=['PUT'])
def update_video(video_id):
    """Met Ã  jour une vidÃ©o existante"""
    data = request.get_json()
    videos = load_videos()
    idx = next((i for i, v in enumerate(videos) if v['id'] == video_id), None)
    if idx is None:
        return jsonify({'error': 'VidÃ©o non trouvÃ©e'}), 404
    if USE_SUPABASE_VIDEOS:
        try:
            updated = supabase_update_video(video_id, data)
            return jsonify(updated)
        except Exception as e:
            return supabase_error_response(e)
    videos[idx].update(data)
    save_videos(videos)
    return jsonify(videos[idx])

@app.route('/api/videos/<int:video_id>', methods=['DELETE'])
def delete_video(video_id):
    """Supprime une vidÃ©o"""
    videos = load_videos()
    new_videos = [v for v in videos if v['id'] != video_id]
    if len(new_videos) == len(videos):
        return jsonify({'error': 'VidÃ©o non trouvÃ©e'}), 404
    if USE_SUPABASE_VIDEOS:
        try:
            supabase_delete_video(video_id)
            if USE_SUPABASE_HISTORY:
                supabase_delete_history_for_video(video_id)
        except Exception as e:
            return supabase_error_response(e)
        history = load_watch_history()
        history = [h for h in history if h.get('video_id') != video_id]
        save_watch_history(history)
        return jsonify({'message': 'VidÃ©o supprimÃ©e avec succÃ¨s'})
    save_videos(new_videos)
    history = load_watch_history()
    history = [h for h in history if h.get('video_id') != video_id]
    save_watch_history(history)
    return jsonify({'message': 'VidÃ©o supprimÃ©e avec succÃ¨s'})

@app.route('/api/genres', methods=['GET'])
def get_genres():
    """Retourne tous les genres disponibles"""
    videos = load_videos()
    genres = sorted(set(v['genre'] for v in videos))
    return jsonify(['Tous'] + genres)

@app.route('/api/local-media', methods=['GET'])
def get_local_media():
    """Liste les fichiers vidÃ©o locaux (.mp4) prÃ©sents dans media/."""
    return jsonify(list_local_media_files())

@app.route('/api/videos/import-local', methods=['POST'])
def import_local_video():
    """Ajoute une vidÃ©o depuis un fichier local media/*.mp4."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'DonnÃ©es invalides'}), 400

    filename = str(data.get('filename', '')).strip()
    if not filename:
        return jsonify({'error': 'filename est obligatoire'}), 400
    if os.path.basename(filename) != filename:
        return jsonify({'error': 'filename invalide'}), 400

    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_LOCAL_VIDEO_EXTENSIONS:
        return jsonify({'error': 'Seuls les fichiers .mp4 sont autorisÃ©s'}), 400

    file_path = os.path.join(MEDIA_DIR, filename)
    if not os.path.exists(file_path):
        return jsonify({'error': f'Fichier introuvable dans {MEDIA_DIR}/'}), 404

    local_url = f'/media/{quote(filename)}'
    videos = load_videos()
    if any(v.get('video_url') == local_url for v in videos):
        return jsonify({'error': 'Ce fichier est dÃ©jÃ  importÃ©'}), 400

    default_title = os.path.splitext(filename)[0].replace('_', ' ').replace('-', ' ').strip() or filename

    new_video_data = {
        'title': str(data.get('title') or default_title),
        'description': str(data.get('description') or f'VidÃ©o locale importÃ©e depuis {filename}'),
        'genre': str(data.get('genre') or 'Local'),
        'year': int(data.get('year') or datetime.now().year),
        'rating': str(data.get('rating') or 'NR'),
        'duration': str(data.get('duration') or 'N/A'),
        'thumbnail': str(data.get('thumbnail') or f'https://picsum.photos/seed/{quote(filename)}/400/225'),
        'video_url': local_url,
        'featured': bool(data.get('featured', False)),
        'tags': data.get('tags', ['Local', 'MP4'])
    }

    if USE_SUPABASE_VIDEOS:
        try:
            return jsonify(supabase_create_video(new_video_data)), 201
        except Exception as e:
            return supabase_error_response(e)

    new_id = max((v['id'] for v in videos), default=0) + 1
    new_video = {'id': new_id, **new_video_data}
    videos.append(new_video)
    save_videos(videos)
    return jsonify(new_video), 201

@app.route('/api/youtube/search', methods=['GET'])
def youtube_search():
    """Recherche des vidÃ©os YouTube via Data API v3."""
    api_key = get_youtube_api_key()
    if not api_key:
        return jsonify({'error': 'ClÃ© API YouTube manquante (YOUTUBE_API_KEY ou X-YouTube-Api-Key)'}), 400

    q = str(request.args.get('q', '')).strip()
    if not q:
        return jsonify({'error': 'Le paramÃ¨tre q est obligatoire'}), 400

    try:
        max_results = int(request.args.get('maxResults', 8))
    except ValueError:
        return jsonify({'error': 'maxResults invalide'}), 400
    max_results = max(1, min(max_results, 25))

    params = {
        'part': 'snippet',
        'type': 'video',
        'q': q,
        'maxResults': max_results,
        'key': api_key
    }
    url = f"https://www.googleapis.com/youtube/v3/search?{urlencode(params)}"

    try:
        with urlopen(url, timeout=10) as res:
            payload = json.loads(res.read().decode('utf-8'))
    except HTTPError as e:
        body = e.read().decode('utf-8', errors='ignore')
        return jsonify({'error': f'YouTube API HTTP {e.code}', 'details': body[:500]}), 502
    except URLError:
        return jsonify({'error': 'Impossible de joindre YouTube API'}), 502
    except Exception:
        return jsonify({'error': 'RÃ©ponse YouTube invalide'}), 502

    items = []
    for item in payload.get('items', []):
        video_id = (item.get('id') or {}).get('videoId')
        snippet = item.get('snippet') or {}
        if not video_id:
            continue
        thumbnails = snippet.get('thumbnails') or {}
        thumb = (
            (thumbnails.get('high') or {}).get('url')
            or (thumbnails.get('medium') or {}).get('url')
            or (thumbnails.get('default') or {}).get('url')
            or ''
        )
        items.append({
            'video_id': video_id,
            'title': snippet.get('title', ''),
            'description': snippet.get('description', ''),
            'channel_title': snippet.get('channelTitle', ''),
            'published_at': snippet.get('publishedAt', ''),
            'thumbnail': thumb,
            'url': f'https://www.youtube.com/watch?v={video_id}'
        })

    return jsonify({'items': items, 'total': len(items)})


@app.route('/api/youtube/captions/<video_id>', methods=['GET'])
def youtube_captions(video_id):
    """Récupère les sous-titres d'une vidéo YouTube.
    - Sans ?lang : liste les pistes disponibles
    - Avec ?lang=fr : retourne le transcript complet
    """
    import re as _re

    lang = request.args.get('lang', '').strip()

    HEADERS = {
        'User-Agent': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/124.0.0.0 Safari/537.36'
        ),
        'Accept-Language': 'fr-FR,fr;q=0.9,en;q=0.8',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    }

    try:
        # 1. Charger la page YouTube pour extraire captionTracks + baseUrl
        page_url = f"https://www.youtube.com/watch?v={video_id}"
        req = Request(page_url, headers=HEADERS)
        with urlopen(req, timeout=15) as res:
            html = res.read().decode('utf-8', errors='replace')

        # Extraire le bloc captionTracks du JSON initial de YouTube
        m = _re.search(r'"captionTracks":(\[.*?\])', html)
        if not m:
            return jsonify({'available': [], 'error': 'Aucune piste de sous-titres trouvée'}), 404

        tracks_raw = json.loads(m.group(1))

        available = []
        for t in tracks_raw:
            available.append({
                'language': t.get('name', {}).get('simpleText', t.get('languageCode', '')),
                'language_code': t.get('languageCode', ''),
                'is_generated': t.get('kind') == 'asr',
                'base_url': t.get('baseUrl', '')
            })

        if not lang:
            # Ne pas exposer base_url au client
            return jsonify({'available': [
                {k: v for k, v in t.items() if k != 'base_url'}
                for t in available
            ]})

        # 2. Choisir la piste
        target = next((t for t in available if t['language_code'] == lang), None)
        if target is None:
            target = next((t for t in available if t['language_code'].startswith(lang[:2])), None)
        if target is None:
            target = available[0]

        base_url = target.get('base_url', '')
        if not base_url:
            return jsonify({'error': 'URL de transcript introuvable', 'available': available}), 404

        # 3. Télécharger le transcript en json3
        timed_url = base_url + '&fmt=json3'
        req2 = Request(timed_url, headers=HEADERS)
        with urlopen(req2, timeout=10) as res2:
            body = res2.read().decode('utf-8')

        if not body.strip().startswith('{'):
            return jsonify({'error': 'Transcript vide', 'available': available}), 404

        timed_data = json.loads(body)

        transcript = []
        for event in timed_data.get('events', []):
            segs = event.get('segs')
            if not segs:
                continue
            text = ''.join(s.get('utf8', '') for s in segs).strip()
            if not text or text == '\n':
                continue
            transcript.append({
                'start': round(event.get('tStartMs', 0) / 1000, 3),
                'dur':   round(event.get('dDurationMs', 2000) / 1000, 3),
                'text':  text
            })

        return jsonify({
            'available': [{k: v for k, v in t.items() if k != 'base_url'} for t in available],
            'lang': target['language_code'],
            'transcript': transcript
        })

    except HTTPError as e:
        return jsonify({'error': f'HTTP {e.code}', 'available': []}), 502
    except Exception as e:
        return jsonify({'error': str(e), 'available': []}), 502

@app.route('/api/users', methods=['GET'])
def get_users():
    """Retourne tous les profils utilisateurs."""
    try:
        users = load_users()
        return jsonify([sanitize_user(u) for u in users])
    except Exception as e:
        return jsonify({'error': f'Erreur chargement users : {e}'}), 502

@app.route('/api/settings', methods=['GET'])
def get_public_settings():
    """Retourne les reglages visibles par le site."""
    config = load_config()
    return jsonify({'maintenance': bool(config.get('maintenance'))})

@app.route('/api/messages', methods=['GET'])
def get_public_messages():
    """Retourne les messages de mise a jour visibles sur le site."""
    try:
        return jsonify(supabase_load_messages())
    except Exception:
        return jsonify([])

@app.route('/api/chat', methods=['GET'])
def get_chat_messages():
    """Retourne les derniers messages du chat."""
    try:
        return jsonify(supabase_load_chat_messages())
    except Exception as e:
        return jsonify({'error': f'Erreur chat Supabase : {e}'}), 502

@app.route('/api/chat', methods=['POST'])
def add_chat_message():
    """Ajoute un message dans le chat."""
    data = request.get_json() or {}
    try:
        return jsonify(supabase_create_chat_message(data)), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Erreur chat Supabase : {e}'}), 502

@app.route('/api/admin/login', methods=['POST'])
def admin_login():
    """Verifie le mot de passe de la page admin."""
    _, error = require_admin_password()
    if error:
        return error
    return jsonify({'ok': True})

@app.route('/api/admin/users', methods=['GET'])
def admin_get_users():
    """Liste les profils pour la page admin."""
    _, error = require_admin_password()
    if error:
        return error
    users = load_users()
    return jsonify([sanitize_user(u) for u in users])

@app.route('/api/admin/users/<int:user_id>/password', methods=['PUT'])
def admin_set_user_password(user_id):
    """Modifie le mot de passe d'un profil depuis la page admin."""
    data, error = require_admin_password()
    if error:
        return error
    password = str(data.get('password', '') or '')
    users = load_users()
    idx = next((i for i, u in enumerate(users) if u.get('id') == user_id), None)
    if idx is None:
        return jsonify({'error': 'Utilisateur non trouve'}), 404

    if USE_SUPABASE_USERS:
        if not password and users[idx].get('is_admin'):
            return jsonify({'error': 'Le profil admin doit garder un mot de passe'}), 400
        updated = supabase_update_user_password(user_id, password)
        return jsonify(sanitize_user(updated))

    if password:
        digest, salt = hash_password(password)
        users[idx]['password_hash'] = digest
        users[idx]['password_salt'] = salt
    elif users[idx].get('is_admin'):
        return jsonify({'error': 'Le profil admin doit garder un mot de passe'}), 400
    else:
        users[idx]['password_hash'] = None
        users[idx]['password_salt'] = None

    save_users(users)
    return jsonify(sanitize_user(users[idx]))

@app.route('/api/admin/users/<int:user_id>/blocked', methods=['PUT'])
def admin_set_user_blocked(user_id):
    """Bloque ou debloque la connexion a un profil depuis la page admin."""
    data, error = require_admin_password()
    if error:
        return error
    blocked = bool(data.get('blocked'))
    users = load_users()
    idx = next((i for i, u in enumerate(users) if u.get('id') == user_id), None)
    if idx is None:
        return jsonify({'error': 'Utilisateur non trouve'}), 404
    if users[idx].get('is_admin') or users[idx].get('protected'):
        return jsonify({'error': 'Ce profil ne peut pas etre bloque'}), 403

    if USE_SUPABASE_USERS:
        try:
            updated = supabase_update_user_blocked(user_id, blocked)
            return jsonify(sanitize_user(updated))
        except Exception as e:
            return jsonify({'error': f'Erreur blocage Supabase : {e}'}), 502

    users[idx]['blocked'] = blocked
    save_users(users)
    return jsonify(sanitize_user(users[idx]))

@app.route('/api/admin/maintenance', methods=['PUT'])
def admin_set_maintenance():
    """Active ou desactive le mode maintenance."""
    data, error = require_admin_password()
    if error:
        return error
    config = load_config()
    config['maintenance'] = bool(data.get('maintenance'))
    save_config(config)
    return jsonify({'maintenance': config['maintenance']})

@app.route('/api/admin/messages', methods=['GET'])
def admin_get_messages():
    """Liste les messages de mise a jour depuis Supabase."""
    _, error = require_admin_password()
    if error:
        return error
    try:
        return jsonify(supabase_load_messages())
    except Exception as e:
        return jsonify({'error': f'Erreur messages Supabase : {e}'}), 502

@app.route('/api/admin/messages', methods=['POST'])
def admin_add_message():
    """Ajoute un message de mise a jour depuis la page admin."""
    data, error = require_admin_password()
    if error:
        return error
    try:
        return jsonify(supabase_create_message(data)), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Erreur messages Supabase : {e}'}), 502

@app.route('/api/admin/messages/<int:message_id>', methods=['DELETE'])
def admin_delete_message(message_id):
    """Supprime un message de mise a jour."""
    _, error = require_admin_password()
    if error:
        return error
    try:
        supabase_delete_message(message_id)
        return jsonify({'message': 'Message supprime'})
    except Exception as e:
        return jsonify({'error': f'Erreur messages Supabase : {e}'}), 502

@app.route('/api/users', methods=['POST'])
def add_user():
    """Ajoute un profil utilisateur."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'DonnÃ©es invalides'}), 400

    name = str(data.get('name', '')).strip()
    avatar = str(data.get('avatar', '#444')).strip() or '#444'
    avatar_image = str(data.get('avatar_image', '') or '')
    password = str(data.get('password', '') or '')
    if not name:
        return jsonify({'error': 'Le nom est obligatoire'}), 400

    users = load_users()
    if any(u['name'].lower() == name.lower() for u in users):
        return jsonify({'error': 'Ce nom de profil existe dÃ©jÃ '}), 400

    if USE_SUPABASE_USERS:
        user = supabase_create_user(name, password, avatar)
        if avatar_image:
            try:
                avatar_url = cloudinary_upload_profile_image(user.get('id'), avatar_image)
                if avatar_url:
                    user = supabase_update_user_avatar(user.get('id'), avatar_url) or {**user, 'avatar': avatar_url}
            except ValueError as e:
                return jsonify({'error': str(e)}), 400
            except Exception as e:
                return jsonify({'error': f'Erreur upload Cloudinary : {e}'}), 502
        return jsonify(sanitize_user(user)), 201

    new_id = max((u['id'] for u in users), default=0) + 1
    password_hash = None
    password_salt = None
    if password:
        password_hash, password_salt = hash_password(password)

    user = {
        'id': new_id,
        'name': name,
        'avatar': avatar,
        'password_hash': password_hash,
        'password_salt': password_salt
    }
    if avatar_image:
        try:
            avatar_url = cloudinary_upload_profile_image(new_id, avatar_image)
            if avatar_url:
                user['avatar'] = avatar_url
        except ValueError as e:
            return jsonify({'error': str(e)}), 400
        except Exception as e:
            return jsonify({'error': f'Erreur upload Cloudinary : {e}'}), 502
    users.append(user)
    save_users(users)
    return jsonify(sanitize_user(user)), 201

@app.route('/api/users/<int:user_id>', methods=['DELETE'])
def delete_user(user_id):
    """Supprime un profil utilisateur."""
    _, error = require_admin_password()
    if error:
        return error
    users = load_users()
    user = next((u for u in users if u.get('id') == user_id), None)
    if user and (user.get('protected') or user.get('is_admin')):
        return jsonify({'error': 'Le profil admin ne peut pas etre supprime'}), 403
    if len(users) <= 1:
        return jsonify({'error': 'Impossible de supprimer le dernier profil'}), 400
    if USE_SUPABASE_USERS:
        if not user:
            return jsonify({'error': 'Utilisateur non trouvÃ©'}), 404
        try:
            if USE_SUPABASE_HISTORY:
                supabase_delete_history_for_user(user_id)
            supabase_delete_user(user_id)
        except Exception as e:
            return jsonify({'error': f'Erreur suppression utilisateur : {e}'}), 502
        history = load_watch_history()
        history = [h for h in history if h.get('user_id') != user_id]
        save_watch_history(history)
        return jsonify({'message': 'Utilisateur supprimÃ© avec succÃ¨s'})
    new_users = [u for u in users if u['id'] != user_id]
    if len(new_users) == len(users):
        return jsonify({'error': 'Utilisateur non trouvÃ©'}), 404
    save_users(new_users)
    history = load_watch_history()
    history = [h for h in history if h.get('user_id') != user_id]
    save_watch_history(history)
    return jsonify({'message': 'Utilisateur supprimÃ© avec succÃ¨s'})

@app.route('/api/users/<int:user_id>/verify-password', methods=['POST'])
def verify_user_password(user_id):
    """Vérifie le mot de passe d'un profil."""
    data = request.get_json() or {}
    password = str(data.get('password', '') or '')
    users = load_users()
    user = next((u for u in users if u.get('id') == user_id), None)
    if not user:
        return jsonify({'error': 'Utilisateur non trouve'}), 404
    if user.get('blocked'):
        return jsonify({'ok': False, 'error': 'Ce compte a ete recupere pour enquete'}), 423

    if not user.get('password_hash') and user.get('password_plain') is None:
        # Profil sans mot de passe -> accès libre
        return jsonify({'ok': True, 'has_password': False})

    if not password:
        return jsonify({'ok': False, 'error': 'Mot de passe requis'}), 401

    ok = verify_app_user_password(user, password)
    if not ok:
        return jsonify({'ok': False, 'error': 'Mot de passe incorrect'}), 401
    return jsonify({'ok': True, 'has_password': True})

@app.route('/api/users/<int:user_id>/password', methods=['PUT'])
def set_user_password(user_id):
    """Ajoute/retire/modifie un mot de passe de profil."""
    data = request.get_json() or {}
    password = str(data.get('password', '') or '')
    users = load_users()
    idx = next((i for i, u in enumerate(users) if u.get('id') == user_id), None)
    if idx is None:
        return jsonify({'error': 'Utilisateur non trouve'}), 404

    if USE_SUPABASE_USERS:
        if not password and users[idx].get('is_admin'):
            return jsonify({'error': 'Le profil admin doit garder un mot de passe'}), 400
        updated = supabase_update_user_password(user_id, password)
        return jsonify(sanitize_user(updated))

    if password:
        digest, salt = hash_password(password)
        users[idx]['password_hash'] = digest
        users[idx]['password_salt'] = salt
    else:
        users[idx]['password_hash'] = None
        users[idx]['password_salt'] = None

    save_users(users)
    return jsonify(sanitize_user(users[idx]))

@app.route('/api/users/<int:user_id>/avatar', methods=['PUT'])
def set_user_avatar(user_id):
    """Met a jour la photo de profil via Cloudinary avec un public_id base sur l'id."""
    data = request.get_json() or {}
    avatar_image = str(data.get('avatar_image', '') or '')
    if not avatar_image:
        return jsonify({'error': 'Image obligatoire'}), 400

    users = load_users()
    idx = next((i for i, u in enumerate(users) if u.get('id') == user_id), None)
    if idx is None:
        return jsonify({'error': 'Utilisateur non trouve'}), 404

    try:
        avatar_url = cloudinary_upload_profile_image(user_id, avatar_image)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Erreur upload Cloudinary : {e}'}), 502

    if USE_SUPABASE_USERS:
        try:
            updated = supabase_update_user_avatar(user_id, avatar_url)
            return jsonify(sanitize_user(updated))
        except Exception as e:
            return jsonify({'error': f'Erreur sauvegarde avatar : {e}'}), 502

    users[idx]['avatar'] = avatar_url
    save_users(users)
    return jsonify(sanitize_user(users[idx]))

# â”€â”€â”€ Route principale â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

@app.route('/api/users/<int:user_id>/history', methods=['GET'])
def get_user_history(user_id):
    """Retourne l'historique de visionnage d'un utilisateur."""
    if not user_exists(user_id):
        return jsonify({'error': 'Utilisateur non trouvÃƒÂ©'}), 404
    if USE_SUPABASE_HISTORY:
        try:
            return jsonify(supabase_get_user_history(user_id))
        except Exception as e:
            return jsonify({'error': f'Erreur historique Supabase : {e}'}), 502
    history = [h for h in load_watch_history() if h.get('user_id') == user_id]
    history.sort(key=lambda x: x.get('updated_at', ''), reverse=True)
    return jsonify(history)

@app.route('/api/users/<int:user_id>/history/<int:video_id>', methods=['GET'])
def get_user_video_history(user_id, video_id):
    """Retourne l'avancement d'une vidÃƒÂ©o pour un utilisateur."""
    if not user_exists(user_id):
        return jsonify({'error': 'Utilisateur non trouvÃƒÂ©'}), 404
    if USE_SUPABASE_HISTORY:
        try:
            item = supabase_get_user_video_history(user_id, video_id)
        except Exception as e:
            return jsonify({'error': f'Erreur historique Supabase : {e}'}), 502
        if not item:
            return jsonify({'error': 'Historique non trouvÃƒÂ©'}), 404
        return jsonify(item)
    history = load_watch_history()
    item = next((h for h in history if h.get('user_id') == user_id and h.get('video_id') == video_id), None)
    if not item:
        return jsonify({'error': 'Historique non trouvÃƒÂ©'}), 404
    return jsonify(item)

# â"€â"€ MY LIST API â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
@app.route('/api/users/<int:user_id>/mylist', methods=['GET'])
def get_user_mylist(user_id):
    """Retourne la liste personnelle d'un utilisateur."""
    if not user_exists(user_id):
        return jsonify({'error': 'Utilisateur non trouvé'}), 404

    try:
        if USE_SUPABASE_MYLIST:
            rows = supabase_request(
                'GET',
                SUPABASE_MYLIST_TABLE,
                query=f'?select=video_id&user_id=eq.{user_id}&order=created_at.desc'
            ) or []
            video_ids = [r['video_id'] for r in rows]
            return jsonify(video_ids)
        else:
            # Fallback: use local JSON file
            mylist_file = os.path.join(BASE_DIR, 'mylist.json')
            if not os.path.exists(mylist_file):
                return jsonify([])
            with open(mylist_file, 'r', encoding='utf-8-sig') as f:
                mylist = json.load(f)
            user_videos = [item.get('video_id') for item in mylist if item.get('user_id') == user_id]
            return jsonify(user_videos)
    except Exception as e:
        return jsonify({'error': f'Erreur chargement mylist : {e}'}), 502

@app.route('/api/users/<int:user_id>/mylist/<int:video_id>', methods=['POST'])
def add_to_mylist(user_id, video_id):
    """Ajoute une vidéo à la liste personnelle d'un utilisateur."""
    if not user_exists(user_id):
        return jsonify({'error': 'Utilisateur non trouvé'}), 404
    if not video_exists(video_id):
        return jsonify({'error': 'Vidéo non trouvée'}), 404

    try:
        if USE_SUPABASE_MYLIST:
            # Check if already exists
            existing = supabase_request(
                'GET',
                SUPABASE_MYLIST_TABLE,
                query=f'?select=id&user_id=eq.{user_id}&video_id=eq.{video_id}'
            ) or []
            if existing:
                return jsonify({'message': 'Déjà dans la liste', 'video_id': video_id})

            payload = {
                'user_id': user_id,
                'video_id': video_id,
                'created_at': datetime.now(timezone.utc).isoformat()
            }
            supabase_request('POST', SUPABASE_MYLIST_TABLE, [payload])
            return jsonify({'message': 'Ajouté à la liste', 'video_id': video_id})
        else:
            # Fallback: use local JSON file
            mylist_file = os.path.join(BASE_DIR, 'mylist.json')
            if os.path.exists(mylist_file):
                with open(mylist_file, 'r', encoding='utf-8-sig') as f:
                    mylist = json.load(f)
            else:
                mylist = []

            # Check if already exists
            if any(item.get('user_id') == user_id and item.get('video_id') == video_id for item in mylist):
                return jsonify({'message': 'Déjà dans la liste', 'video_id': video_id})

            mylist.append({
                'user_id': user_id,
                'video_id': video_id,
                'created_at': datetime.now(timezone.utc).isoformat()
            })
            with open(mylist_file, 'w', encoding='utf-8') as f:
                json.dump(mylist, f, ensure_ascii=False, indent=2)
            return jsonify({'message': 'Ajouté à la liste', 'video_id': video_id})
    except Exception as e:
        return jsonify({'error': f'Erreur ajout mylist : {e}'}), 502

@app.route('/api/users/<int:user_id>/mylist/<int:video_id>', methods=['DELETE'])
def remove_from_mylist(user_id, video_id):
    """Retire une vidéo de la liste personnelle d'un utilisateur."""
    if not user_exists(user_id):
        return jsonify({'error': 'Utilisateur non trouvé'}), 404

    try:
        if USE_SUPABASE_MYLIST:
            supabase_request(
                'DELETE',
                SUPABASE_MYLIST_TABLE,
                query=f'?user_id=eq.{user_id}&video_id=eq.{video_id}'
            )
            return jsonify({'message': 'Retiré de la liste', 'video_id': video_id})
        else:
            # Fallback: use local JSON file
            mylist_file = os.path.join(BASE_DIR, 'mylist.json')
            if os.path.exists(mylist_file):
                with open(mylist_file, 'r', encoding='utf-8-sig') as f:
                    mylist = json.load(f)
                mylist = [item for item in mylist if not (item.get('user_id') == user_id and item.get('video_id') == video_id)]
                with open(mylist_file, 'w', encoding='utf-8') as f:
                    json.dump(mylist, f, ensure_ascii=False, indent=2)
            return jsonify({'message': 'Retiré de la liste', 'video_id': video_id})
    except Exception as e:
        return jsonify({'error': f'Erreur suppression mylist : {e}'}), 502

@app.route('/api/bugs', methods=['POST'])
def submit_bug_report():
    """Enregistre un signalement de bug dans Supabase."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'Données invalides'}), 400

    bug_type = str(data.get('type', '')).strip()
    description = str(data.get('description', '')).strip()
    if not bug_type or not description:
        return jsonify({'error': 'Type et description obligatoires'}), 400

    if not SUPABASE_URL or not SUPABASE_KEY:
        # Fallback: log to console/file if Supabase not configured
        print(f"[BUG REPORT] Type: {bug_type}")
        print(f"[BUG REPORT] Description: {description}")
        print(f"[BUG REPORT] Page: {data.get('page', 'N/A')}")
        print(f"[BUG REPORT] Browser: {data.get('browser', 'N/A')}")
        print(f"[BUG REPORT] User: {data.get('user_name', 'Anonymous')}")
        return jsonify({'message': 'Bug report logged (Supabase not configured)'}), 201

    payload = {
        'bug_type': bug_type,
        'description': description,
        'page': str(data.get('page', ''))[:200],
        'browser': str(data.get('browser', ''))[:100],
        'user_id': data.get('user_id'),
        'user_name': str(data.get('user_name', 'Anonymous'))[:80],
        'timestamp': str(data.get('timestamp', datetime.now(timezone.utc).isoformat()))
    }

    try:
        supabase_request('POST', SUPABASE_BUGS_TABLE, [payload])
        return jsonify({'message': 'Bug report saved'}), 201
    except Exception as e:
        return jsonify({'error': f'Erreur sauvegarde bug : {e}'}), 502

@app.route('/api/users/<int:user_id>/history', methods=['POST'])
def upsert_user_history(user_id):
    """CrÃƒÂ©e/met ÃƒÂ  jour l'historique de visionnage d'un utilisateur."""
    if not user_exists(user_id):
        return jsonify({'error': 'Utilisateur non trouvÃƒÂ©'}), 404

    data = request.get_json()
    if not data:
        return jsonify({'error': 'DonnÃƒÂ©es invalides'}), 400

    try:
        video_id = int(data.get('video_id', 0))
        position = max(0, int(data.get('position', 0)))
        duration = max(0, int(data.get('duration', 0)))
    except (TypeError, ValueError):
        return jsonify({'error': 'video_id, position ou duration invalide'}), 400

    if not video_id:
        return jsonify({'error': 'video_id est obligatoire'}), 400
    if not video_exists(video_id):
        return jsonify({'error': 'VidÃƒÂ©o non trouvÃƒÂ©e'}), 404

    completed = bool(data.get('completed', False))
    if duration > 0 and position >= max(duration - 5, 1):
        completed = True
        position = 0

    history = load_watch_history()
    idx = next(
        (i for i, h in enumerate(history)
         if h.get('user_id') == user_id and h.get('video_id') == video_id),
        None
    )
    now = datetime.now(timezone.utc).isoformat()

    if completed or position <= 0:
        if USE_SUPABASE_HISTORY:
            try:
                supabase_delete_user_history_item(user_id, video_id)
            except Exception as e:
                return jsonify({'error': f'Erreur historique Supabase : {e}'}), 502
            return jsonify({
                'user_id': user_id,
                'video_id': video_id,
                'position': 0,
                'duration': duration,
                'updated_at': now,
                'completed': True
            })
        history = [
            h for h in history
            if not (h.get('user_id') == user_id and h.get('video_id') == video_id)
        ]
        save_watch_history(history)
        return jsonify({
            'user_id': user_id,
            'video_id': video_id,
            'position': 0,
            'duration': duration,
            'updated_at': now,
            'completed': True
        })

    payload = {
        'user_id': user_id,
        'video_id': video_id,
        'position': position,
        'duration': duration,
        'updated_at': now,
        'completed': False
    }

    if USE_SUPABASE_HISTORY:
        try:
            saved, created = supabase_upsert_user_history(payload)
            return jsonify(saved), 201 if created else 200
        except Exception as e:
            return jsonify({'error': f'Erreur historique Supabase : {e}'}), 502

    if idx is None:
        history.append(payload)
    else:
        history[idx] = payload
    save_watch_history(history)
    return jsonify(payload), 201 if idx is None else 200

@app.route('/')
def index():
    return send_from_directory(BASE_DIR, 'index.html')

@app.route('/media/<path:filename>')
def media_files(filename):
    ensure_media_dir()
    return send_from_directory(MEDIA_DIR, filename)

@app.route('/<path:filename>')
def static_files(filename):
    return send_from_directory(BASE_DIR, filename)

# â”€â”€â”€ Lancement â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

if __name__ == '__main__':
    print("Netflix Clone demarre !")
    print("Fichier de configuration : videos.json")
    print(f"Ouvrez : http://localhost:{PUBLIC_PORT}")
    print(f"Reseau local : http://{get_local_ip()}:{PUBLIC_PORT}")
    print(f"API publique : http://{PUBLIC_IP}:{PUBLIC_PORT}/api/videos")
    print("\nPour ajouter une video via API :")
    print('  POST /api/videos  {"title":"...", "description":"...", ...}')
    start_html_sync_thread()
    app.run(host='0.0.0.0', debug=False, port=PUBLIC_PORT)
