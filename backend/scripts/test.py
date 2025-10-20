import requests
import os 
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")
CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")

def get_token():
    url = "https://accounts.spotify.com/api/token"
    data = {"grant_type": "client_credentials"}
    auth = (CLIENT_ID, CLIENT_SECRET)
    res = requests.post(url, data=data, auth=auth)
    res.raise_for_status()
    token = res.json()["access_token"]
    return token

def search_artist(artist_name, token):
    url = f"https://api.spotify.com/v1/search?q={artist_name}&type=artist&limit=2"
    headers = {"Authorization": f"Bearer {token}"}
    res = requests.get(url, headers=headers)
    res.raise_for_status()
    return res.json()

if __name__ == "__main__":
    print("🎧 Testing Spotify API connection...")
    token = get_token()
    print("✅ Access token received!")

    artist_name = input("Enter artist name: ").strip()
    data = search_artist(artist_name, token)

    if data["artists"]["items"]:
        artist = data["artists"]["items"][0]
        print(f"\n✅ Artist found: {artist['name']}")
        print(f"Spotify ID: {artist['id']}")
        print(f"Followers: {artist['followers']['total']}")
        print(f"Genres: {artist['genres']}")
        print(f"Profile Image: {artist['images'][0]['url'] if artist['images'] else 'None'}")
    else:
        print("❌ No artist found.")