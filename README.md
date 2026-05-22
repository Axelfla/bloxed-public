# Bloxed — Video Streaming Platform with Flask API

## Overview

Bloxed is a Netflix-inspired streaming platform developed with **Flask**, **HTML/CSS/JavaScript**, and a REST API architecture.

The project allows you to:

- manage local and remote videos,
- create user profiles,
- save viewing history,
- manage a personal list (My List),
- use full administration,
- integrate Supabase for data persistence,

- perform YouTube searches,
- manage a chat/messaging system,

- activate a maintenance mode.

---

# Project Structure

```bash
bloxed-main/
│
├── server.py # Flask Backend + REST API
├── index.html # Main Netflix-like Interface
├── admin.html # Administration Interface
├── videos.json # Local Video Database
├── users.json # User Profiles
├── watch_history.json # Watch History
├── site_config.json # Global Site Configuration
├── requirements.txt # Python Dependencies
├── media/ # Local .mp4 Videos
├── siflic/ # Alternative/Synchronized Frontend Version
└── README.md
```

---

# Technologies Used

## Backend

- Python 3
- Flask
- REST API
- JSON Storage
- Supabase API
- Cloudinary API

## Frontend

- HTML5
- CSS3
- Vanilla JavaScript

## External Services

- YouTube Data API
- Supabase
- Cloudinary

---

# Installation

## 1. Clone the project

```bash
git clone <repo>
cd bloxed-main
```

## 2. Install the dependencies

```bash
pip install -r requirements.txt
```

or:

```bash
pip install flask
```

## 3. Start the server

```bash
python server.py
```

The server starts by default on:

```bash
http://localhost:5000
```

---

# Local Network Access

The server is listening on:

```bash
0.0.0.0
```

Therefore, you can access the site from another device on the network:

```bash
http://YOUR_PC_IP:5000
```

---

# Video Management

## Adding a video via API

```bash
curl -X POST http://localhost:5000/api/videos \
-H "Content-Type: application/json" \
-d '{

"title": "My Movie",

"description": "Movie Description",

"genre": "Action",

"year": 2026,

"rating": "PG-13",

"duration": "2h 10min", 

"thumbnail": "https://example.com/thumb.jpg", 
"video_url": "https://example.com/video.mp4", 
"featured": false, 
"tags": ["Action", "Adventure"] 
}'
```

---

# Format of a video

```json
{ 
"id": 1, 
"title": "Title", 
"description": "Description", 
"genre": "Action", 
"year": 2026, 
"rating": "PG-13", 
"duration": "1h 40min", 
"thumbnail": "https://...", 
"video_url": "https://...", 
"featured": false, 
"private": false, 
"owner_id": null, 
"tags": ["Action", "SF"]
}
```

---

# Environment variables

## Supabase

```env
SUPABASE_URL=
SUPABASE_KEY=
SUPABASE_TABLE=
SUPABASE_VIDEOS_TABLE=
SUPABASE_MESSAGES_TABLE=
SUPABASE_CHAT_TABLE=
SUPABASE_MYLIST_TABLE=
SUPABASE_HISTORY_TABLE=
```

## Cloudinary

```env
CLOUDINARY_CLOUD_NAME=
CLOUDINARY_API_KEY=
CLOUDINARY_API_SECRET=
```

## YouTube

```env
YOUTUBE_API_KEY=
```

---

# Complete REST API

## Videos

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/videos` | List all videos |

| GET | `/api/videos?genre=Action` | Filter by genre |

| GET | `/api/videos/<id>` | Retrieve a video |

| POST | `/api/videos` | Add a video |

| PUT | `/api/videos/<id>` | Edit a video |

| DELETE | `/api/videos/<id>` | Delete a video |

| GET | `/api/genres` | List of genres |

---

## Users

| Method | Endpoint | Description |

|---|---|---|

| GET | `/api/users` | List of users |

| POST | `/api/users` | Create a user |

| DELETE | `/api/users/<id>` | Delete user |

| POST | `/api/users/<id>/verify-password` | Verify password |

| PUT | `/api/users/<id>/password` | Change password |

| PUT | `/api/users/<id>/avatar` | Change avatar |

---

## History

| Method | Endpoint | Description |

|---|---|---|

| GET | `/api/users/<id>/history` | User history |

| GET | `/api/users/<id>/history/<video_id>` | Video history |

| POST | `/api/users/<id>/history` | Save progress |

---

## My List

| Method | Endpoint | Description |

|---|---|---|

| GET | `/api/users/<id>/mylist` | Personal list |

| POST | `/api/users/<id>/mylist/<video_id>` | Adds a video |

| DELETE | `/api/users/<id>/mylist/<video_id>` | Removes a video |

---

## Private Videos

| Method | Endpoint | Description |

|---|---|---|

| GET | `/api/users/<id>/prive` | User private videos |

| GET | `/api/<id>/prive` | Private video aliases |

---

## Administration

| Method | Endpoint | Description |

|---|---|---|

| POST | `/api/admin/login` | Admin login |

| GET | `/api/admin/users` | User list |

| PUT | `/api/admin/users/<id>/password` | Password reset |

| PUT | `/api/admin/users/<id>/blocked` | Block/Unblock |

| PUT | `/api/admin/maintenance` | Enable maintenance |

---

## Messages & Chat

| Method | Endpoint | Description |

|---|---|---|
| GET | `/api/messages` | Public messages |

| GET | `/api/chat` | Chat messages |

| POST | `/api/chat` | Send message |

| GET | `/api/admin/messages` | Admin messages |

| POST | `/api/admin/messages` | Add admin message |

| DELETE | `/api/admin/messages/<id>` | Delete message |

---

## Bugs

| Method | Endpoint | Description |

|---|---|---|
| POST | `/api/bugs` | Bug Report |

---

## Local Media

| Method | Endpoint | Description |

|---|---|---|
| GET | `/api/local-media` | List of Local Videos |

| POST | `/api/videos/import-local` | Import Local Video |

| GET | `/media/<filename>` | Stream Local Video |

---

## YouTube API

| Method | Endpoint | Description |

|---|---|---|
| GET | `/api/youtube/search` | YouTube Search |

| GET | `/api/youtube/captions/<video_id>` | YouTube Subtitles |

---

# Built-in Security

The backend includes:

- hashed password management,
- blocked user management,
- admin protection,
- CORS control,
- maintenance mode,
- media validation,
- video extension filtering.

---

# Supabase Integration

The project can run:

- either with local JSON files,

- or with Supabase as a remote database.

When the Supabase variables are defined, the backend automatically switches to the cloud database.

---

# Cloudinary Integration

Cloudinary is used to:

- store user avatars,
- manage profile pictures,
- host media.

---

# Main Features

## Frontend

- Netflix-style interface
- Hero banner
- Dynamic categories
- Video playback
- Profile management
- History
- My List
- Responsive design

## Backend

- Full REST API
- CRUD video processing
- CRUD user processing
- History management
- Simplified real-time chat
- HTML synchronization
- Supabase support

---

# Example API request

## Retrieve all videos

```bash
curl http://localhost:5000/api/videos
```

## Add a user

```bash
curl -X POST http://localhost:5000/api/users \
-H "Content-Type: application/json" \
-d '{

"name": "Alex",

"password": "1234"
}'
```

---

# Development

## Launch in debug mode

```bash
FLASK_ENV=development python server.py
```

---
