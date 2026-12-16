"""Start the app with one command:   python app.py   (or double-click run.bat on Windows)

Options:
  --demo        use sample data instead of the database
  --no-browser  do not open the browser automatically
  8060          any number = preferred port (default 8050)

The database connection is read from AA_Backend's .env (see gap_trend/config.py).
"""

import sys
import threading
import webbrowser

from gap_trend.server import serve

if __name__ == "__main__":
    port = next((int(a) for a in sys.argv[1:] if a.isdigit()), 8050)
    httpd, port = serve(port=port, demo="--demo" in sys.argv)
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, webbrowser.open, args=[f"http://127.0.0.1:{port}"]).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
