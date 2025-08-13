import configparser
import logging
import os
import sqlite3
import time
from typing import Set

import cv2
import yt_dlp
import pytesseract

import database

# Read configuration for debug mode
config = configparser.ConfigParser()
config.read('config.ini')
DEBUG_MODE = config.getboolean('Debug', 'debug_mode', fallback=False)

if DEBUG_MODE:
    os.makedirs('debug_frames', exist_ok=True)

def get_video_path(video_id: str) -> str:
    """Constructs the temporary path for a downloaded video."""
    # Fallback to a 'data' directory in the project root if not specified
    temp_dir = config.get('Storage', 'temp_directory', fallback='.')
    data_dir = os.path.join(temp_dir, 'data')
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, f"{video_id}.mp4")

def download_video(video_id: str) -> str | None:
    """Downloads a single video in 1080p resolution. Returns the file path."""
    video_url = f"https://www.youtube.com/watch?v={video_id}"
    output_path = get_video_path(video_id)
    
    logging.info(f"Downloading video {video_id} to {output_path}...")

    ydl_opts = {
        'format': 'bestvideo[height=1080][vcodec^=avc]/bestvideo[vcodec^=avc]/best[vcodec^=avc]', # Strongly prefer H.264
        'outtmpl': output_path,
        'quiet': True,
        'download_sections': '*295-305&*595-605',  # Download clips around 5 and 10 minutes
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([video_url])
        logging.info(f"Download complete for {video_id}.")
        return output_path
    except Exception as e:
        logging.error(f"Failed to download {video_id}. Reason: {e}")
        return None

def clean_ocr_text(text: str) -> Set[str]:
    """Cleans raw OCR output to extract potential player names with improved filtering."""
    names = set()
    # Common OCR artifacts or irrelevant words to filter out
    # This list can be expanded based on observed OCR errors
    noise_words = {"the", "and", "for", "with", "from", "are", "you", "that", "this", "here", "there", "what", "when", "where", "why", "how", "who", "whom", "whose", "which", "etc", "www", "com", "http", "https", "player", "name", "score", "time", "game", "match", "round", "map", "vs", "v", "win", "lose", "draw", "gg", "wp", "gl", "hf", "good", "bad", "well", "poorly", "top", "bottom", "left", "right", "center", "middle", "up", "down", "in", "out", "on", "off", "to", "of", "a", "an", "is", "it", "he", "she", "we", "they", "i", "me", "him", "her", "us", "them", "my", "your", "his", "her", "our", "their", "its", "am", "are", "was", "were", "be", "been", "being", "have", "has", "had", "do", "does", "did", "can", "could", "will", "would", "shall", "should", "may", "might", "must", "o", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9"}

    for line in text.split('\n'):
        cleaned_line = line.strip()
        
        # Remove non-alphabetic characters (keep spaces)
        cleaned_line = ''.join(char for char in cleaned_line if char.isalpha() or char.isspace())
        
        # Remove extra spaces
        cleaned_line = ' '.join(cleaned_line.split())
        
        # Convert to title case for consistency
        cleaned_line = cleaned_line.title()
        
        # Basic filtering: not empty, has some letter content, and reasonable length
        if cleaned_line and any(c.isalpha() for c in cleaned_line):
            # Filter out very short or very long strings that are unlikely to be names
            if 2 <= len(cleaned_line) <= 25: # Adjust min/max length as appropriate for names
                # Filter out lines that are primarily numbers or single characters after cleaning
                if not all(c.isdigit() or not c.isalpha() for c in cleaned_line):
                    # Filter out common noise words
                    if cleaned_line.lower() not in noise_words:
                        names.add(cleaned_line)
    return names

def analyze_frame_for_names(frame, video_id: str, frame_timestamp: int) -> Set[str]:
    """Crops a frame, preprocesses, runs OCR, and saves debug images if enabled."""
    height, width, _ = frame.shape
    
    # Crop to the bottom right quadrant (adjust as needed)
    crop_start_h, crop_start_w = int(height * 0.75), int(width * 0.80)
    crop_end_h = int(height * 0.90) # Leave out the bottom 10% of the frame
    cropped_frame = frame[crop_start_h:crop_end_h, crop_start_w:]

    # Pre-process for better OCR results: upscale, denoise, and convert to grayscale
    upscaled_frame = cv2.resize(cropped_frame, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    denoised_frame = cv2.fastNlMeansDenoisingColored(upscaled_frame, None, 10, 10, 7, 21)
    gray_frame = cv2.cvtColor(denoised_frame, cv2.COLOR_BGR2GRAY)

    if DEBUG_MODE:
        # Save the original crop and the final processed frames for debugging
        debug_path = os.path.join('debug_frames', video_id)
        os.makedirs(debug_path, exist_ok=True)
        cv2.imwrite(os.path.join(debug_path, f'{frame_timestamp}_cropped.jpg'), cropped_frame)
        cv2.imwrite(os.path.join(debug_path, f'{frame_timestamp}_processed.jpg'), gray_frame)

    try:
        # Use Tesseract to find text on the processed image
        text = pytesseract.image_to_string(gray_frame)
        return clean_ocr_text(text)
    except pytesseract.TesseractNotFoundError:
        logging.error("Tesseract is not installed or not in your PATH.")
        raise
    except Exception as e:
        logging.warning(f"OCR failed for a frame. Reason: {e}")
        return set()

def process_video(video_id: str):
    """Orchestrates the download, analysis, and cleanup for a single video."""
    video_path = download_video(video_id)
    if not video_path:
        update_db_after_processing(video_id, set(), 'NEEDS_REVIEW')
        return

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        logging.error(f"Could not open video file: {video_path}")
        update_db_after_processing(video_id, set(), 'NEEDS_REVIEW')
        os.remove(video_path)
        return

    fps = cap.get(cv2.CAP_PROP_FPS)
    video_duration_sec = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps)
    
    all_found_names = set()
    
    timestamps_to_check = [300, 600] # 5 minutes and 10 minutes
    
    logging.info(f"Analyzing {video_id} at timestamps: {timestamps_to_check} seconds...")

    for t in timestamps_to_check:
        if t < video_duration_sec:
            frame_pos = int(t * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_pos)
            ret, frame = cap.read()

            if not ret:
                logging.warning(f"Could not read frame at {t}s for video {video_id}.")
                continue

            names = analyze_frame_for_names(frame, video_id, t)
            if names:
                all_found_names.update(names)
    
    # If any names were found, consider it processed. Otherwise, it needs review.
    final_status = 'PROCESSED' if all_found_names else 'NEEDS_REVIEW'
    update_db_after_processing(video_id, all_found_names, final_status)

    cap.release()
    os.remove(video_path)
    logging.info(f"Finished processing and cleaned up video file for {video_id}.")

def update_db_after_processing(video_id: str, names: Set[str], status: str):
    """Updates the database with the results of the processing."""
    conn = database.get_db_connection()
    cursor = conn.cursor()
    
    try:
        player_ids = []
        if names:
            for name in names:
                cursor.execute("INSERT OR IGNORE INTO players (player_name) VALUES (?)", (name,))
                cursor.execute("SELECT player_id FROM players WHERE player_name = ?", (name,))
                player_id = cursor.fetchone()['player_id']
                player_ids.append(player_id)

        for player_id in player_ids:
            cursor.execute("INSERT OR IGNORE INTO video_players (video_id, player_id) VALUES (?, ?)", (video_id, player_id))

        cursor.execute(
            "UPDATE videos SET ocr_status = ?, processed_at = ? WHERE video_id = ?",
            (status, time.strftime('%Y-%m-%d %H:%M:%S'), video_id)
        )
        conn.commit()
        logging.info(f"Database updated for {video_id} with status {status} and {len(names)} unique names.")
    except sqlite3.Error as e:
        logging.error(f"Database error while updating {video_id}: {e}")
        conn.rollback()
    finally:
        conn.close()