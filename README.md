# T90Check - YouTube Video Player Name Analyzer

T90Check is a Python application that analyzes YouTube videos from the [T90Official channel](https://www.youtube.com/@T90Official) to identify the names of the players in each match. It uses computer vision and Optical Character Recognition (OCR) to automatically extract player names from gameplay footage and stores the findings in a local SQLite database.

## Features

- **Video Discovery:** Automatically discovers the latest videos and playlists from the T90Official YouTube channel.
- **Targeted Downloading:** Downloads only small, relevant clips from each video to save bandwidth and time.
- **Advanced Image Processing:** Applies a series of pre-processing steps—including upscaling, denoising, and grayscale conversion—to enhance image quality for OCR.
- **OCR Analysis:** Uses Tesseract to extract text from processed video frames.
- **Data Storage:** Stores all collected data, including video details, player names, and playlist associations, in a SQLite database.
- **Debugging Mode:** Provides an option to save intermediate images (`cropped` and `processed` frames) for debugging and fine-tuning the image recognition logic.

## How It Works

The application follows a sequential process to analyze videos:

1.  **Discover:** It first scans the T90Official channel for the latest videos and playlists and records them in the database.
2.  **Process:** For each new video, it downloads two short clips (around the 5-minute and 10-minute marks), where player names are likely to be visible.
3.  **Analyze:** It extracts a frame from each clip, crops it to the bottom-right quadrant, and applies several image enhancement techniques.
4.  **Extract:** The processed frame is then passed to Tesseract, which performs OCR to read the text.
5.  **Store:** Any potential player names are cleaned and stored in the database, linked to the corresponding video ID.

## Prerequisites

Before you begin, ensure you have the following installed on your system:

- **Python 3.x**
- **Tesseract OCR Engine**
  - On Debian/Ubuntu: `sudo apt-get install tesseract-ocr`
  - On macOS (via Homebrew): `brew install tesseract`
  - On Windows: Download from the [official Tesseract repository](https://github.com/tesseract-ocr/tessdoc).

## Setup and Installation

1.  **Clone the repository:**
    ```bash
    git clone <repository-url>
    cd t90check
    ```

2.  **Create and activate a virtual environment:**
    ```bash
    python -m venv venv
    source venv/bin/activate  # On Windows, use `venv\Scripts\activate`
    ```

3.  **Install the required Python packages:**
    ```bash
    pip install -r requirements.txt
    ```

## Usage

To run the application, execute the `main.py` script from the project root:

```bash
python app/main.py
```

The script will initialize the database (`data/t90_videos.db`), discover new videos, and begin processing them.

## Configuration

You can create a `config.ini` file in the root directory to configure the application's behavior.

**Example `config.ini`:**

```ini
[Debug]
debug_mode = True

[Storage]
temp_directory = .
```

- **`debug_mode`**: When set to `True`, the application will save intermediate image files (`_cropped.jpg`, `_processed.jpg`) to the `debug_frames/` directory. This is useful for inspecting the OCR process.
- **`temp_directory`**: Specifies the base directory where the `data/` folder for downloaded videos will be created. Defaults to the project root.

## Project Structure

```
.
├── app/
│   ├── main.py           # Main application entry point
│   ├── processing.py     # Handles video downloading, frame processing, and OCR
│   └── database.py       # Manages SQLite database setup and connections
├── data/                 # Stores the SQLite database and temporary video files
├── debug_frames/         # Stores debug images when enabled
├── .gitignore            # Specifies files and directories to be ignored by Git
├── requirements.txt      # Lists the Python dependencies for the project
└── README.md             # This file
```
## Disclaimer

This app was written by a thinking machine \o/ (God have mercy on us.).