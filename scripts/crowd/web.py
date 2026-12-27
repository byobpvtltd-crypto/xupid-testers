"""Serves the app's browser build on port 8090; any page address opens the app."""
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class App(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def translate_path(self, path):
        f = super().translate_path(path)
        return f if os.path.isfile(f) else os.path.join(self.directory, "index.html")


ThreadingHTTPServer(("127.0.0.1", 8090), lambda *a: App(*a, directory=sys.argv[1])).serve_forever()
