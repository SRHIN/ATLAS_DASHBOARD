"""Tiny static server for local development: python serve.py  ->  http://localhost:5173
In production serve this folder from any static host (nginx, Netlify, S3, GitHub Pages)."""
import http.server, socketserver, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
with socketserver.TCPServer(("", 5173), http.server.SimpleHTTPRequestHandler) as s:
    print("Frontend on http://localhost:5173"); s.serve_forever()
