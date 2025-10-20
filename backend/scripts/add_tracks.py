import os
import requests
from dotenv import load_dotenv
from supabase import create_client
import time

# ===============================
# Environment + Client Setup
# ===============================
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_ANON_KEY")
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")


# ===============================
# Spotify Helpers
# ===============================
def get_spotify_token():
    """Get Spotify API access token"""
    url = "https://accounts.spotify.com/api/token"
    data = {"grant_type": "client_credentials"}
    auth = (SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET)
    res = requests.post(url, data=data, auth=auth)
    res.raise_for_status()
    return res.json()["access_token"]


def get_album_tracks(spotify_album_id, token):
    """Fetch all tracks for a given Spotify album ID"""
    headers = {"Authorization": f"Bearer {token}"}
    url = f"https://api.spotify.com/v1/albums/{spotify_album_id}/tracks?limit=50"
    res = requests.get(url, headers=headers)
    res.raise_for_status()
    data = res.json()
    tracks = data.get("items", [])
    results = []

    for t in tracks:
        results.append({
            "track_number": t["track_number"],
            "title": t["name"],
            "duration_ms": t["duration_ms"]
        })
    return results


# ===============================
# Supabase Helpers
# ===============================
def get_albums_from_db():
    """Fetch all albums with Spotify IDs"""
    res = supabase.table("albums").select("id, title, spotify_id").not_.is_("spotify_id", None).execute()
    return res.data


def insert_track(album_id, track_data):
    """Insert track if not already in database"""
    existing = (
        supabase.table("tracks")
        .select("id")
        .eq("album_id", album_id)
        .eq("title", track_data["title"])
        .execute()
    )
    if existing.data:
        print(f"  ⚠️ Skipped '{track_data['title']}' (already exists)")
        return

    record = {
        "album_id": album_id,
        "track_number": track_data["track_number"],
        "title": track_data["title"],
        "duration_ms": track_data["duration_ms"],
    }
    supabase.table("tracks").insert(record).execute()
    print(f"  ✅ Added track: {track_data['title']}")


# ===============================
# Main Logic
# ===============================
def add_tracks_for_all_albums():
    print("\n🎧 Starting track ingestion for all albums...")
    token = get_spotify_token()
    albums = get_albums_from_db()

    print(f"Found {len(albums)} albums in database.")
    for i, album in enumerate(albums, start=1):
        print(f"\n[{i}/{len(albums)}] 🎵 Processing album: {album['title']}")
        spotify_id = album["spotify_id"]
        album_id = album["id"]

        try:
            tracks = get_album_tracks(spotify_id, token)
            print(f"  → Found {len(tracks)} tracks.")
            for t in tracks:
                insert_track(album_id, t)
            time.sleep(0.2)  # avoid rate limits
        except requests.exceptions.HTTPError as e:
            print(f"  ❌ Failed to fetch tracks for '{album['title']}': {e}")
            continue

    print("\n✅ Done! All album tracks inserted into the database.")


# ===============================
# Entry Point
# ===============================
if __name__ == "__main__":
    add_tracks_for_all_albums()
