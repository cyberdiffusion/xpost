import os
import uuid
import json
import datetime
import threading
import time
import subprocess
import re
from flask import Flask, request, render_template, jsonify, send_from_directory, redirect, Response, url_for
from flask_cors import CORS
import yt_dlp
import streamlink
from datetime import timedelta, datetime
from urllib.parse import urlparse, unquote
import urllib.request
import shutil
import string
import random
from threading import Thread
import mimetypes
from werkzeug.utils import safe_join
import hashlib

app = Flask(__name__)
CORS(app)

# Configuration
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "videos")
ALLOWED_EXTENSIONS = {"mp4", "avi", "mov", "mkv", "webm", "m3u8", "m3u", "mpd", "flv", "f4v", "ts", "jpg", "jpeg", "png", "gif", "webp"}
MAX_STORAGE_TIME = 24  # hours

# Create videos directory if it doesn't exist
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# Create static directory and subdirectories if they don't exist
static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
css_dir = os.path.join(static_dir, "css")
js_dir = os.path.join(static_dir, "js")

if not os.path.exists(static_dir):
    os.makedirs(static_dir)
if not os.path.exists(css_dir):
    os.makedirs(css_dir)
if not os.path.exists(js_dir):
    os.makedirs(js_dir)

# Database simulation (in a real app, you would use a proper database)
database_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database.json")
if not os.path.exists(database_file):
    with open(database_file, "w") as f:
        json.dump([], f)

def get_database():
    try:
        with open(database_file, "r") as f:
            content = f.read().strip()
            if not content:
                return []
            return json.loads(content)
    except (json.JSONDecodeError, FileNotFoundError) as e:
        print(f"Database error: {e}. Initializing empty database.")
        # Backup corrupted database if it exists
        if os.path.exists(database_file):
            backup_file = database_file + ".backup"
            try:
                shutil.copy2(database_file, backup_file)
                print(f"Corrupted database backed up to {backup_file}")
            except:
                pass
        # Initialize with empty database
        save_database([])
        return []

def save_database(data):
    temp_file = None
    try:
        # Write to temporary file first
        temp_file = database_file + ".tmp"
        with open(temp_file, "w") as f:
            json.dump(data, f, indent=2)
        # Move temp file to actual database file (atomic operation)
        shutil.move(temp_file, database_file)
    except Exception as e:
        print(f"Error saving database: {e}")
        # Clean up temp file if it exists
        if temp_file and os.path.exists(temp_file):
            try:
                os.remove(temp_file)
            except:
                pass

def clean_filename(name):
    """Convert to a safe and clean filename."""
    # Remove invalid characters and replace spaces with underscores
    valid_chars = "-_.() %s%s" % (string.ascii_letters, string.digits)
    clean_name = ''.join(c for c in name if c in valid_chars)
    clean_name = clean_name.replace(' ', '_')
    
    # Make sure it's not too long
    if len(clean_name) > 100:
        clean_name = clean_name[:90] + clean_name[-10:]
        
    return clean_name

def generate_slug(title, url):
    """Generate a unique URL-friendly slug for the video."""
    # Clean the title for slug generation
    if title:
        # Remove special characters and convert to lowercase
        slug_base = re.sub(r'[^a-zA-Z0-9\s-]', '', title.lower())
        slug_base = re.sub(r'\s+', '-', slug_base.strip())
        slug_base = re.sub(r'-+', '-', slug_base)
        slug_base = slug_base.strip('-')
    else:
        # Use domain name if no title
        parsed_url = urlparse(url)
        slug_base = parsed_url.netloc.replace('.', '-')
    
    # Ensure slug is not too long
    if len(slug_base) > 50:
        slug_base = slug_base[:50]
    
    # Add random suffix to ensure uniqueness
    random_suffix = ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))
    slug = f"{slug_base}-{random_suffix}" if slug_base else random_suffix
    
    # Final cleanup
    slug = re.sub(r'^-+|-+$', '', slug)
    if not slug:
        slug = random_suffix
        
    return slug

