import feedparser
import datetime
import re
import os
import time
from urllib.parse import urlparse, parse_qs

# Configuration
INPUT_FILE = "channels.txt"
OUTPUT_FILE = "dashboard.html"
DAYS_TO_CHECK = 2  # Today and Yesterday

def extract_channel_id(url_or_id):
    """
    Attempts to extract the UC... Channel ID from various YouTube URL formats.
    If it's already an ID, it returns it.
    """
    text = url_or_id.strip()
    
    # Skip comment lines
    if text.startswith('#'):
        return None
    
    # If it's already a Channel ID (starts with UC and is 24 chars)
    if re.match(r'^UC[0-9A-Za-z_-]{22}$', text):
        return text
    
    # Try to find UC... inside a URL
    match = re.search(r'(UC[0-9A-Za-z_-]{22})', text)
    if match:
        return match.group(1)
    
    return None

def extract_video_id(url):
    """
    Extracts video ID from YouTube URL (including Shorts).
    """
    if not url:
        return None
    
    url = str(url).strip()
    
    # Handle youtu.be short URLs
    if 'youtu.be/' in url:
        return url.split('youtu.be/')[-1].split('?')[0].split('&')[0]
    
    # Handle standard YouTube URLs
    parsed = urlparse(url)
    if parsed.netloc in ['www.youtube.com', 'youtube.com']:
        # Handle /shorts/VIDEO_ID (YouTube Shorts)
        if parsed.path.startswith('/shorts/'):
            return parsed.path.split('/')[2].split('?')[0]
        
        # Handle /watch?v=VIDEO_ID
        if parsed.path == '/watch':
            query = parse_qs(parsed.query)
            if 'v' in query:
                return query['v'][0]
        
        # Handle /embed/VIDEO_ID
        elif parsed.path.startswith('/embed/'):
            return parsed.path.split('/')[2]
        
        # Handle /v/VIDEO_ID
        elif parsed.path.startswith('/v/'):
            return parsed.path.split('/')[2]
    
    # Try to find video ID pattern anywhere in URL (11 characters)
    match = re.search(r'[?&]v=([0-9A-Za-z_-]{11})', url)
    if match:
        return match.group(1)
    
    return None

def get_thumbnail_url(video_id):
    """
    Constructs YouTube thumbnail URL from video ID.
    Works for both regular videos and Shorts.
    """
    if not video_id or len(video_id) != 11:
        return ""
    
    # hqdefault is most reliable for both videos and shorts
    return f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg"

def get_videos_from_feed(channel_id):
    """
    Fetches the RSS feed for a specific Channel ID.
    """
    rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    feed = feedparser.parse(rss_url)
    
    videos = []
    
    if feed.bozo:
        print(f"⚠️  Error fetching feed for {channel_id}")
        return videos

    channel_name = feed.feed.get('title', 'Unknown Channel')
    
    now = datetime.datetime.now(datetime.timezone.utc)
    cutoff_time = now - datetime.timedelta(days=DAYS_TO_CHECK)
    
    for entry in feed.entries:
        try:
            published_tuple = entry.published_parsed
            if not published_tuple:
                continue
                
            published_dt = datetime.datetime(*published_tuple[:6], tzinfo=datetime.timezone.utc)
            
            # Filter by date
            if published_dt >= cutoff_time:
                # Extract video ID from multiple sources
                video_id = None
                
                # Try entry.id first
                if hasattr(entry, 'id'):
                    video_id = extract_video_id(entry.id)
                
                # Try entry.link if id didn't work
                if not video_id and hasattr(entry, 'link'):
                    video_id = extract_video_id(entry.link)
                
                # Try guid if still no video_id
                if not video_id and hasattr(entry, 'guid'):
                    video_id = extract_video_id(entry.guid)
                
                # Construct thumbnail URL
                thumbnail = get_thumbnail_url(video_id)
                
                # Fallback: try media:thumbnail from RSS
                if not thumbnail and 'media_thumbnail' in entry:
                    try:
                        thumbnail = entry['media_thumbnail'][0]['url']
                        thumbnail = thumbnail.replace('default.jpg', 'hqdefault.jpg')
                    except:
                        pass
                
                # Determine if it's a Short (for labeling)
                is_short = False
                if hasattr(entry, 'link') and '/shorts/' in str(entry.link):
                    is_short = True
                
                videos.append({
                    'title': entry.title,
                    'link': entry.link,
                    'thumbnail': thumbnail,
                    'published': published_dt,
                    'channel': channel_name,
                    'video_id': video_id,
                    'is_short': is_short
                })
        except Exception as e:
            print(f"    Error processing entry: {e}")
            continue
            
    return videos

