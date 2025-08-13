import database
import yt_dlp
import logging
import processing # Import the new module

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

T90_CHANNEL_URL = "https://www.youtube.com/@T90Official"

def discover_videos():
    """
    Discovers the last 10 videos from the channel's main video list and stores them.
    This ensures we have a record of every video, even if it's not in a playlist.
    """
    logging.info("Discovering the last 10 uploaded videos...")
    conn = database.get_db_connection()
    cursor = conn.cursor()

    ydl_opts = {
        'extract_flat': True,
        'quiet': True,
        'force_generic_extractor': True,
        'playlistend': 3,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(f"{T90_CHANNEL_URL}/videos", download=False)
            
            if 'entries' in info:
                videos_to_insert = []
                for video in info['entries']:
                    if video:
                        videos_to_insert.append((video['id'], video.get('title', 'N/A')))
                
                cursor.executemany(
                    "INSERT OR IGNORE INTO videos (video_id, title) VALUES (?, ?)",
                    videos_to_insert
                )
                conn.commit()
                logging.info(f"Discovered and stored {len(videos_to_insert)} total videos from the channel.")

    except Exception as e:
        logging.error(f"An error occurred during video discovery: {e}")
    finally:
        conn.close()

def discover_playlists_and_link_videos():
    """
    Discovers all playlists, stores them, and links the videos within them.
    """
    logging.info("Discovering playlists and linking videos...")
    conn = database.get_db_connection()
    cursor = conn.cursor()

    ydl_opts = {
        'extract_flat': True,
        'quiet': True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(f"{T90_CHANNEL_URL}/playlists", download=False)

            if 'entries' in info:
                for playlist in info['entries']:
                    if playlist:
                        playlist_id = playlist['id']
                        playlist_title = playlist.get('title', 'N/A')
                        
                        # Store playlist info
                        cursor.execute("INSERT OR IGNORE INTO playlists (playlist_id, playlist_title) VALUES (?, ?)", (playlist_id, playlist_title))
                        
                        # Get videos in this playlist
                        playlist_info = ydl.extract_info(playlist['url'], download=False)
                        if 'entries' in playlist_info:
                            links_to_insert = []
                            for video in playlist_info['entries']:
                                if video:
                                    links_to_insert.append((video['id'], playlist_id))
                            
                            cursor.executemany(
                                "INSERT OR IGNORE INTO video_playlists (video_id, playlist_id) VALUES (?, ?)",
                                links_to_insert
                            )
                conn.commit()
                logging.info(f"Finished processing and linking playlists.")

    except Exception as e:
        logging.error(f"An error occurred during playlist discovery: {e}")
    finally:
        conn.close()

def process_pending_videos():
    """Fetches and processes all videos marked as PENDING."""
    logging.info("Starting video processing phase...")
    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT video_id FROM videos WHERE ocr_status = 'PENDING'")
    pending_videos = cursor.fetchall()
    conn.close()

    if not pending_videos:
        logging.info("No new videos to process.")
        return

    logging.info(f"Found {len(pending_videos)} videos to process.")
    for i, video in enumerate(pending_videos):
        video_id = video['video_id']
        logging.info(f"Processing video {i+1} of {len(pending_videos)}: {video_id}")
        try:
            processing.process_video(video_id)
        except Exception as e:
            logging.error(f"A critical error occurred processing {video_id}. Marking as needs review. Error: {e}")
            # In case of unexpected crash, mark video for review
            processing.update_db_after_processing(video_id, set(), 'NEEDS_REVIEW')

def main():
    """Main function to run the T90 video analyzer."""
    logging.info("Starting T90 video analysis...")
    
    # Setup the database schema
    database.setup_database()

    # 1. Discover all videos and playlists
    discover_videos()
    discover_playlists_and_link_videos()

    # 2. Process each new video sequentially
    process_pending_videos()
    
    logging.info("Application finished.")

if __name__ == "__main__":
    main()