def get_unique_filename(original_name):
    """Make sure filename is unique by adding random string if needed."""
    base, ext = os.path.splitext(original_name)
    filename = clean_filename(original_name)
    
    # Check if file exists, if so, add a random string
    if os.path.exists(os.path.join(UPLOAD_FOLDER, filename)):
        random_str = ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))
        filename = f"{clean_filename(base)}_{random_str}{ext}"
    
    return filename

def clean_old_videos():
    """Remove videos older than MAX_STORAGE_TIME"""
    while True:
        try:
            print("Cleaning old videos...")
            database = get_database()
            current_time = datetime.now()
            videos_to_keep = []

            for video in database:
                try:
                    upload_time = datetime.fromisoformat(video["timestamp"])
                    time_diff = current_time - upload_time
                    
                    if time_diff.total_seconds() < MAX_STORAGE_TIME * 3600:
                        videos_to_keep.append(video)
                    else:
                        video_path = os.path.join(UPLOAD_FOLDER, video["filename"])
                        if os.path.exists(video_path):
                            os.remove(video_path)
                            print(f"Deleted video: {video['filename']}")
                except (ValueError, KeyError) as e:
                    print(f"Error processing video entry: {e}")
                    # Keep video if there's an error parsing timestamp
                    videos_to_keep.append(video)

            save_database(videos_to_keep)
            print(f"Cleaned old videos. {len(database) - len(videos_to_keep)} videos removed.")
        except Exception as e:
            print(f"Error in cleanup thread: {e}")
        
        # Sleep for 1 hour before checking again
        time.sleep(3600)

# Start the cleaner in a background thread
cleaner_thread = Thread(target=clean_old_videos, daemon=True)
cleaner_thread.start()