def generate_html(all_videos):
    """
    Generates a standalone HTML file with embedded CSS.
    """
    # Sort videos by newest first
    all_videos.sort(key=lambda x: x['published'], reverse=True)
    
    html_content = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>YouTube New Videos Dashboard</title>
        <style>
            :root {{
                --bg-color: #181818;
                --card-bg: #202020;
                --text-main: #ffffff;
                --text-sec: #aaaaaa;
                --accent: #ff0000;
                --short-badge: #00ff00;
            }}
            body {{
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
                background-color: var(--bg-color);
                color: var(--text-main);
                margin: 0;
                padding: 20px;
            }}
            h1 {{ text-align: center; margin-bottom: 30px; }}
            .grid {{
                display: grid;
                grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
                gap: 20px;
                max-width: 1600px;
                margin: 0 auto;
            }}
            .card {{
                background-color: var(--card-bg);
                border-radius: 8px;
                overflow: hidden;
                transition: transform 0.2s;
                text-decoration: none;
                color: inherit;
                display: flex;
                flex-direction: column;
                position: relative;
            }}
            .card:hover {{
                transform: scale(1.02);
                background-color: #2a2a2a;
            }}
            .thumb-container {{
                position: relative;
                width: 100%;
                padding-top: 56.25%; /* 16:9 Aspect Ratio */
                background: #000;
            }}
            .thumb {{
                position: absolute;
                top: 0;
                left: 0;
                width: 100%;
                height: 100%;
                object-fit: cover;
            }}
            .short-badge {{
                position: absolute;
                top: 10px;
                right: 10px;
                background: var(--short-badge);
                color: #000;
                padding: 4px 8px;
                border-radius: 4px;
                font-size: 12px;
                font-weight: bold;
                z-index: 10;
            }}
            .info {{
                padding: 15px;
                flex-grow: 1;
                display: flex;
                flex-direction: column;
            }}
            .title {{
                font-size: 16px;
                font-weight: 600;
                margin-bottom: 8px;
                display: -webkit-box;
                -webkit-line-clamp: 2;
                -webkit-box-orient: vertical;
                overflow: hidden;
            }}
            .meta {{
                margin-top: auto;
                font-size: 13px;
                color: var(--text-sec);
            }}
            .channel-name {{ color: var(--text-sec); margin-bottom: 4px; }}
            .timestamp {{ font-weight: bold; color: var(--accent); }}
            .empty-state {{
                text-align: center;
                color: var(--text-sec);
                margin-top: 50px;
            }}
            .stats {{
                text-align: center;
                color: var(--text-sec);
                margin-bottom: 20px;
            }}
        </style>
    </head>
    <body>
        <h1>📺 New Videos (Last {DAYS_TO_CHECK} Days)</h1>
        <div class="stats">Total: {len(all_videos)} videos</div>
        <div class="grid">
    """

    if not all_videos:
        html_content += """
        <div class="empty-state" style="grid-column: 1 / -1;">
            <h2>No new videos found today or yesterday.</h2>
            <p>Check your channels.txt or run the script later.</p>
        </div>
        """
    else:
        for video in all_videos:
            time_str = video['published'].strftime("%Y-%m-%d %H:%M UTC")
            # Escape HTML in title and channel
            title_escaped = video['title'].replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')
            channel_escaped = video['channel'].replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')
            
            # Add Shorts badge if applicable
            badge_html = '<div class="short-badge">SHORT</div>' if video.get('is_short') else ''
            
            html_content += f"""
            <a href="{video['link']}" target="_blank" class="card">
                {badge_html}
                <div class="thumb-container">
                    <img src="{video['thumbnail']}" class="thumb" alt="Thumbnail" loading="lazy" onerror="this.style.display='none'; this.parentElement.innerHTML='<div style=\'position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);color:#666;\'>📹</div>'">
                </div>
                <div class="info">
                    <div class="title">{title_escaped}</div>
                    <div class="meta">
                        <div class="channel-name">{channel_escaped}</div>
                        <div class="timestamp">{time_str}</div>
                    </div>
                </div>
            </a>
            """

    html_content += """
        </div>
    </body>
    </html>
    """

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(html_content)

def main():
    if not os.path.exists(INPUT_FILE):
        print(f"❌ Error: {INPUT_FILE} not found. Please create it and add channel URLs/IDs.")
        print(f"   Lines starting with # will be skipped (comments)")
        return

    with open(INPUT_FILE, "r") as f:
        lines = f.readlines()

    all_videos = []
    valid_channels = 0
    skipped_comments = 0
    
    print(f"🔍 Scanning {len(lines)} lines from {INPUT_FILE}...")

    for line in lines:
        line = line.strip()
        
        # Skip empty lines and comments
        if not line:
            continue
        if line.startswith('#'):
            skipped_comments += 1
            continue
            
        channel_id = extract_channel_id(line)
        
        if not channel_id:
            print(f"⚠️  Could not extract Channel ID from: {line}")
            print("    Please ensure the line contains a Channel ID (starts with UC) or a /channel/ URL.")
            continue
        
        valid_channels += 1
        
        # Small delay to be polite to YouTube servers
        time.sleep(0.3) 
        
        videos = get_videos_from_feed(channel_id)
        if videos:
            print(f"✅ Found {len(videos)} new videos for {videos[0]['channel']}")
            all_videos.extend(videos)
        else:
            print(f"   No new videos for {videos[0]['channel'] if videos else channel_id}")

    generate_html(all_videos)
    print(f"\n📊 Summary:")
    print(f"   Lines processed: {len(lines)}")
    print(f"   Comments skipped: {skipped_comments}")
    print(f"   Valid channels: {valid_channels}")
    print(f"   Total new videos: {len(all_videos)}")
    print(f"\n🎉 Done! Open '{OUTPUT_FILE}' in your browser.")

if __name__ == "__main__":
    main()