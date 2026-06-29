from flaskr.lib.extract import ClaimExtraction
from flask import Flask, request
import json
import os
from dotenv import load_dotenv
from werkzeug.exceptions import HTTPException, Unauthorized, InternalServerError
from flask_socketio import SocketIO, emit, ConnectionRefusedError
import requests
import db
from flaskr.lib.types import PostData

load_dotenv()

app = Flask(__name__)

app.config.update(
    SECRET_KEY=os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production'),
    ENV=os.getenv('FLASK_ENV', 'production'),
    DEBUG=os.getenv('FLASK_DEBUG', 'False').lower() == 'true',
    TESTING=False,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    PERMANENT_SESSION_LIFETIME=3600,
)

socketio = SocketIO(app, logger=True, json=json, always_connect=False, cors_credentials=True, cors_allowed_origins=f"chrome-extension://{os.getenv('EXTENSION_ID')}")

conn = db.connect()

def generate(data: PostData, sid: str):
    images = data.images + [v.thumbnail for v in data.videos]
    text = f"{data.name} (@{data.handle}):\n{data.text}"
    claim_extraction = ClaimExtraction(socketio)
    claim_extraction.extract(text, images, sid)

@app.errorhandler(HTTPException)
def handle_exception(e):
    response = e.get_response()

    response.data = json.dumps({
        "code": e.code,
        "name": e.name,
        "description": e.description,
    })
    response.content_type = "application/json"
    return response

# @app.route("/", methods=["POST"])
# def home():
#     content = request.json

#     text, images = format_request_data(content)
#     data = fact_check(text, images)

#     return data

GOOGLE_USERINFO_ENDPOINT = "https://www.googleapis.com/oauth2/v3/userinfo"

@socketio.on('connect')
def handle_connect(json):
    try:
        headers = {"Authorization": f"Bearer {json['token']}"}
        r = requests.get(GOOGLE_USERINFO_ENDPOINT, headers=headers)

        if r.status_code != 200:
            raise Unauthorized("Invalid or expired token")

        user_info = r.json()
        sub = user_info.get("sub")  # unique user ID from Google

        if not sub:
            raise InternalServerError("Unable to retrieve user info")
        

        uid, reqs_left = db.fetch_user(conn, sub)
        db.create_connection(conn, request.sid, uid)

        emit("accepted")
        emit("update", {"requestsLeft": reqs_left})
        
    except Exception as e:
        raise ConnectionRefusedError(f"Unauthorized {e}")
    
@socketio.on("disconnect")
def handle_disconnect():
    db.delete_connection(conn, request.sid)
    print(f"disconnected {request.sid}")

@socketio.on("generate")
def handle_generate(json):
    try:
        data = PostData.model_validate(json)
        generate(data, request.sid)
        return
    except Exception as e:
        raise InternalServerError(e)


if __name__ == "__main__":
    socketio.run(app)
