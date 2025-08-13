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

def get_video_path(video_id: str) -> str:
    """Constructs the temporary path for a downloaded video."""
    config = configparser.ConfigParser()
    config.read('config.ini')
    # Fallback to a 'data' directory in the project root if not specified
    temp_dir = config.get('Storage', 'temp_directory', fallback='.')
    data_dir = os.path.join(temp_dir, 'data')
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, f"{video_id}.mp4")

def download_video(video_id: str) -> str | None:
    """Downloads a single video in low resolution. Returns the file path."""
    video_url = f"https://www.youtube.com/watch?v={video_id}"
    output_path = get_video_path(video_id)
    
    logging.info(f"Downloading video {video_id} to {output_path}...")

    ydl_opts = {
        'format': 'best[height<=480]', # Low resolution is fine for OCR
        'outtmpl': output_path,
        'quiet': True,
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
    """Cleans raw OCR output to extract potential player names."""
    names = set()
    for line in text.split('\n'):
        cleaned_line = line.strip()
        # Basic filtering: not empty and has some letter content
        if cleaned_line and any(c.isalpha() for c in cleaned_line):
            # Further cleaning can be added here if needed
            names.add(cleaned_line)
    return names

def analyze_frame_for_names(frame) -> Set[str]:
    """Crops a frame to the bottom right, preprocesses, and runs OCR."""
    height, width, _ = frame.shape
    
    # Crop to the bottom right quadrant (adjust as needed)
    crop_start_h, crop_start_w = int(height * 0.70), int(width * 0.50)
    cropped_frame = frame[crop_start_h:, crop_start_w:]

    # Pre-process for better OCR results
    gray_frame = cv2.cvtColor(cropped_frame, cv2.COLOR_BGR2GRAY)
    # Apply thresholding to get a binary image
    _, binary_frame = cv2.threshold(gray_frame, 150, 255, cv2.THRESH_BINARY_INV)

    try:
        # Use Tesseract to find text
        text = pytesseract.image_to_string(binary_frame)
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
        # Download failed, update status to needs_review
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
    analysis_duration_sec = min(video_duration_sec, 600) # 10 minutes max
    
    found_names_history = []
    all_found_names = set()
    consensus_reached = False
    
    logging.info(f"Analyzing {video_id} for {analysis_duration_sec} seconds...")

    for t in range(0, analysis_duration_sec, 30): # Sample every 30 seconds
        frame_pos = int(t * fps)
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_pos)
        ret, frame = cap.read()

        if not ret:
            continue

        names = analyze_frame_for_names(frame)
        if names: # Only consider non-empty results for consensus
            found_names_history.append(names)
            all_found_names.update(names)

        # Check for consensus in the last 3 non-empty samples
        if len(found_names_history) >= 3:
            last_three = found_names_history[-3:]
            if last_three[0] == last_three[1] == last_three[2]:
                consensus_reached = True
                logging.info(f"Consensus reached for {video_id} with names: {last_three[0]}")
                break
    
    final_status = 'PROCESSED' if consensus_reached else 'NEEDS_REVIEW'
    update_db_after_processing(video_id, all_found_names, final_status)

    # Cleanup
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
