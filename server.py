"""Entry point (replaces server.js). Run:  python server.py"""
import os

import uvicorn

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    print(f"Server running on http://localhost:{port}")
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=False)
