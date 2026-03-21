import http.server
import socketserver
import os

PORT = 8080
FILENAME = "map.json"

class SimpleHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == f"/{FILENAME}":
            if os.path.exists(FILENAME):
                self.send_response(200)
                self.send_header("Content-type", "application/json")
                self.end_headers()
                with open(FILENAME, "rb") as f:
                    self.wfile.write(f.read())
            else:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"File not found.")
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not found.")

    def do_POST(self):
        if self.path == f"/{FILENAME}":
            content_length = int(self.headers.get('Content-Length', 0))
            if content_length == 0:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"No data received.")
                return
            data = self.rfile.read(content_length)
            with open(FILENAME, "wb") as f:
                f.write(data)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"File uploaded.")
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not found.")

if __name__ == "__main__":
    print(f"Serving {FILENAME} on http://0.0.0.0:{PORT}/{FILENAME}")
    with socketserver.TCPServer(("", PORT), SimpleHTTPRequestHandler) as httpd:
        httpd.serve_forever()