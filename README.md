# Vision-Based Desktop Automation with Dynamic Icon Grounding

A high-precision, resolution-independent desktop automation agent designed for Windows. This tool leverages OpenAI's GPT-4o vision model to dynamically locate and interact with desktop elements without relying on static pixel coordinates or fragile selectors.

## 🚀 Overview

This project was developed as a technical assessment to demonstrate advanced visual grounding capabilities. It automates a full workflow: fetching data from an external API, dynamically locating a Notepad icon on a busy desktop, and performing high-precision mouse and keyboard interactions to save structured data.

### Key Features

- **Cascaded Two-Stage Grounding**:
  - **Stage 1 (Coarse Grid)**: Divides the screen into a 6x6 grid to narrowed down the icon's general area.
  - **Stage 2 (Point Grounding / SoM)**: Uses EasyOCR to identify text anchors and presents specific "Set-of-Mark" points to GPT-4o for pixel-perfect localization.
- **Self-Healing Template Matching**: Uses Canny edge-based template matching as a first-pass optimization for near-instant icon detection. The system automatically caches a fresh template after every successful GPT-4o grounding to maintain robustness against theme or background changes.
- **Resolution Independent**: Detects screen dimensions dynamically and scales all coordinate calculations accordingly.
- **Modern Stack**: Built with `uv`, `loguru`, `pathlib`, and `curl-cffi`.
- **Local Mock API**: Includes a built-in Python JSON server (`json-server-py`) to ensure reliability when external APIs are unreachable.
- **Robustness**: Implements a 3-attempt retry mechanism with 1s delays, graceful `KeyboardInterrupt` handling, and window verification.

## 🛠️ Setup & Requirements

### Prerequisites

- **OS**: Windows 10/11
- **Resolution**: Ideally 1920x1080 (though the system is resolution-aware)
- **Notepad**: A shortcut icon named **"Notepad"** must be visible on the desktop.
- **OpenAI API Key**: Required for the GPT-4o vision model.

### Installation

1. **Clone the repository**:

   ```bash
   git clone <your-repo-url>
   cd automation-task
   ```

2. **Install dependencies** (using [uv](https://github.com/astral-sh/uv)):

   ```bash
   uv sync
   ```

3. **Configure Environment**:
   Create a `.env` file in the root directory:
   ```env
   OPENAI_API_KEY=your_api_key_here
   USE_LOCAL_API=True
   ```

## 📂 Configuration

All core settings are centralized in `src/desktop_automation/config.py`:

- `USE_LOCAL_API`: When `True`, the tool uses the local mock server (default: `True`).
- `SAVE_DIRECTORY`: Where the generated text files are stored (default: `Desktop/tjm-project`).
- `POST_LIMIT`: Number of blog posts to process (default: 10).
- `RETRY_DELAY_SECONDS`: Delay between retries (configured to 1.0s per requirement).

## 🚀 Usage

For a reliable execution, it is recommended to use the local mock server:

1. **Start the Local JSON Server** (in a separate terminal):

   ```bash
   uv run json-server data/db.json
   ```

2. **Run the Automation Workflow**:
   ```bash
   uv run desktop-automation
   ```

The script will:

1. Fetch 10 blog posts from the API (Local or JSONPlaceholder).
2. Minimize all windows to clear the desktop.
3. Capture a screenshot and ground the "Notepad" icon.
4. Double-click to launch, type the post content, and save the file.
5. Repeat for each post, taking a fresh screenshot every time to ensure accuracy.

## 🎬 Demo

Below is a demonstration of the automation agent in action, showing the dynamic icon grounding and subsequent interaction with Notepad:
[Watch the Demo](https://youtu.be/0_QSL3OwUYg)

## 📸 Visual Grounding Results

The system is required to demonstrate grounding capabilities in different screen regions. Below are the annotated screenshots generated during the process:

| Region           | Screenshot                                                    |
| ---------------- | ------------------------------------------------------------- |
| **Top-Left**     | ![Top Left](docs/deliverables/grounding_top_left.png)         |
| **Center**       | ![Center](docs/deliverables/grounding_center.png)             |
| **Bottom-Right** | ![Bottom Right](docs/deliverables/grounding_bottom_right.png) |

### Debugging Artifacts

Additional debug images are saved in the `screenshots/` directory (ignored by git):

- **`grid_attempt_*.png`**: Stage 1 coarse grid overlay.
- **`debug_som_*.png`**: Stage 2 fine-grained "Set-of-Mark" points.

## 🧠 Architecture Notes

The project follows a clean, modular architecture:

- **`main.py`**: Orchestrates the high-level workflow.
- **`grounding.py`**: Contains the vision logic (Grid + SoM points).
- **`automation.py`**: Low-level UI interaction helpers (pyautogui + pygetwindow).
- **`screenshot.py`**: Image capture and annotation utilities.
- **`api.py`**: Resilient HTTP client with retry logic.
