# XPost - Video Sharing Tool

XPost is a web application that allows users to share video links, which can be temporarily downloaded and stored on the server for sharing.

## Features

- Video links can be downloaded to the server
- Videos are stored on the server for 24 hours
- A unique, shareable link is created for each video
- Programmatic access is provided through API
- Videos are automatically deleted after 24 hours

## Installation

1. Install required packages:
   ```
   pip install -r requirements.txt
   ```

2. Start the application:
   ```
   python app.py
   ```

3. Go to `http://localhost:5000` in your web browser

## API Usage

### Video Download

**Endpoint**: `POST /api/download`

**Headers**: `Content-Type: application/json`

**Request Body**:
```json
{
    "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
}
```

**Response**:
```json
{
    "success": true,
    "filename": "video_title.mp4",
    "slug": "video-title-x8k9m2n1",
    "link": "http://localhost:5000/video_title.mp4",
    "expiration": "2025-03-28T13:22:08-08:00"
}
```

**Supported URL Types**:
- YouTube, Vimeo, Twitch, TikTok, Instagram, Twitter, Facebook and 1000+ other platforms
- Direct video file URLs (.mp4, .avi, .mov, .mkv, .webm, .flv, .ts)
- Streaming URLs (M3U8, HLS, MPD and other streaming protocols)

### Get Video Information

**Endpoint**: `GET /api/info/{identifier}`

**Parameters**: 
- `identifier` can be:
  - Filename (e.g., `video_title.mp4`)
  - Video ID (e.g., `video_title`)
  - Slug (e.g., `video-title-x8k9m2n1`)

**Response**:
```json
{
    "filename": "video_title.mp4",
    "slug": "video-title-x8k9m2n1",
    "title": "Awesome Video Title",
    "original_filename": "video_title.mp4",
    "timestamp": "2025-03-27T13:22:08-08:00",
    "filesize": 15243656,
    "link": "http://localhost:5000/video_title.mp4",
    "download_method": "yt-dlp"
}
```

### Access Methods

**Direct File Access**:
- `GET /{filename}` - Download or stream the video file
- Example: `http://localhost:5000/video_title.mp4`

**Player Interface**:
- `GET /file/{filename}` - View video in web player
- Example: `http://localhost:5000/file/video_title.mp4`

**Slug-based Access**:
- `GET /watch/{slug}` - Access video by slug (redirects to player)
- Example: `http://localhost:5000/watch/video-title-x8k9m2n1`

**Legacy Access**:
- `GET /video/{video_id}` - Legacy route (redirects to direct file)

### API Examples

**Example 1: Download a YouTube video**
```bash
curl -X POST http://localhost:5000/api/download \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}'
```

**Example 2: Download a direct video file**
```bash
curl -X POST http://localhost:5000/api/download \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com/video.mp4"}'
```

**Example 3: Get video information by slug**
```bash
curl http://localhost:5000/api/info/video-title-x8k9m2n1
```

**Example 4: Get video information by filename**
```bash
curl http://localhost:5000/api/info/video_title.mp4
```

### Error Responses

**400 Bad Request**:
```json
{
    "error": "No URL provided"
}
```

**404 Not Found**:
```json
{
    "error": "Video not found or has expired"
}
```

**500 Internal Server Error**:
```json
{
    "error": "Failed to download the video using any method"
}
```

## Notes

- This application should not be used to download copyrighted content
- Performance may degrade for large video files due to limited server resources
- All videos are automatically deleted after 24 hours; don't forget to download important content to your own device
# xpost
