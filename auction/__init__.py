from flask import Blueprint
from flask_socketio import SocketIO

socketio = SocketIO()
auction_bp = Blueprint('auction', __name__, template_folder='templates', static_folder='static')

from . import routes
