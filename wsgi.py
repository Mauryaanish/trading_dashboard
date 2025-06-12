# wsgi.py
from application import app

if __name__ == "__main__":
    print("✅ Launching Flask directly from wsgi.py")
    app.run(host="127.0.0.1", port=8000, debug=True, threaded=True)