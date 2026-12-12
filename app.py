from http.server import BaseHTTPRequestHandler, HTTPServer

MESSAGE = "Hello from my hybrid cloud - version 1"

def handler(event, context):          # used by AWS Lambda
    return {"statusCode": 200, "body": MESSAGE}

class Web(BaseHTTPRequestHandler):    # used by Docker
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(MESSAGE.encode())

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8000), Web).serve_forever()