def download_with_yt_dlp(url, output_path, slug=None):
    """Download video using yt-dlp with enhanced M3U8 and streaming support."""
    filename = None
    
    # Create unique filename template using slug if provided
    if slug:
        outtmpl = os.path.join(output_path, f'{slug}.%(ext)s')
    else:
        outtmpl = os.path.join(output_path, '%(title)s.%(ext)s')
    
    # Enhanced yt-dlp options for better format handling
    ydl_opts = {
        'format': 'best[ext=mp4]/best[height<=720]/best',  # Prefer MP4, limit quality for faster processing
        'outtmpl': outtmpl,
        'nocheckcertificate': True,
        'ignoreerrors': False,
        'extractflat': False,
        'writesubtitles': False,
        'writeautomaticsub': False,
        'writedescription': False,
        'writeinfojson': False,
        'writethumbnail': False,
        'no_warnings': False,
        'cookiefile': None,
        'quiet': False,
        'verbose': False,
        # Enhanced options for M3U8 and streaming
        'hls_prefer_native': True,
        'hls_use_mpegts': True,
        'external_downloader_args': {
            'ffmpeg': ['-c', 'copy', '-bsf:a', 'aac_adtstoasc']
        },
        # Retry options
        'retries': 3,
        'fragment_retries': 3,
        'skip_unavailable_fragments': True,
        # Geo-bypass options
        'geo_bypass': True,
        'geo_bypass_country': 'US',
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            # First extract info to get the title and check availability
            info = ydl.extract_info(url, download=False)
            if 'entries' in info:  # Playlist
                info = info['entries'][0] if info['entries'] else None
                if not info:
                    return None
            
            # Check if it's a live stream
            if info.get('is_live'):
                print(f"Skipping live stream: {url}")
                return None
            
            # Now download the video
            ydl.download([url])
            
            # Get the downloaded filename
            filename = ydl.prepare_filename(info)
            
            # Handle cases where the extension might have changed
            if not os.path.exists(filename):
                # Try to find the actual downloaded file
                base_name = os.path.splitext(filename)[0]
                for ext in ['.mp4', '.mkv', '.webm', '.m4a', '.mp3']:
                    test_file = base_name + ext
                    if os.path.exists(test_file):
                        filename = test_file
                        break
            
            return filename if os.path.exists(filename) else None
            
    except yt_dlp.DownloadError as e:
        print(f"yt-dlp download error: {e}")
        return None
    except Exception as e:
        print(f"yt-dlp general error: {e}")
        return None

def download_with_streamlink(url, output_path):
    """Download stream using streamlink."""
    try:
        streams = streamlink.streams(url)
        if not streams:
            return None
        
        # Get the best quality
        stream_url = streams["best"].url
        
        # Extract filename from URL or create one
        parsed_url = urlparse(url)
        path = unquote(parsed_url.path)
        original_filename = os.path.basename(path) or f"stream_{int(time.time())}.mp4"
        filename = get_unique_filename(original_filename)
        output_file = os.path.join(output_path, filename)
        
        # Download the stream
        subprocess.run(
            ["streamlink", url, "best", "-o", output_file],
            check=True
        )
        
        return filename
    except Exception as e:
        print(f"Streamlink error: {e}")
        return None

def direct_download(url, output_path, slug=None):
    """Direct download for simple file links."""
    try:
        # Get filename from URL
        parsed_url = urlparse(url)
        path = unquote(parsed_url.path)
        original_filename = os.path.basename(path)
        
        # Use slug-based filename if provided
        if slug:
            ext = os.path.splitext(original_filename)[1]
            filename = f"{slug}{ext}"
        else:
            filename = get_unique_filename(original_filename)
        
        output_file = os.path.join(output_path, filename)
        
        # Download the file
        urllib.request.urlretrieve(url, output_file)
        
        return filename
    except Exception as e:
        print(f"Direct download error: {e}")
        return None

def get_file_chunk(file_path, start, end):
    """Get a chunk of a file as a generator."""
    chunk_size = 8192  # 8KB chunks
    with open(file_path, 'rb') as f:
        f.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            read_size = min(chunk_size, remaining)
            data = f.read(read_size)
            if not data:
                break
            remaining -= len(data)
            yield data

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/download", methods=["POST"])
def download_video():
    if "url" not in request.form:
        return jsonify({"error": "No URL provided"}), 400
    
    video_url = request.form["url"]
    
    try:
        # Determine the filename from the URL
        parsed_url = urlparse(video_url)
        path = unquote(parsed_url.path)
        original_filename = os.path.basename(path)
        
        # Generate unique slug early to use in filename
        video_title = None
        try:
            # Try to extract title first for better slug generation
            with yt_dlp.YoutubeDL({'quiet': True}) as ydl:
                info = ydl.extract_info(video_url, download=False)
                if 'entries' in info:
                    info = info['entries'][0]
                video_title = info.get('title', '')
        except:
            video_title = None
        
        # Generate unique slug before download
        slug = generate_slug(video_title, video_url)
        
        # Enhanced download strategy: yt-dlp first for maximum compatibility
        # Priority: yt-dlp first (supports 1000+ sites), then streamlink, then direct
        
        if video_url.lower().endswith(tuple(f".{ext}" for ext in ALLOWED_EXTENSIONS)) and "m3u8" not in video_url.lower():
            # Direct file URL (but not M3U8) - now uses slug
            filename = direct_download(video_url, UPLOAD_FOLDER, slug)
            download_method = "direct"
            if not filename:
                # Try yt-dlp as fallback even for direct URLs
                filename = download_with_yt_dlp(video_url, UPLOAD_FOLDER, slug)
                download_method = "yt-dlp-fallback"
        else:
            # Try yt-dlp first for all other URLs (including M3U8, streaming, and platform URLs)
            try:
                filename = download_with_yt_dlp(video_url, UPLOAD_FOLDER, slug)
                download_method = "yt-dlp"
            except Exception as e:
                print(f"yt-dlp error: {e}")
                filename = None
            
            # If yt-dlp fails, try streamlink for streaming URLs
            if not filename and ("m3u8" in video_url.lower() or "stream" in video_url.lower()):
                filename = download_with_streamlink(video_url, UPLOAD_FOLDER)
                download_method = "streamlink"
            
            # Final fallback to direct download with slug
            if not filename:
                filename = direct_download(video_url, UPLOAD_FOLDER, slug)
                download_method = "direct-fallback"
        
        if not filename:
            return jsonify({"error": "Failed to download the video using any method"}), 500
        
        # Get final filename (just the basename without path)
        final_filename = os.path.basename(filename)
        filepath = os.path.join(UPLOAD_FOLDER, final_filename)
        
        if not os.path.exists(filepath):
            return jsonify({"error": "Downloaded file not found"}), 500
            
        # Save video info to database
        video_info = {
            "id": os.path.splitext(final_filename)[0],  # Use filename (without extension) as ID
            "slug": slug,
            "original_url": video_url,
            "original_filename": original_filename if original_filename else final_filename,
            "filename": final_filename,
            "title": video_title,
            "timestamp": datetime.now().isoformat(),
            "filesize": os.path.getsize(filepath),
            "download_method": download_method
        }
        
        database = get_database()
        database.append(video_info)
        save_database(database)
        
        # Generate direct file link
        direct_link = request.host_url + final_filename
        
        return jsonify({
            "success": True,
            "filename": final_filename,
            "slug": slug,
            "link": direct_link,
            "expiration": (datetime.now() + timedelta(hours=MAX_STORAGE_TIME)).isoformat()
        })
        
    except Exception as e:
        print(f"Error downloading video: {str(e)}")
        return jsonify({"error": str(e)}), 500

@app.route("/<filename>")
def serve_video(filename):
    """Serve video directly by filename."""
    if not os.path.exists(os.path.join(UPLOAD_FOLDER, filename)):
        return "File not found", 404
        
    # Get file full path
    file_path = safe_join(UPLOAD_FOLDER, filename)
    
    # Get file size
    file_size = os.path.getsize(file_path)
    
    # Define common video and image MIME types
    media_mimes = {
        'mp4': 'video/mp4',
        'webm': 'video/webm',
        'mkv': 'video/x-matroska',
        'avi': 'video/x-msvideo',
        'mov': 'video/quicktime',
        'm3u8': 'application/x-mpegURL',
        'm3u': 'application/vnd.apple.mpegurl',
        'ts': 'video/mp2t',
        'flv': 'video/x-flv',
        'f4v': 'video/x-f4v',
        'jpg': 'image/jpeg',
        'jpeg': 'image/jpeg',
        'png': 'image/png',
        'gif': 'image/gif',
        'webp': 'image/webp'
    }
    
    # Get file extension and determine MIME type
    ext = os.path.splitext(filename)[1].lstrip('.').lower()
    mime_type = media_mimes.get(ext, 'application/octet-stream')
    
    # Handle range requests for video streaming
    range_header = request.headers.get('Range', None)
    
    # If it's a streaming request
    if range_header:
        byte_ranges = re.findall(r'(\d+)-(\d*)', range_header)
        if not byte_ranges:
            return "Invalid range header", 400
            
        # Get the range start and end
        start, end = byte_ranges[0]
        start = int(start)
        end = int(end) if end else file_size - 1
        
        # Calculate content length
        content_length = end - start + 1
        
        # Create response
        response = Response(
            get_file_chunk(file_path, start, end),
            206,
            mimetype=mime_type,
            direct_passthrough=True
        )
        
        # Add required headers for streaming
        response.headers.add('Content-Range', f'bytes {start}-{end}/{file_size}')
        response.headers.add('Accept-Ranges', 'bytes')
        response.headers.add('Content-Length', str(content_length))
        response.headers.add('Cache-Control', 'no-cache')
        
        return response
    
    # For non-range requests, serve whole file
    response = send_from_directory(
        UPLOAD_FOLDER, 
        filename, 
        mimetype=mime_type, 
        as_attachment=False
    )
    
    # Add headers to ensure proper video streaming
    response.headers.add('Accept-Ranges', 'bytes')
    response.headers.add('Cache-Control', 'no-cache, no-store, must-revalidate')
    response.headers.add('Pragma', 'no-cache')
    response.headers.add('Expires', '0')
    
    return response

@app.route("/file/<filename>")
def play_video(filename):
    """Serve a video player page or redirect to direct file for images."""
    if not os.path.exists(os.path.join(UPLOAD_FOLDER, filename)):
        return render_template("error.html", message="Video not found or has expired."), 404
    
    # Get video metadata from database
    database = get_database()
    video = next((v for v in database if v["filename"] == filename), None)
    
    if not video:
        return render_template("error.html", message="Video not found or has expired."), 404
    
    # Check if file is an image - if so, redirect to direct file
    ext = os.path.splitext(filename)[1].lstrip('.').lower()
    image_extensions = ['jpg', 'jpeg', 'png', 'gif', 'webp']
    
    if ext in image_extensions:
        # For images, redirect to direct file download/view
        return redirect(f"/{filename}")
    
    # Calculate time remaining until expiration using database timestamp
    now = datetime.now()
    upload_time = datetime.fromisoformat(video["timestamp"])
    expiration_time = upload_time + timedelta(hours=MAX_STORAGE_TIME)
    
    # Format time difference
    time_diff = expiration_time - now
    if time_diff.total_seconds() <= 0:
        # Clean up expired files asynchronously
        Thread(target=clean_old_videos).start()
        return render_template("error.html", message="Video has expired."), 404
    
    total_hours = int(time_diff.total_seconds() // 3600)
    remaining_minutes = int((time_diff.total_seconds() % 3600) // 60)
    remaining_time = f"{total_hours} hours {remaining_minutes} minutes"
    
    # Determine the file direct URL
    file_url = url_for('serve_video', filename=filename, _external=True)
    
    return render_template(
        "player.html", 
        filename=filename, 
        ext=ext,
        expiration=expiration_time.isoformat(),
        remaining_time=remaining_time,
        file_url=file_url
    )
    
    # Get file extension
    ext = os.path.splitext(filename)[1].lstrip('.').lower()
    
    # Determine the file direct URL
    file_url = url_for('serve_video', filename=filename, _external=True)
    
    return render_template(
        "player.html", 
        filename=filename, 
        ext=ext,
        expiration=expiration_time.isoformat(),
        remaining_time=remaining_time,
        file_url=file_url
    )

@app.route("/video/<video_id>")
def view_video(video_id):
    """Legacy route - redirect to direct file."""
    database = get_database()
    video = next((v for v in database if v["id"] == video_id), None)
    
    if not video:
        return render_template("error.html", message="Video not found or has expired"), 404
    
    # Redirect to the direct file URL
    return redirect(f"/{video['filename']}")

@app.route("/watch/<slug>")
def view_video_by_slug(slug):
    """View video by slug - redirect to player page."""
    database = get_database()
    video = next((v for v in database if v.get("slug") == slug), None)
    
    if not video:
        return render_template("error.html", message="Video not found or has expired"), 404
    
    # Redirect to the player page
    return redirect(f"/file/{video['filename']}")

@app.route("/api/download", methods=["POST"])
def api_download_video():
    if not request.is_json:
        return jsonify({"error": "Expected JSON data"}), 400
    
    data = request.get_json()
    if "url" not in data:
        return jsonify({"error": "No URL provided"}), 400
    
    video_url = data["url"]
    
    try:
        # Determine the filename from the URL
        parsed_url = urlparse(video_url)
        path = unquote(parsed_url.path)
        original_filename = os.path.basename(path)
        
        # Generate unique slug early to use in filename
        video_title = None
        try:
            # Try to extract title first for better slug generation
            with yt_dlp.YoutubeDL({'quiet': True}) as ydl:
                info = ydl.extract_info(video_url, download=False)
                if 'entries' in info:
                    info = info['entries'][0]
                video_title = info.get('title', '')
        except:
            video_title = None
        
        # Generate unique slug before download
        slug = generate_slug(video_title, video_url)
        
        # Enhanced download strategy: yt-dlp first for maximum compatibility
        # Priority: yt-dlp first (supports 1000+ sites), then streamlink, then direct
        
        if video_url.lower().endswith(tuple(f".{ext}" for ext in ALLOWED_EXTENSIONS)) and "m3u8" not in video_url.lower():
            # Direct file URL (but not M3U8) - now uses slug
            filename = direct_download(video_url, UPLOAD_FOLDER, slug)
            download_method = "direct"
            if not filename:
                # Try yt-dlp as fallback even for direct URLs
                filename = download_with_yt_dlp(video_url, UPLOAD_FOLDER, slug)
                download_method = "yt-dlp-fallback"
        else:
            # Try yt-dlp first for all other URLs (including M3U8, streaming, and platform URLs)
            try:
                filename = download_with_yt_dlp(video_url, UPLOAD_FOLDER, slug)
                download_method = "yt-dlp"
            except Exception as e:
                print(f"yt-dlp error: {e}")
                filename = None
            
            # If yt-dlp fails, try streamlink for streaming URLs
            if not filename and ("m3u8" in video_url.lower() or "stream" in video_url.lower()):
                filename = download_with_streamlink(video_url, UPLOAD_FOLDER)
                download_method = "streamlink"
            
            # Final fallback to direct download with slug
            if not filename:
                filename = direct_download(video_url, UPLOAD_FOLDER, slug)
                download_method = "direct-fallback"
        
        if not filename:
            return jsonify({"error": "Failed to download the video using any method"}), 500
        
        # Get final filename (just the basename without path)
        final_filename = os.path.basename(filename)
        filepath = os.path.join(UPLOAD_FOLDER, final_filename)
        
        if not os.path.exists(filepath):
            return jsonify({"error": "Downloaded file not found"}), 500
            
        # Save video info to database
        video_info = {
            "id": os.path.splitext(final_filename)[0],  # Use filename (without extension) as ID
            "slug": slug,
            "original_url": video_url,
            "original_filename": original_filename if original_filename else final_filename,
            "filename": final_filename,
            "title": video_title,
            "timestamp": datetime.now().isoformat(),
            "filesize": os.path.getsize(filepath),
            "download_method": download_method
        }
        
        database = get_database()
        database.append(video_info)
        save_database(database)
        
        # Generate direct file link
        direct_link = request.host_url + final_filename
        
        return jsonify({
            "success": True,
            "filename": final_filename,
            "slug": slug,
            "link": direct_link,
            "expiration": (datetime.now() + timedelta(hours=MAX_STORAGE_TIME)).isoformat()
        })
        
    except Exception as e:
        print(f"Error downloading video: {str(e)}")
        return jsonify({"error": str(e)}), 500

@app.route("/api/info/<filename>", methods=["GET"])
def api_video_info(filename):
    """Get video info by filename."""
    database = get_database()
    # Try to find by filename, ID, or slug
    video = next((v for v in database if v["filename"] == filename or v["id"] == filename or v.get("slug") == filename), None)
    
    if not video:
        return jsonify({"error": "Video not found or has expired"}), 404
    
    return jsonify({
        "filename": video["filename"],
        "slug": video.get("slug", ""),
        "title": video.get("title", ""),
        "original_filename": video["original_filename"],
        "timestamp": video["timestamp"],
        "filesize": video["filesize"],
        "link": request.host_url + video["filename"],
        "download_method": video.get("download_method", "unknown")
    })

if __name__ == "__main__":
    app.run(debug=True, host='0.0.0.0', port=5000)
