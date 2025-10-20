import os
import requests
from dotenv import load_dotenv
from supabase import create_client
import time
from datetime import datetime


load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_ANON_KEY")  
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")


def get_spotify_token():

    url = "https://accounts.spotify.com/api/token"
    data = {"grant_type": "client_credentials"}
    auth = (SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET)
    res = requests.post(url, data=data, auth=auth)
    res.raise_for_status()
    return res.json()["access_token"]


def get_spotify_artist(artist_name, token):

    url = f"https://api.spotify.com/v1/search?q={artist_name}&type=artist&limit=1"
    headers = {"Authorization": f"Bearer {token}"}
    res = requests.get(url, headers=headers)
    res.raise_for_status()
    items = res.json().get("artists", {}).get("items", [])
    if not items:
        print(f"No Spotify artist found for '{artist_name}'")
        return None
    artist = items[0]
    return {
        "spotify_id": artist["id"],
        "name": artist["name"],
    }


def get_spotify_albums(artist_spotify_id, token):
    """Fetch all albums (including new ones) by artist Spotify ID"""
    headers = {"Authorization": f"Bearer {token}"}
    albums = []
    url = (
        f"https://api.spotify.com/v1/artists/{artist_spotify_id}/albums"
        f"?include_groups=album"
        f"&market=US&limit=50"
    )

    while url:
        res = requests.get(url, headers=headers)
        res.raise_for_status()
        data = res.json()
        albums.extend(data.get("items", []))
        url = data.get("next")  # follow pagination links

    # Deduplicate by name (Spotify returns duplicates for deluxe editions)
    unique_albums = {}
    for a in albums:
        name = a["name"].lower()
        if name not in unique_albums:
            unique_albums[name] = {
                "spotify_id": a["id"],
                "title": a["name"],
                "release_date": a["release_date"],
                "cover_url": a["images"][0]["url"] if a["images"] else None,
                "type": a["album_type"],
            }

    # Sort albums by release date (newest first)
    sorted_albums = dict(
        sorted(
            unique_albums.items(),
            key=lambda item: item[1]["release_date"],
            reverse=True
        )
    )

    print(f"📀 Retrieved {len(sorted_albums)} unique albums from Spotify (including new ones)")
    return sorted_albums

def get_musicbrainz_artist_mbid(artist_name):
    """Get MusicBrainz Artist MBID, preferring exact name match."""
    url = f"https://musicbrainz.org/ws/2/artist/?query=artist:{artist_name}&fmt=json&limit=10"
    res = requests.get(url, headers={"User-Agent": "musicboxd/1.0"})
    res.raise_for_status()
    artists = res.json().get("artists", [])
    if not artists:
        print(f"❌ No MusicBrainz artist found for '{artist_name}'")
        return None

    # Try to find an exact name match
    for artist in artists:
        if artist["name"].lower() == artist_name.lower():
            print(f"🎵 Exact MusicBrainz match found: {artist['name']} ({artist['id']})")
            return artist["id"]

    # If no exact match, return first result
    print(f"⚠️ No exact match found. Using top MusicBrainz result: {artists[0]['name']} ({artists[0]['id']})")
    return artists[0]["id"]


def get_musicbrainz_albums(artist_name):
    """Fetch all releases for artist from MusicBrainz (using MBID)."""
    mbid = get_musicbrainz_artist_mbid(artist_name)
    if not mbid:
        return []

    print(f"🎵 Using MusicBrainz artist MBID: {mbid}")

    all_releases = []
    offset = 0

    # Paginate through MusicBrainz results (max 100 per page)
    while True:
        url = f"https://musicbrainz.org/ws/2/release?artist={mbid}&fmt=json&limit=100&offset={offset}"
        res = requests.get(url, headers={"User-Agent": "musicboxd/1.0"})
        res.raise_for_status()
        data = res.json()
        releases = data.get("releases", [])
        if not releases:
            break
        all_releases.extend(releases)
        offset += 100
        if len(releases) < 100:
            break  # no more pages

        time.sleep(1)  # avoid MusicBrainz rate limit (1 req/sec)

    print(f"🎶 Found {len(all_releases)} total releases on MusicBrainz for '{artist_name}'")

    results = []
    for r in all_releases:
        results.append({
            "mbid": r.get("id"),
            "title": r.get("title", "").strip()
        })
    return results




def get_or_create_artist(artist_name, spotify_artist):
    res = supabase.table("artists").select("id").eq("name", artist_name).execute()
    if res.data:
        artist_id = res.data[0]["id"]
        print(f"Artist '{artist_name}' found in database (id: {artist_id})")
        return artist_id

    print(f"Inserting new artist: {artist_name}")
    insert_data = {
        "name": artist_name,
        "spotify_id": spotify_artist["spotify_id"]
    }
    insert_res = supabase.table("artists").insert(insert_data).execute()
    return insert_res.data[0]["id"]


def insert_album(album):

    existing = supabase.table("albums").select("id").eq("spotify_id", album["spotify_id"]).execute()
    if existing.data:
        print(f"Skipped: {album['title']} (already exists)")
        return
    supabase.table("albums").insert(album).execute()
    print(f"Added album: {album['title']}")



def add_artist_and_albums(artist_name):
    print(f"\nStarting ingestion for artist: {artist_name}")
    token = get_spotify_token()


    spotify_artist = get_spotify_artist(artist_name, token)
    if not spotify_artist:
        return


    artist_id = get_or_create_artist(spotify_artist["name"], spotify_artist)

    spotify_albums = get_spotify_albums(spotify_artist["spotify_id"], token)
    mb_albums = get_musicbrainz_albums(artist_name)

    print(f"MusicBrainz found {len(mb_albums)} releases.")
    print(f"Spotify found {len(spotify_albums)} albums.")

    count = 0
    for mb in mb_albums:
        name = mb["title"].lower()
        if name in spotify_albums:
            s_album = spotify_albums[name]
            release_date = s_album["release_date"]
            try:
                year = int(release_date[:4]) if release_date else None
            except ValueError:
                year = None

            record = {
                "title": s_album["title"],
                "artist_id": artist_id,
                "release_date": release_date,
                "year": year,
                "mbid": mb["mbid"],
                "cover_url": s_album["cover_url"],
                "type": s_album["type"],
                "spotify_id": s_album["spotify_id"],
            }

            insert_album(record)
            count += 1

        time.sleep(0.1) 

    print(f"\nDone. Added {count} verified albums for '{artist_name}' to Supabase.")


if __name__ == "__main__":
    artist = input("Enter artist name: ").strip()
    add_artist_and_albums(artist)
